"""Play the TP1 and TP2 commits in the local Pipeline from SCM."""
import argparse
import subprocess
import urllib.error
import xml.etree.ElementTree as ET

from client import Jenkins, PROOFS, ROOT, config_pipeline


MAIN = 'src/main/java/ma/uca/code212/'
TEST = 'src/test/java/ma/uca/code212/ServiceReservationsTest.java'
RESERVATION = MAIN + 'Reservation.java'
SERVICE = MAIN + 'ServiceReservations.java'
VALID = 'debut.isBefore(autre.fin())'
REGRESSION = '!debut.isAfter(autre.fin())'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def replace(file, old, new):
    path = ROOT / file
    source = path.read_text(encoding='utf-8')
    if source.count(old) != 1:
        raise ValueError(f'{file}: expected one instance of {old!r}')
    path.write_text(source.replace(old, new), encoding='utf-8')


def commit(message, *files):
    git('add', '--', *files)
    git('commit', '-m', message)
    return git('rev-parse', 'HEAD')


def build(jenkins, label, result='SUCCESS', coverage=False):
    job = 'job/reservations-ci'
    sha = git('rev-parse', 'HEAD')
    jenkins.done(job, jenkins.trigger(job), label, result)
    log = (PROOFS / f'{label}.log').read_text(encoding='utf-8')
    if sha not in log:
        raise RuntimeError(f'{label}: commit {sha} absent from build output')
    print(f'  SHA {sha}', flush=True)
    if coverage:
        import json
        metadata = json.loads((PROOFS / f'{label}.json').read_text(encoding='utf-8'))
        path = f'{job}/{metadata["number"]}/artifact/target/site/jacoco/jacoco.xml'
        xml, _ = jenkins.request(path)
        (PROOFS / f'{label}-jacoco.xml').write_bytes(xml)
        for counter in ET.fromstring(xml).findall('counter'):
            if counter.attrib['type'] in ('LINE', 'BRANCH'):
                covered = int(counter.attrib['covered'])
                total = covered + int(counter.attrib['missed'])
                print(f'  {counter.attrib["type"]} {covered}/{total} ({covered / total:.2%})', flush=True)


def run(case):
    jenkins = Jenkins()
    if case == 'baseline':
        config_pipeline(jenkins)
        build(jenkins, 'tp1-vert')
    elif case == 'tp1-red':
        replace(RESERVATION, VALID, REGRESSION)
        commit('TP1 : reproduire le refus des créneaux contigus', RESERVATION)
        build(jenkins, 'tp1-rouge', 'FAILURE')
    elif case == 'tp1-fix':
        replace(RESERVATION, REGRESSION, VALID)
        commit('TP1 : rétablir les créneaux contigus', RESERVATION)
        build(jenkins, 'tp1-corrige')
    elif case == 'tp2-red':
        replace('Jenkinsfile', "                sh 'mvn -B clean verify'\n            }",
                "                sh 'mvn -B clean verify'\n            }\n            post {\n"
                "                always {\n                    junit 'target/surefire-reports/TEST-*.xml'\n"
                "                }\n            }")
        replace(RESERVATION, VALID, REGRESSION)
        commit('TP2 : publier le rapport JUnit malgré la régression', 'Jenkinsfile', RESERVATION)
        build(jenkins, 'tp2-junit-rouge', 'FAILURE')
    elif case == 'tp2-fix':
        replace(RESERVATION, REGRESSION, VALID)
        commit('TP2 : corriger la régression et conserver JUnit', RESERVATION)
        build(jenkins, 'tp2-junit-vert')
    elif case == 'tp2-reference':
        replace('pom.xml', '    <plugins>\n', '''    <plugins>
      <plugin>
        <groupId>org.jacoco</groupId>
        <artifactId>jacoco-maven-plugin</artifactId>
        <version>0.8.13</version>
        <executions>
          <execution>
            <id>jacoco-prepare-agent</id>
            <goals><goal>prepare-agent</goal></goals>
          </execution>
          <execution>
            <id>jacoco-report</id>
            <phase>verify</phase>
            <goals><goal>report</goal></goals>
          </execution>
        </executions>
      </plugin>
''')
        before = "            post {\n"
        coverage = '''            post {
                success {
                    recordCoverage tools: [[parser: 'JACOCO', pattern: 'target/site/jacoco/jacoco.xml']],
                        id: 'jacoco', name: 'JaCoCo', sourceCodeRetention: 'EVERY_BUILD'
                    archiveArtifacts artifacts: 'target/site/jacoco/jacoco.xml'
                }
'''
        replace('Jenkinsfile', before, coverage)
        commit('TP2 : mesurer et publier la couverture JaCoCo de référence', 'pom.xml', 'Jenkinsfile')
        build(jenkins, 'tp2-reference', coverage=True)
    elif case == 'tp2-before':
        replace(SERVICE, '    public synchronized List<Reservation> lister() {', '''    public synchronized List<Reservation> listerParMateriel(String code) {
        return reservations.stream()
            .filter(reservation -> reservation.materiel().equals(code))
            .toList();
    }

    public synchronized List<Reservation> lister() {''')
        commit('TP2 : ajouter le filtre par matériel sans nouveaux tests', SERVICE)
        build(jenkins, 'tp2-filtre-avant', coverage=True)
    elif case == 'tp2-after':
        replace(TEST, '    @Test\n    void refuseUnMaterielInconnu()', '''    @Test
    void leFiltreExclutLesAutresMateriels() {
        var camera = service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        service.reserver("VR-01", "Equipe B", debut, debut.plusHours(1));
        assertEquals(java.util.List.of(camera), service.listerParMateriel("CAM-01"));
    }

    @Test
    void leFiltrePeutRetournerUneListeVide() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertTrue(service.listerParMateriel("VR-01").isEmpty());
    }

    @Test
    void refuseUnMaterielInconnu()''')
        commit('TP2 : couvrir l’exclusion et le résultat vide du filtre', TEST)
        build(jenkins, 'tp2-filtre-apres', coverage=True)
    else:
        raise ValueError(case)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases', nargs='+')
    for case in parser.parse_args().cases:
        try:
            run(case)
        except urllib.error.HTTPError as error:
            print(error.read().decode(errors='replace')[:1600], flush=True)
            raise
