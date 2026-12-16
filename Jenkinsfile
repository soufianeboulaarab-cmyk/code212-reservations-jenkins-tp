def verifierJdk(String version) {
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
    agent any

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
    }

    parameters {
        choice(name: 'MODE_JDK', choices: ['parallele', 'sequentiel'], description: 'Ordonnancement des deux builds Maven')
    }
    stages {
        stage('Checkout') {
            steps {
                script {
                    def source = checkout scm
                    env.REVISION_TP = source.GIT_COMMIT
                    echo "SHA traité ${env.REVISION_TP}"
                }
            }
        }

        stage('Vérification Maven') {
            steps {
                sh 'mvn -B clean verify'
            }
            post {
                success {
                    recordCoverage tools: [[parser: 'JACOCO', pattern: 'target/site/jacoco/jacoco.xml']],
                        id: 'jacoco', name: 'JaCoCo', sourceCodeRetention: 'EVERY_BUILD'
                    archiveArtifacts artifacts: 'target/site/jacoco/jacoco.xml'
                }
                always {
                    junit 'target/surefire-reports/TEST-*.xml'
                }
            }
        }
        stage('Comparaison JDK 17 et 21') {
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
        stage('Analyse SonarQube') {
            when { not { changeRequest() } }
            steps {
                withSonarQubeEnv('SonarQube-Code212') {
                    sh '''
                        test -d target/classes
                        test -s target/site/jacoco/jacoco.xml
                        mvn -B org.sonarsource.scanner.maven:sonar-maven-plugin:3.11.0.3922:sonar \
                            -Dsonar.projectKey=code212-reservations \
                            -Dsonar.coverage.jacoco.xmlReportPaths=target/site/jacoco/jacoco.xml
                    '''
                }
            }
        }
        stage('Quality Gate') {
            when { not { changeRequest() } }
            steps {
                timeout(time: 5, unit: 'MINUTES') {
                    waitForQualityGate abortPipeline: true
                }
            }
        }
        stage('Archiver le JAR') {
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
                    sh '''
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
                    '''
                }
            }
        }
    }
}
