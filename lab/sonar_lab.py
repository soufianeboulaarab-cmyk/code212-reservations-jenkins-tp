"""Set up the local SonarQube project and run the TP4 cases."""
import argparse
import json
from secrets import token_urlsafe
import urllib.error
from urllib.parse import urlencode

from client import Http, Jenkins, PROOFS, RUNTIME, SONAR_URL
from first_tps import SERVICE, TEST, build, commit, replace


KEY = 'code212-reservations'
GATE = 'Code 212 - couverture du nouveau code'


def configure():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    password_file = RUNTIME / 'sonar-admin.txt'
    if not password_file.exists():
        password = token_urlsafe(24)
        Http(SONAR_URL, 'admin', 'admin').post('api/users/change_password',
            login='admin', previousPassword='admin', password=password)
        password_file.write_text(password, encoding='utf-8')
    sonar = administrator()
    if not sonar.get_json(f'api/projects/search?projects={KEY}')['components']:
        sonar.post('api/projects/create', project=KEY, name='Code 212 · Réservations')
    gates = sonar.get_json('api/qualitygates/list')['qualitygates']
    if not any(gate['name'] == GATE for gate in gates):
        sonar.post('api/qualitygates/create', name=GATE)
    conditions = sonar.get_json('api/qualitygates/show?' + urlencode({'name': GATE}))['conditions']
    for condition in conditions:
        if condition['metric'] != 'new_coverage':
            sonar.post('api/qualitygates/delete_condition', id=condition['id'])
    if not any(condition['metric'] == 'new_coverage' for condition in conditions):
        sonar.post('api/qualitygates/create_condition', gateName=GATE, metric='new_coverage', op='LT', error='80')
    sonar.post('api/qualitygates/select', gateName=GATE, projectKey=KEY)
    webhooks = sonar.get_json(f'api/webhooks/list?project={KEY}')['webhooks']
    if not any(hook['name'] == 'Jenkins Code 212' for hook in webhooks):
        sonar.post('api/webhooks/create', project=KEY, name='Jenkins Code 212', url='http://jenkins:8080/sonarqube-webhook/')
    token_file = RUNTIME / 'sonar-token.txt'
    if not token_file.exists():
        token = json.loads(sonar.post('api/user_tokens/generate', name='jenkins-code212'))['token']
        token_file.write_text(token, encoding='utf-8')
    configure_jenkins(token_file.read_text(encoding='utf-8'))
    print('Projet, règle 80 %, webhook et identifiant sonar-code212 configurés', flush=True)


def administrator():
    password = (RUNTIME / 'sonar-admin.txt').read_text(encoding='utf-8')
    return Http(SONAR_URL, 'admin', password)


def configure_jenkins(token):
    script = '''
import com.cloudbees.plugins.credentials.CredentialsScope
import com.cloudbees.plugins.credentials.SystemCredentialsProvider
import com.cloudbees.plugins.credentials.domains.Domain
import hudson.plugins.sonar.SonarGlobalConfiguration
import hudson.plugins.sonar.SonarInstallation
import hudson.util.Secret
import org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl

def store = SystemCredentialsProvider.getInstance().getStore()
def domain = Domain.global()
def credential = new StringCredentialsImpl(CredentialsScope.GLOBAL, 'sonar-code212',
    'SonarQube local Code 212', Secret.fromString(TOKEN))
def previous = store.getCredentials(domain).find { it.id == credential.id }
if (previous) {
    store.updateCredentials(domain, previous, credential)
} else {
    store.addCredentials(domain, credential)
}
def config = SonarGlobalConfiguration.get()
def installation = new SonarInstallation('SonarQube-Code212', 'http://sonarqube:9000',
    credential.id, null, null, null, null, null, null)
config.setInstallations(([installation] + config.getInstallations().findAll {
    it.name != installation.name
}) as SonarInstallation[])
config.save()
println 'SonarQube-Code212 configuré'
'''.replace('TOKEN', json.dumps(token))
    response = Jenkins().groovy(script)
    if response.strip() != 'SonarQube-Code212 configuré':
        raise RuntimeError('Configuration SonarQube impossible: ' + response.splitlines()[0])


