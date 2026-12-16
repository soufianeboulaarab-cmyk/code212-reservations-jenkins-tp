"""Connect the private GitHub lab repository and its Jenkins multibranch job."""
import argparse
import json
import os
import subprocess
import urllib.error

from client import Http, Jenkins, PROOFS, ROOT, RUNTIME, poll
from first_tps import REGRESSION, RESERVATION, VALID, commit, git, replace


REPO = 'code212-reservations-jenkins-tp'
JOB = 'reservations-multibranch'
BRANCH = 'tp3/creneaux-adjacents'


def github():
    env = {**os.environ, 'GCM_INTERACTIVE': 'never', 'GIT_TERMINAL_PROMPT': '0'}
    result = subprocess.run(
        ['git', 'credential', 'fill'], input='protocol=https\nhost=github.com\n\n',
        capture_output=True, text=True, cwd=ROOT, env=env, check=True,
    )
    auth = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    api = Http('https://api.github.com/', token=auth['password'])
    api.headers['Accept'] = 'application/vnd.github+json'
    return api, auth['password']


def send(api, path, values, method='POST'):
    body, _ = api.request(path, body=json.dumps(values), content_type='application/json', method=method)
    return json.loads(body) if body else None


def setup(api, token, owner):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    state = RUNTIME / 'github-repo.json'
    if state.exists():
        saved = json.loads(state.read_text())
        repo = api.get_json('repos/' + saved['full_name'])
    else:
        expected_origin = f'https://github.com/{owner}/{REPO}.git'
        if 'origin' in git('remote').splitlines() and git('remote', 'get-url', 'origin') == expected_origin:
            repo = api.get_json(f'repos/{owner}/{REPO}')
        else:
            repo = send(api, 'user/repos', {
                'name': REPO,
                'private': True,
                'description': 'Code 212 · laboratoire des six TP Jenkins',
            })
        state.write_text(json.dumps({'full_name': repo['full_name']}, indent=2))
    if not repo['private'] or repo['owner']['login'] != owner:
        raise RuntimeError('The lab requires a private repository owned by the signed-in user')

    if 'origin' not in git('remote').splitlines():
        git('remote', 'add', 'origin', repo['clone_url'])
    if git('remote', 'get-url', 'origin') != repo['clone_url']:
        raise RuntimeError('The existing origin points to a different repository')
    print(repo['html_url'], flush=True)
    return repo


def configure(jenkins, owner, repo, token):
    params = ', '.join(json.dumps(value) for value in (owner, repo, token, JOB))
    script = '''
import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import com.cloudbees.plugins.credentials.domains.Domain
import com.cloudbees.plugins.credentials.impl.UsernamePasswordCredentialsImpl
import jenkins.branch.BranchSource
import jenkins.model.Jenkins
import org.jenkinsci.plugins.github_branch_source.BranchDiscoveryTrait
import org.jenkinsci.plugins.github_branch_source.GitHubSCMSource
import org.jenkinsci.plugins.github_branch_source.OriginPullRequestDiscoveryTrait
import org.jenkinsci.plugins.workflow.multibranch.WorkflowMultiBranchProject

def (owner, repo, token, name) = [PARAMETERS]
def store = SystemCredentialsProvider.getInstance().getStore()
def domain = Domain.global()
def credential = new UsernamePasswordCredentialsImpl(CredentialsScope.GLOBAL,
    'github-code212', 'GitHub · dépôt privé Code 212', owner, token)
def previous = store.getCredentials(domain).find { it.id == credential.id }
if (previous) {
    store.updateCredentials(domain, previous, credential)
} else {
    store.addCredentials(domain, credential)
}

def jenkins = Jenkins.get()
def job = jenkins.getItem(name) ?: jenkins.createProject(WorkflowMultiBranchProject, name)
def source = new GitHubSCMSource(owner, repo)
source.setId('code212-github')
source.setCredentialsId(credential.id)
source.setTraits([new BranchDiscoveryTrait(1), new OriginPullRequestDiscoveryTrait(2)])
job.getSourcesList().replaceBy([new BranchSource(source)])
job.save()
println 'GitHub Branch Source configuré'
'''.replace('PARAMETERS', params)
    response = jenkins.groovy(script)
    if response.strip() != 'GitHub Branch Source configuré':
        raise RuntimeError('Configuration GitHub Branch Source impossible: ' + response.splitlines()[0])


