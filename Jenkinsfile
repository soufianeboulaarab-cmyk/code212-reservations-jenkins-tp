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
                        id: 'jacoco', name: 'JaCoCo', sourceCodeRetention: 'EVERY_BUILD',
                        qualityGates: [[metric: 'LINE', baseline: 'PROJECT', threshold: 40.0, criticality: 'FAILURE']]
                    archiveArtifacts artifacts: 'target/site/jacoco/jacoco.xml'
                }
                always {
                    junit 'target/surefire-reports/TEST-*.xml'
                }
            }
        }
    }
}
