"""Run the dual-JDK comparison and the promotion cases in Jenkins."""
import argparse
import json
import os
import subprocess
import sys
import urllib.error

from client import Jenkins, PROOFS, ROOT, RUNTIME, poll
from first_tps import build, commit, git, replace
from github_lab import BRANCH, JOB, next_build, scan


LOCAL_JOB = 'job/reservations-ci'
MAIN = f'job/{JOB}/job/main'


def threshold(amount, expected):
    line = "id: 'jacoco', name: 'JaCoCo', sourceCodeRetention: 'EVERY_BUILD'"
    instruction = ",\n                        qualityGates: [[metric: 'LINE', baseline: 'PROJECT', threshold: AMOUNT, criticality: 'FAILURE']]"
    old = line if amount == 80 else line + instruction.replace('AMOUNT', '80.0')
    new = line + instruction.replace('AMOUNT', str(float(amount)))
    replace('Jenkinsfile', old, new)
    commit(f'TP2 : fixer le seuil JaCoCo des lignes à {amount} %', 'Jenkinsfile')
    build(Jenkins(), f'tp2-seuil-{amount}', expected, coverage=expected == 'SUCCESS')


def matrix_pipeline():
    replace('Jenkinsfile', 'pipeline {\n', r'''def verifierJdk(String version) {
    ws("${env.WORKSPACE}@jdk${version}") {
        deleteDir()
        checkout scm
        sh 'git checkout --detach "$REVISION_TP" && git rev-parse HEAD && pwd'
        def image = "maven:3.9.11-eclipse-temurin-${version}"
        docker.image(image).inside("-v code212-maven-jdk${version}:/root/.m2 -e MAVEN_CONFIG=/root/.m2 -e HOME=/root") {
            try {
                sh 'java -version && mvn -version && mvn -B clean verify'
                sh "mkdir -p rapports/jdk-${version} && cp target/surefire-reports/TEST-*.xml rapports/jdk-${version}/"
                sh "javap -verbose -classpath target/classes ma.uca.code212.Application | grep 'major version: 61'"
                archiveArtifacts artifacts: "rapports/jdk-${version}/TEST-*.xml"
            } finally {
                junit testResults: 'target/surefire-reports/TEST-*.xml', checksName: "JDK ${version}"
            }
        }
    }
}

pipeline {
''')
    replace('Jenkinsfile', '    stages {\n', '''    parameters {
        choice(name: 'MODE_JDK', choices: ['parallele', 'sequentiel'], description: 'Ordonnancement des deux builds Maven')
    }
    stages {
''')
    replace('Jenkinsfile', '                checkout scm\n', '''                script {
                    def source = checkout scm
                    env.REVISION_TP = source.GIT_COMMIT
                    echo "SHA traité ${env.REVISION_TP}"
                }
''')
    replace('Jenkinsfile', "        stage('Analyse SonarQube') {", '''        stage('Comparaison JDK 17 et 21') {
            steps {
                script {
                    def jdk17 = { stage('JDK 17') { verifierJdk('17') } }
                    def jdk21 = { stage('JDK 21') { verifierJdk('21') } }
                    if (params.MODE_JDK == 'sequentiel') {
                        jdk17()
                        jdk21()
                    } else {
                        parallel 'Maven JDK 17': jdk17, 'Maven JDK 21': jdk21
                    }
                }
            }
        }
        stage('Analyse SonarQube') {''')
    commit('TP5 : vérifier la même révision sur JDK 17 et 21', 'Jenkinsfile')


def matrix_run(mode, label):
    jenkins = Jenkins()
    if mode == 'default':
        number = jenkins.trigger(LOCAL_JOB)
    else:
        number = jenkins.trigger(LOCAL_JOB, {'MODE_JDK': mode})
    jenkins.done(LOCAL_JOB, number, label, 'SUCCESS')
    stages = jenkins.get_json(f'{LOCAL_JOB}/{number}/wfapi/describe')
    (PROOFS / f'{label}-stages.json').write_text(json.dumps(stages, indent=2), encoding='utf-8')


def promotion_pipeline():
    replace('Jenkinsfile', '        skipDefaultCheckout()', '''        skipDefaultCheckout()
        disableConcurrentBuilds()''')
    replace('Jenkinsfile', "        stage('Livraison de démonstration') {\n            when { not { changeRequest() } }\n            steps {\n                echo 'Livraison autorisée par le Quality Gate'\n            }\n        }", r'''        stage('Archiver le JAR') {
            when { branch 'main' }
            steps {
                sh 'sha256sum target/reservations-1.0.0.jar | tee target/reservations-1.0.0.jar.sha256'
                archiveArtifacts artifacts: 'target/reservations-1.0.0.jar,target/reservations-1.0.0.jar.sha256',
                    fingerprint: true
                stash name: 'jar-valide', includes: 'target/reservations-1.0.0.jar,target/reservations-1.0.0.jar.sha256'
            }
        }
        stage('Approbation') {
            when {
                beforeInput true
                branch 'main'
            }
            options {
                timeout(time: 5, unit: 'MINUTES')
            }
            input {
                id 'promouvoir-jar'
                message 'Promouvoir le JAR archivé en recette locale ?'
                ok 'Promouvoir'
                submitterParameter 'APPROUVE_PAR'
            }
            steps {
                echo "Promotion approuvée par ${env.APPROUVE_PAR}"
            }
        }
        stage('Recette locale') {
            when { branch 'main' }
            steps {
                ws("${env.WORKSPACE}@recette") {
                    deleteDir()
                    unstash 'jar-valide'
                    sh ''' + "'''" + r'''
                        set -eu
                        sha256sum -c target/reservations-1.0.0.jar.sha256
                        java -jar target/reservations-1.0.0.jar 8092 > serveur.log 2>&1 &
                        pid=$!
                        nettoyage() {
                            kill "$pid" 2>/dev/null || true
                            wait "$pid" 2>/dev/null || true
                            echo "Processus Java arrêté (PID $pid)"
                        }
                        trap nettoyage EXIT
                        trap 'exit 1' HUP INT TERM
                        for tentative in $(seq 1 15); do
                            statut=$(curl --max-time 2 -sS -o health.txt -w '%{http_code}' \
                                http://127.0.0.1:8092/health 2>/dev/null || true)
                            if [ "$statut" = 200 ] && [ "$(cat health.txt)" = ok ]; then
                                echo 'GET /health : HTTP 200'
                                cat health.txt
                                exit 0
                            fi
                            kill -0 "$pid" 2>/dev/null || break
                            sleep 1
                        done
                        cat serveur.log
                        echo 'Le test de santé a échoué.' >&2
                        exit 1
                    ''' + "'''" + '''
                }
            }
        }''')
    commit('TP6 : approuver le JAR et documenter la vérification finale',
           'Jenkinsfile', 'README.md', '.gitignore', 'lab')
    git('push', 'origin', 'main')


