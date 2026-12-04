// Delivery pipeline (Guide Section 8.2): runs after merge and nightly.
// checkout -> build (tag = first 7 chars of the commit) -> push (GHCR) -> deploy to the
// test cluster -> smoke test; nightly also -> full evaluation vs the stored baseline.
// Any failure stops the pipeline, and a failed smoke test rolls the deployment back.
//
// Jenkins credentials (never in the repository):
//   ghcr        username + token with write:packages, for docker push
//   kubeconfig  secret file: `kind get kubeconfig --name gonogo --internal`
pipeline {
  agent any

  triggers {
    pollSCM('H/2 * * * *')   // a GitHub webhook cannot reach Jenkins on a laptop
    cron('H 2 * * *')        // nightly evaluation
  }

  options {
    timestamps()
    disableConcurrentBuilds()
    timeout(time: 60, unit: 'MINUTES')
  }

  environment {
    TAG = "${env.GIT_COMMIT.take(7)}"
    REGISTRY = 'ghcr.io/zubairilyas1'
    SERVICES = 'verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops ui'
  }

  stages {
    stage('Checkout') {
      steps { checkout scm }
    }

    stage('Build') {
      steps {
        sh '''
          for svc in $SERVICES; do
            docker build -f services/$svc/Dockerfile -t $REGISTRY/gonogo-$svc:$TAG .
          done
        '''
      }
    }

    stage('Push') {
      steps {
        withCredentials([usernamePassword(credentialsId: 'ghcr',
                                          usernameVariable: 'GHCR_USER',
                                          passwordVariable: 'GHCR_TOKEN')]) {
          sh 'echo "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin'
          sh 'bash scripts/push_images.sh "$TAG"'
        }
      }
    }

    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/deploy.sh "$TAG"'
        }
      }
      post {
        // A rollout that never becomes ready (e.g. the image cannot be pulled) skips Smoke,
        // so roll back here too; deploy.sh sets every image before waiting on any.
        failure {
          withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
            sh 'bash scripts/rollback.sh'
          }
        }
      }
    }

    stage('Smoke') {
      environment {
        // Inside the Jenkins container localhost:8080 is Jenkins itself; the kind ingress
        // is the control-plane node on the shared `kind` Docker network.
        BASE_URL = 'http://gonogo-control-plane/api'
        // The UI has no /ready; smoke_test.sh checks it through the ingress instead.
        SERVICES = 'verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops'
      }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/smoke_test.sh'
        }
      }
      post {
        failure {
          withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
            sh 'bash scripts/rollback.sh'
          }
        }
      }
    }

    stage('Eval') {
      when { triggeredBy 'TimerTrigger' }   // nightly only
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh 'bash scripts/run_eval.sh'
          sh 'python3 scripts/check_eval.py eval/results/latest.json eval/baseline.json'
        }
      }
    }
  }

  post {
    always { sh 'docker logout ghcr.io || true' }
  }
}