def snapshot(label):
    sonar = administrator()
    status = sonar.get_json(f'api/qualitygates/project_status?projectKey={KEY}')
    webhooks = sonar.get_json(f'api/webhooks/list?project={KEY}')
    (PROOFS / f'{label}-quality-gate.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    (PROOFS / f'{label}-webhook.json').write_text(json.dumps(webhooks, indent=2), encoding='utf-8')
    print(status['projectStatus'], flush=True)


def run(case):
    if case == 'setup':
        configure()
    elif case == 'reference':
        replace('Jenkinsfile', ",\n                        qualityGates: [[metric: 'LINE', baseline: 'PROJECT', threshold: 40.0, criticality: 'FAILURE']]", '')
        replace('Jenkinsfile', '    }\n}', '''        stage('Analyse SonarQube') {
            when { not { changeRequest() } }
            steps {
                withSonarQubeEnv('SonarQube-Code212') {
                    sh ''' + "'''" + '''
                        test -d target/classes
                        test -s target/site/jacoco/jacoco.xml
                        mvn -B org.sonarsource.scanner.maven:sonar-maven-plugin:3.11.0.3922:sonar \\
                            -Dsonar.projectKey=code212-reservations \\
                            -Dsonar.coverage.jacoco.xmlReportPaths=target/site/jacoco/jacoco.xml
                    ''' + "'''" + '''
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
        stage('Livraison de démonstration') {
            when { not { changeRequest() } }
            steps {
                echo 'Livraison autorisée par le Quality Gate'
            }
        }
    }
}''')
        commit('TP4 : analyser le code et bloquer la livraison au Quality Gate', 'Jenkinsfile')
        build(Jenkins(), 'tp4-reference')
        sonar = administrator()
        analysis = sonar.get_json(f'api/project_analyses/search?project={KEY}&ps=1')['analyses'][0]['key']
        sonar.post('api/new_code_periods/set', project=KEY, type='SPECIFIC_ANALYSIS', value=analysis)
        snapshot('tp4-reference')
    elif case == 'red':
        replace(SERVICE, '    public synchronized List<Reservation> listerParMateriel(String code) {', '''    public synchronized List<String> materielsDisponibles(LocalDateTime debut, LocalDateTime fin) {
        verifierCreneau(debut, fin);
        var disponibles = new ArrayList<String>();
        for (String code : catalogue.keySet()) {
            if (estLibre(code, debut, fin)) {
                disponibles.add(code);
            }
        }
        disponibles.sort(String::compareTo);
        return List.copyOf(disponibles);
    }

    public synchronized boolean estDisponible(String code, LocalDateTime debut, LocalDateTime fin) {
        if (code == null || !catalogue.containsKey(code)) {
            throw new IllegalArgumentException("Matériel inconnu");
        }
        verifierCreneau(debut, fin);
        return estLibre(code, debut, fin);
    }

    private void verifierCreneau(LocalDateTime debut, LocalDateTime fin) {
        if (debut == null || fin == null || !debut.isBefore(fin)) {
            throw new IllegalArgumentException("Créneau invalide");
        }
    }

    private boolean estLibre(String code, LocalDateTime debut, LocalDateTime fin) {
        for (Reservation reservation : reservations) {
            if (code.equals(reservation.materiel())
                    && debut.isBefore(reservation.fin())
                    && reservation.debut().isBefore(fin)) {
                return false;
            }
        }
        return true;
    }

    public synchronized List<Reservation> listerParMateriel(String code) {''')
        commit('TP4 : introduire la recherche de disponibilités sans nouveaux tests', SERVICE)
        build(Jenkins(), 'tp4-gate-refuse', 'FAILURE')
        snapshot('tp4-gate-refuse')
    elif case == 'green':
        replace(TEST, '    @Test\n    void leFiltreExclutLesAutresMateriels()', '''    @Test
    void lesMaterielsDisponiblesSontTriesEtExcluentCeuxQuiSontOccupes() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertEquals(java.util.List.of("3D-01", "VR-01"),
            service.materielsDisponibles(debut.plusMinutes(15), debut.plusMinutes(45)));
    }

    @Test
    void laDisponibiliteRespecteLesBornesDuCreneau() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertFalse(service.estDisponible("CAM-01", debut, debut.plusHours(1)));
        assertTrue(service.estDisponible("CAM-01", debut.plusHours(1), debut.plusHours(2)));
        assertTrue(service.estDisponible("CAM-01", debut.minusHours(1), debut));
        assertTrue(service.estDisponible("VR-01", debut, debut.plusHours(1)));
    }

    @Test
    void laDisponibiliteValideLeMaterielEtLeCreneau() {
        assertThrows(IllegalArgumentException.class, () -> service.estDisponible(null, debut, debut.plusHours(1)));
        assertThrows(IllegalArgumentException.class, () -> service.estDisponible("ABSENT", debut, debut.plusHours(1)));
        assertThrows(IllegalArgumentException.class, () -> service.estDisponible("CAM-01", null, debut));
        assertThrows(IllegalArgumentException.class, () -> service.materielsDisponibles(debut, null));
        assertThrows(IllegalArgumentException.class, () -> service.materielsDisponibles(debut, debut));
    }

    @Test
    void leFiltreExclutLesAutresMateriels()''')
        commit('TP4 : couvrir les disponibilités et valider le Quality Gate', TEST)
        build(Jenkins(), 'tp4-gate-accepte')
        snapshot('tp4-gate-accepte')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases', nargs='+', choices=['setup', 'reference', 'red', 'green'])
    for case in parser.parse_args().cases:
        try:
            run(case)
        except urllib.error.HTTPError as error:
            print(error.read().decode(errors='replace')[:1200], flush=True)
            raise
