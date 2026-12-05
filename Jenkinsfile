// Delivery pipeline (Guide section 8.2). Runs after a merge to main (SCM polling every 2 minutes, since a
// GitHub webhook cannot reach a laptop) and nightly. A failed stage stops the pipeline; the deploy script
// undoes a rollout that does not become ready, so a bad release is never left running.
pipeline {
  agent any
  options {
    skipDefaultCheckout()
    disableConcurrentBuilds()
    buildDiscarder(logRotator(numToKeepStr: '20'))
  }
  triggers {
    pollSCM('H/2 * * * *')
    cron('H 2 * * *')
  }
  environment {
    REGISTRY = 'localhost:5000'
    INGRESS_IP = '192.168.49.2'   // minikube ip
  }
  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script { env.TAG = sh(script: 'git rev-parse --short=7 HEAD', returnStdout: true).trim() }
        echo "Building ${env.TAG}"
      }
    }
    stage('Build') {
      steps { sh 'bash scripts/push_images.sh build $TAG' }
    }
    stage('Push') {
      steps { sh 'bash scripts/push_images.sh push $TAG' }
    }
    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'minikube-kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/k8s_deploy.sh $TAG'
        }
      }
    }
    stage('Smoke') {
      steps {
        withCredentials([file(credentialsId: 'minikube-kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/smoke_test.sh'
        }
      }
    }
    stage('Eval') {
      when { triggeredBy 'TimerTrigger' }
      steps {
        withCredentials([file(credentialsId: 'minikube-kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/check_eval.sh $TAG'
        }
      }
    }
  }
  post {
    success { echo "Delivered ${env.TAG}" }
    failure { echo 'Pipeline failed, nothing promoted' }
  }
}
