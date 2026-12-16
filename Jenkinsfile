pipeline {
    agent any

    options {
        skipDefaultCheckout()
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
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
        stage('Livraison de démonstration') {
            when { not { changeRequest() } }
            steps {
                echo 'Livraison autorisée par le Quality Gate'
            }
        }
    }
}
