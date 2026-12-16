"""API helpers for the local Jenkins and SonarQube lab."""
import base64
import http.cookiejar
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request


ROOT = Path(__file__).resolve().parent.parent
PROOFS = ROOT / 'output' / 'preuves'
RUNTIME = ROOT / 'lab' / '.runtime'
JENKINS_URL = 'http://localhost:8180/'
SONAR_URL = 'http://localhost:9100/'


def lab_password():
    return dict(line.split('=', 1) for line in (ROOT / 'lab' / '.env').read_text().splitlines())['LAB_PASSWORD']


class Http:
    def __init__(self, url, user=None, password=None, token=None):
        self.url = url.rstrip('/') + '/'
        self.headers = {}
        if user is not None:
            value = base64.b64encode(f'{user}:{password}'.encode()).decode()
            self.headers['Authorization'] = f'Basic {value}'
        if token is not None:
            self.headers['Authorization'] = f'Bearer {token}'
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

    def request(self, path, *, form=None, body=None, content_type=None, method=None):
        headers = self.headers.copy()
        if form is not None:
            body = urllib.parse.urlencode(form).encode()
            content_type = 'application/x-www-form-urlencoded'
        if isinstance(body, str):
            body = body.encode()
        if content_type:
            headers['Content-Type'] = content_type
        req = urllib.request.Request(self.url + path.lstrip('/'), body, headers, method=method)
        with self.opener.open(req, timeout=35) as response:
            return response.read(), response.headers

    def get_json(self, path):
        return json.loads(self.request(path)[0])

    def post(self, path, **form):
        return self.request(path, form=form)[0]


class Jenkins(Http):
    def __init__(self):
        super().__init__(JENKINS_URL, 'tp', lab_password())
        data = self.get_json('crumbIssuer/api/json')
        self.headers[data['crumbRequestField']] = data['crumb']

    def config(self, name, xml):
        try:
            self.request(f'job/{name}/config.xml')
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            path = 'createItem?name=' + urllib.parse.quote(name)
        else:
            path = f'job/{name}/config.xml'
        self.request(path, body=xml, content_type='application/xml')

    def groovy(self, script):
        return self.post('scriptText', script=script).decode()

    def trigger(self, job, parameters=None):
        endpoint = 'buildWithParameters' if parameters else 'build'
        _, headers = self.request(f'{job}/{endpoint}', form=parameters or {})
        location = headers.get('Location', '')
        if '/queue/item/' not in location:
            raise RuntimeError(f'No queue item for {job}: {location}')
        queued = urllib.parse.urlsplit(location).path.strip('/')
        item = poll(lambda: self.get_json(f'{queued}/api/json').get('executable'), 90)
        return item['number']

    def done(self, job, number, label, expected, *, delay=500):
        prefix = f'{job}/{number}/'

        def get_result():
            metadata = self.get_json(prefix + 'api/json')
            return metadata if metadata['result'] else None

        data = poll(get_result, delay)
        log = self.request(prefix + 'consoleText')[0]
        PROOFS.mkdir(parents=True, exist_ok=True)
        (PROOFS / f'{label}.log').write_bytes(log)
        (PROOFS / f'{label}.json').write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f'{label}  {job} #{number}  {data["result"]}  {data["duration"] / 1000:.1f} s', flush=True)
        if data['result'] != expected:
            raise RuntimeError(f'{label}: expected {expected}, received {data["result"]}')
        return data


def poll(check, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(2)
    raise TimeoutError(f'No result after {seconds}s')


def config_pipeline(jenkins, remote='/course/repo/.git'):
    from xml.sax.saxutils import escape

    xml = f'''<flow-definition>
  <description>CI du service Code 212 · Pipeline script from SCM</description>
  <definition class="org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition">
    <scm class="hudson.plugins.git.GitSCM">
      <configVersion>2</configVersion>
      <userRemoteConfigs><hudson.plugins.git.UserRemoteConfig>
        <url>{escape(remote)}</url>
      </hudson.plugins.git.UserRemoteConfig></userRemoteConfigs>
      <branches><hudson.plugins.git.BranchSpec><name>*/main</name></hudson.plugins.git.BranchSpec></branches>
      <doGenerateSubmoduleConfigurations>false</doGenerateSubmoduleConfigurations>
      <submoduleCfg class="empty-list"/><extensions/>
    </scm>
    <scriptPath>Jenkinsfile</scriptPath><lightweight>false</lightweight>
  </definition>
  <disabled>false</disabled>
</flow-definition>'''
    jenkins.config('reservations-ci', xml)
