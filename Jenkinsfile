// CI/CD pipeline for the QR Ticketing project (Student 4)
// Jenkins runs directly on Windows, so every step uses "bat".
// Tests run inside a python container, so Python is not needed on the host.

pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    triggers {
        // Localhost cannot receive GitHub webhooks, so Jenkins checks the repo every 2 minutes.
        pollSCM('H/2 * * * *')
    }

    environment {
        REGISTRY_USER = 'lily14khadija'
        BOOKING_IMAGE = 'lily14khadija/booking-api'
        VALIDATION_IMAGE = 'lily14khadija/validation-service'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    // Short Git commit ID, used as the image version
                    env.IMAGE_TAG = bat(returnStdout: true, script: '@git rev-parse --short HEAD').trim()
                }
                echo "Image tag: ${env.IMAGE_TAG}"
            }
        }

        stage('Build') {
            steps {
                // Install dependencies in a clean container to prove the requirements install
                bat 'docker run --rm -v "%WORKSPACE%/booking-api:/app" -w /app python:3.12-slim pip install -q -r requirements.txt'
                bat 'docker run --rm -v "%WORKSPACE%/validation-service:/app" -w /app python:3.12-slim pip install -q -r requirements.txt'
            }
        }

        stage('Test') {
            steps {
                // A failing test returns a non-zero exit code: the stage fails and the pipeline stops here
                bat 'docker run --rm -v "%WORKSPACE%/booking-api:/app" -w /app python:3.12-slim sh -c "pip install -q -r requirements.txt && python -m pytest -q"'
                bat 'docker run --rm -v "%WORKSPACE%/validation-service:/app" -w /app python:3.12-slim sh -c "pip install -q -r requirements.txt && python -m pytest -q"'
            }
        }

        stage('Build Docker Images') {
            steps {
                // Each image gets the version tag directly (Tag Images stage below)
                bat 'docker build -t %BOOKING_IMAGE%:%IMAGE_TAG% booking-api'
                bat 'docker build -t %VALIDATION_IMAGE%:%IMAGE_TAG% validation-service'
            }
        }

        stage('Tag Images') {
            steps {
                // Also tag with the Jenkins build number: a second identifiable version
                bat 'docker tag %BOOKING_IMAGE%:%IMAGE_TAG% %BOOKING_IMAGE%:build-%BUILD_NUMBER%'
                bat 'docker tag %VALIDATION_IMAGE%:%IMAGE_TAG% %VALIDATION_IMAGE%:build-%BUILD_NUMBER%'
            }
        }

        stage('Push Images') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_PASS')]) {
                    bat 'echo %DH_PASS%| docker login -u %DH_USER% --password-stdin'
                    bat 'docker push %BOOKING_IMAGE%:%IMAGE_TAG%'
                    bat 'docker push %BOOKING_IMAGE%:build-%BUILD_NUMBER%'
                    bat 'docker push %VALIDATION_IMAGE%:%IMAGE_TAG%'
                    bat 'docker push %VALIDATION_IMAGE%:build-%BUILD_NUMBER%'
                    bat 'docker logout'
                }
            }
        }

        stage('Deploy') {
            steps {
                // Update the running Deployments to the new image, then wait for the rollout.
                // Needs the Deployments "booking-api" and "validation-service" from Student 5.
                bat 'kubectl set image deployment/booking-api booking-api=%BOOKING_IMAGE%:%IMAGE_TAG%'
                bat 'kubectl set image deployment/validation-service validation-service=%VALIDATION_IMAGE%:%IMAGE_TAG%'
                bat 'kubectl rollout status deployment/booking-api --timeout=120s'
                bat 'kubectl rollout status deployment/validation-service --timeout=120s'
            }
        }
    }

    post {
        success { echo "Pipeline OK: images tagged ${env.IMAGE_TAG} deployed." }
        failure { echo 'Pipeline FAILED: nothing was deployed.' }
    }
}
