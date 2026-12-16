# Réservation de matériel · Code 212

Service Java 17 pour un catalogue de matériel et la réservation de créneaux. Le domaine gère les réservations, les conflits horaires et les annulations en mémoire. Le serveur HTTP de démonstration expose trois routes GET et écoute uniquement sur la machine locale. Les opérations métier de création et d’annulation sont couvertes par les tests et restent dans le service Java.

## Démarrage local

Avec un JDK 17+, Maven 3.9+ et accès à Maven Central ou au miroir de l’établissement pour le premier build :

```sh
mvn -B clean verify
java -jar target/reservations-1.0.0.jar 8080
```

Depuis un second terminal :

```sh
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/materiels
curl -fsS http://127.0.0.1:8080/reservations
```

La première commande renvoie `ok`. Le catalogue contient trois matériels et une réservation de démonstration apparaît dans la liste. Arrêtez le serveur avec Ctrl+C.

Sur Windows, utilisez `curl.exe` dans PowerShell. Les rapports de tests se trouvent sous `target/surefire-reports/` et le rapport JaCoCo interactif sous `target/site/jacoco/index.html`.

## Jenkins sur le PC du labo

1. Démarrez Docker Desktop. Depuis la racine du dépôt, exécutez `docker compose -f lab/compose.yaml up -d`. Les volumes Docker conservent Jenkins, SonarQube et l’historique des builds.
2. Ouvrez [Jenkins](http://localhost:8180/). Connectez-vous avec `tp` et la valeur de `LAB_PASSWORD` dans `lab/.env`.
3. Ouvrez [`reservations-multibranch/main`](http://localhost:8180/job/reservations-multibranch/job/main/) puis **Build with Parameters**. Choisissez `parallele` ou `sequentiel`.
4. Pendant le build de `main`, ouvrez **Console Output**. Jenkins publie le rapport JUnit et JaCoCo, exécute Maven avec les deux JDK puis attend le verdict de [SonarQube](http://localhost:9100/dashboard?id=code212-reservations). Après un verdict vert, ouvrez la demande **Approbation** puis cliquez sur **Promouvoir**. La console affiche la vérification SHA-256, le statut `HTTP 200`, le corps `ok` et l’arrêt de Java. Cliquez sur **Abort** pour refaire le scénario de refus.
5. Dans le build terminé, **Tests** ouvre JUnit, **JaCoCo** ouvre les mesures, et **Artifacts** donne accès aux deux XML JUnit par JDK, au JAR et au fichier SHA-256. Le port de recette `8092` reste interne à Jenkins et le service s’arrête automatiquement.
6. Pour vérifier une pull request, ouvrez [`reservations-multibranch`](http://localhost:8180/job/reservations-multibranch/) puis **Scan Multibranch Pipeline Now**. Ouvrez le job `PR-1`. Les tests tournent sur les deux JDK et le pipeline saute l’approbation et la recette.

Pour vérifier le fichier livré depuis PowerShell, comparez `Get-FileHash -Algorithm SHA256 output/reservations-1.0.0.jar` avec `Get-Content output/reservations-1.0.0.jar.sha256`.

## Réinstaller le labo

Sur une nouvelle installation, créez `lab/.env` avec une valeur aléatoire pour `LAB_PASSWORD`, puis lancez `docker compose -f lab/compose.yaml up -d --build`. Le labo utilise les images Maven `maven:3.9.11-eclipse-temurin-17` et `maven:3.9.11-eclipse-temurin-21`, un Jenkins local avec accès au moteur Docker et SonarQube local. Réservez cet environnement aux sources de confiance du TP.

Avec Python installé, exécutez `python -X utf8 lab/sonar_lab.py setup` pour configurer le serveur Jenkins `SonarQube-Code212`, le projet `code212-reservations`, son Quality Gate et son webhook local. Depuis un clone HTTPS du dépôt de TP, `python -X utf8 lab/github_lab.py setup` configure GitHub Branch Source si Git Credential Manager dispose déjà de l’accès GitHub du propriétaire. Lancez ensuite **Scan Multibranch Pipeline Now**. Pour une configuration manuelle, utilisez un identifiant autorisé en lecture et en publication de statuts, puis activez la découverte des branches et des PR du dépôt en utilisant leur révision de tête. Les scripts `lab/first_tps.py` et `lab/final_tps.py` créent des commits et servent aux scénarios de démonstration dans l’ordre de l’énoncé.