def input_action(jenkins, number, decision, callback=None):
    base = f'{MAIN}/{number}/'

    def pending():
        try:
            return jenkins.get_json(base + 'wfapi/pendingInputActions')
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            return None

    action = poll(pending, 200)[0]
    if callback:
        callback(action['redirectApprovalUrl'].lstrip('/'))
    if decision == 'approve':
        jenkins.post(f'{base}input/{action["id"]}/proceedEmpty')
    else:
        jenkins.post(action['abortUrl'])


def promotion_main(decision, number=None):
    jenkins = Jenkins()
    if number is None and decision == 'approve':
        previous = jenkins.get_json(f'{MAIN}/api/json?tree=lastBuild[number]')['lastBuild']['number']
        scan(jenkins)
        number = next_build(jenkins, MAIN, previous)
    elif number is None:
        number = jenkins.trigger(MAIN, {'MODE_JDK': 'parallele'})
    label = 'tp6-approuve' if decision == 'approve' else 'tp6-refuse'
    print(f'{label} : en attente de la demande sur {MAIN}/{number}/', flush=True)
    def save_url(path):
        (PROOFS / f'{label}-input-url.txt').write_text(path, encoding='utf-8')
        if os.environ.get('CODE212_CAPTURE_INPUT') == '1':
            subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'lab' / 'captures.py'),
                            f'{label}-demande', path, '--find', 'Promouvoir le JAR'], cwd=ROOT, check=False)
    input_action(jenkins, number, decision, save_url)
    jenkins.done(MAIN, number, label, 'SUCCESS' if decision == 'approve' else 'ABORTED')
    if decision == 'approve':
        from hashlib import sha256
        for filename in ('reservations-1.0.0.jar', 'reservations-1.0.0.jar.sha256'):
            data, _ = jenkins.request(f'{MAIN}/{number}/artifact/target/{filename}')
            (ROOT / 'output' / filename).write_bytes(data)
        actual = sha256((ROOT / 'output' / 'reservations-1.0.0.jar').read_bytes()).hexdigest()
        expected = (ROOT / 'output' / 'reservations-1.0.0.jar.sha256').read_text().split()[0]
        if actual != expected:
            raise RuntimeError('Le JAR téléchargé diffère du JAR validé')


def promotion_pr():
    jenkins = Jenkins()
    number = json.loads((RUNTIME / 'pr.json').read_text())['number']
    child = f'job/{JOB}/job/PR-{number}'
    previous = jenkins.get_json(f'{child}/api/json?tree=lastBuild[number]')['lastBuild']['number']
    git('switch', BRANCH)
    try:
        git('merge', '--no-edit', 'main')
        proof = ROOT / 'lab' / 'PR.md'
        proof.write_text('Cette pull request sert à vérifier que la promotion reste réservée à main.\n', encoding='utf-8')
        commit('TP6 : vérifier les étapes ignorées sur la PR de démonstration', 'lab/PR.md')
        git('push', 'origin', BRANCH)
        scan(jenkins)
        jenkins.done(child, next_build(jenkins, child, previous), 'tp6-pr-sans-livraison', 'SUCCESS')
    finally:
        git('switch', 'main')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases', nargs='+')
    parser.add_argument('--resume-number', type=int)
    args = parser.parse_args()
    operations = {
        'threshold-red': lambda: threshold(80, 'FAILURE'),
        'threshold-green': lambda: threshold(40, 'SUCCESS'),
        'matrix-pipeline': matrix_pipeline,
        'matrix-warm': lambda: matrix_run('default', 'tp5-amorcage'),
        'matrix-sequential': lambda: matrix_run('sequentiel', 'tp5-sequentiel'),
        'matrix-parallel': lambda: matrix_run('parallele', 'tp5-parallele'),
        'promotion-pipeline': promotion_pipeline,
        'promotion-approve': lambda: promotion_main('approve', args.resume_number),
        'promotion-abort': lambda: promotion_main('abort'),
        'promotion-pr': promotion_pr,
    }
    for case in args.cases:
        try:
            operations[case]()
        except urllib.error.HTTPError as error:
            print(f'Jenkins HTTP {error.code}: {error.reason}', flush=True)
            raise