def scan(jenkins):
    jenkins.post(f'job/{JOB}/build', delay='0sec')


def next_build(jenkins, child, minimum=0):
    def last_build():
        try:
            result = jenkins.get_json(f'{child}/api/json?tree=lastBuild[number]')
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise
        number = (result.get('lastBuild') or {}).get('number', 0)
        return number if number > minimum else None

    return poll(last_build, 180)


def record_status(api, owner, number, sha, label):
    status = api.get_json(f'repos/{owner}/{REPO}/commits/{sha}/status')
    (PROOFS / f'{label}-github-status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    pr = api.get_json(f'repos/{owner}/{REPO}/pulls/{number}')
    proof = {'url': pr['html_url'], 'number': pr['number'], 'sha': sha, 'state': status['state']}
    (PROOFS / f'{label}-pr.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')


def demo(api, owner):
    jenkins = Jenkins()
    main = f'job/{JOB}/job/main'
    scan(jenkins)
    jenkins.done(main, next_build(jenkins, main), 'tp3-indexation-main', 'SUCCESS')
    git('switch', '-c', BRANCH)
    try:
        replace(RESERVATION, VALID, REGRESSION)
        broken_sha = commit('TP3 : régression des créneaux contigus sur la PR', RESERVATION)
        git('push', '-u', 'origin', BRANCH)
        pr = send(api, f'repos/{owner}/{REPO}/pulls', {
            'title': 'TP3 · Vérifier les créneaux contigus', 'head': BRANCH, 'base': 'main',
            'body': 'Exercice CI du TP3. Cette PR reproduit puis corrige la régression sur les créneaux adjacents.',
        })
        (RUNTIME / 'pr.json').write_text(json.dumps({'number': pr['number'], 'url': pr['html_url']}))
        print(pr['html_url'], flush=True)
        child = f'job/{JOB}/job/PR-{pr["number"]}'
        scan(jenkins)
        red = next_build(jenkins, child)
        jenkins.done(child, red, 'tp3-pr-rouge', 'FAILURE')
        record_status(api, owner, pr['number'], broken_sha, 'tp3-pr-rouge')
        replace(RESERVATION, REGRESSION, VALID)
        fixed_sha = commit('TP3 : corriger la régression dans la même PR', RESERVATION)
        git('push', 'origin', BRANCH)
        scan(jenkins)
        jenkins.done(child, next_build(jenkins, child, red), 'tp3-pr-verte', 'SUCCESS')
        record_status(api, owner, pr['number'], fixed_sha, 'tp3-pr-verte')
        log, _ = jenkins.request(f'job/{JOB}/indexing/consoleText')
        (PROOFS / 'tp3-indexation.log').write_bytes(log)
    finally:
        git('switch', 'main')


def require_jenkins(api, owner):
    statuses = json.loads((PROOFS / 'tp3-pr-verte-github-status.json').read_text())['statuses']
    contexts = sorted({status['context'] for status in statuses if status['state'] == 'success'
                       and 'jenkins' in status['context'].lower()})
    if not contexts:
        raise RuntimeError('Aucun statut Jenkins réussi à rendre obligatoire')
    try:
        result = send(api, f'repos/{owner}/{REPO}/branches/main/protection', {
            'required_status_checks': {'strict': False, 'contexts': contexts},
            'enforce_admins': False, 'required_pull_request_reviews': None, 'restrictions': None,
        }, method='PUT')
    except urllib.error.HTTPError as error:
        result = {'http_status': error.code, **json.loads(error.read())}
    (PROOFS / 'tp3-protection-main.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result.get('required_status_checks', result)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['setup', 'demo', 'protection'])
    args = parser.parse_args()
    api, token = github()
    owner = api.get_json('user')['login']
    try:
        if args.operation == 'setup':
            repo = setup(api, token, owner)
            configure(Jenkins(), owner, repo['name'], token)
        elif args.operation == 'demo':
            demo(api, owner)
        else:
            require_jenkins(api, owner)
    except urllib.error.HTTPError as error:
        print(error.read().decode(errors='replace')[:1200], flush=True)
        raise
