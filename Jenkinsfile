// =====================================================================
//  NovaCart CI/CD pipeline  (Declarative Pipeline syntax)
//
//  Push to GitHub -> webhook -> this pipeline:
//    1 Code Fetch -> 2 Build -> 3 Unit Tests -> 4 Docker Images ->
//    5 Functional Tests -> 6 Deploy to Kubernetes -> 7 Monitoring -> 8 Cleanup
//
//  Golden rule of declarative pipelines: if any step fails, the stage fails
//  and ALL LATER STAGES ARE SKIPPED. That is how a failed build or a failed
//  test stops broken code from ever reaching Kubernetes.
//
//  Jenkins needs: plugins Git, GitHub, Pipeline, Docker Pipeline, JUnit,
//  HTML Publisher, Credentials Binding, Workspace Cleanup, Timestamper,
//  and a "Username with password" credential with ID  dockerhub-creds
//  (username = DockerHub name, password = a DockerHub ACCESS TOKEN).
// =====================================================================

pipeline {

    // Run on any available Jenkins agent (here: the built-in node on EC2).
    // Individual stages override this with a Docker container agent.
    agent any

    options {
        skipDefaultCheckout()                // we check out explicitly in Stage 1, so it shows in the log
        timestamps()                         // time on every log line (Timestamper plugin)
        timeout(time: 90, unit: 'MINUTES')   // kill a stuck build instead of hanging forever
        buildDiscarder(logRotator(numToKeepStr: '15'))
        disableConcurrentBuilds()            // two deploys at once would fight over the cluster
    }

    // Start automatically when GitHub sends a push webhook (GitHub plugin).
    triggers {
        githubPush()
    }

    // "Build with Parameters" form. Webhook builds use the default values.
    parameters {
        booleanParam(name: 'KEEP_DEPLOYMENT', defaultValue: false,
                     description: 'Skip the Cleanup stage (use for demos: rolling update, HPA, Grafana)')
        string(name: 'CLEANUP_DELAY_MIN', defaultValue: '15',
               description: 'Minutes to wait before Cleanup, to verify the app and dashboards')
        booleanParam(name: 'INSTALL_MONITORING', defaultValue: true,
                     description: 'Install/upgrade Prometheus + Grafana in Stage 7')
    }

    // Variables available to every stage (and to shell steps as $NAME).
    environment {
        DOCKERHUB_USER = 'mazhar035'   // <-- CHANGE THIS
        NS             = 'novacart'                  // Kubernetes namespace
        PIP_NO_CACHE_DIR = '1'                       // no pip cache inside build containers
    }

    stages {

        // =============================================================
        // STAGE 1 - CODE FETCH
        // =============================================================
        stage('1. Code Fetch') {
            steps {
                // `checkout scm` = clone the repo/branch this job is configured with.
                checkout scm
                sh '''
                    echo "=============== SOURCE INFORMATION ==============="
                    echo "Repository : $(git config --get remote.origin.url)"
                    echo "Branch     : ${GIT_BRANCH}"
                    echo "Commit     : $(git log -1 --pretty='%H')"
                    echo "Author     : $(git log -1 --pretty='%an <%ae>')"
                    echo "Message    : $(git log -1 --pretty='%s')"
                    echo "Checkout   : OK - $(git ls-files | wc -l) tracked files"
                    echo "=================================================="
                '''
                script {
                    // IMAGE_TAG = build number + short commit, e.g. 17-a1b2c3d.
                    // Unique per build -> Kubernetes always sees a change, and you can
                    // trace any running pod back to the exact commit and build.
                    env.SHORT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.IMAGE_TAG = "${env.BUILD_NUMBER}-${env.SHORT_SHA}"
                    currentBuild.description = "tag ${env.IMAGE_TAG}"
                }
                echo "Images in this build will be tagged: ${env.IMAGE_TAG}"
            }
        }

        // =============================================================
        // STAGE 2 - BUILD
        // Each service installs its dependencies inside a clean python
        // container (Docker as the build agent). The three run in parallel.
        // =============================================================
        stage('2. Build') {
            failFast true        // one branch fails -> abort the other two immediately
            parallel {
                stage('catalog') {
                    agent {
                        docker {
                            image 'python:3.12-slim'
                            reuseNode true      // same workspace as the main node, so Stage 3 finds the venv
                        }
                    }
                    steps {
                        dir('services/catalog-service') {
                            sh '''
                                python -m venv .venv
                                . .venv/bin/activate
                                pip install --upgrade pip -q
                                pip install -r requirements.txt
                                python -m compileall -q .      # syntax check every .py file
                                python -c "import main; print('catalog imports OK')"
                            '''
                        }
                    }
                }
                stage('order') {
                    agent { docker { image 'python:3.12-slim'; reuseNode true } }
                    steps {
                        dir('services/order-service') {
                            sh '''
                                python -m venv .venv && . .venv/bin/activate
                                pip install --upgrade pip -q
                                pip install -r requirements.txt
                                python -m compileall -q .
                                python -c "import main; print('order imports OK')"
                            '''
                        }
                    }
                }
                stage('frontend') {
                    agent { docker { image 'python:3.12-slim'; reuseNode true } }
                    steps {
                        dir('services/frontend') {
                            sh '''
                                python -m venv .venv && . .venv/bin/activate
                                pip install --upgrade pip -q
                                pip install -r requirements.txt
                                python -m compileall -q .
                                python -c "import app; print('frontend imports OK')"
                            '''
                        }
                    }
                }
            }
        }

        // =============================================================
        // STAGE 3 - UNIT TESTS (pytest)
        // pytest exits non-zero if any test fails -> the stage fails ->
        // images are never built from broken code.
        // =============================================================
        stage('3. Unit Tests') {
            parallel {
                stage('catalog') {
                    agent { docker { image 'python:3.12-slim'; reuseNode true } }
                    steps {
                        dir('services/catalog-service') {
                            sh '. .venv/bin/activate && pytest tests -v --junitxml=reports/unit.xml'
                        }
                    }
                }
                stage('order') {
                    agent { docker { image 'python:3.12-slim'; reuseNode true } }
                    steps {
                        dir('services/order-service') {
                            sh '. .venv/bin/activate && pytest tests -v --junitxml=reports/unit.xml'
                        }
                    }
                }
                stage('frontend') {
                    agent { docker { image 'python:3.12-slim'; reuseNode true } }
                    steps {
                        dir('services/frontend') {
                            sh '. .venv/bin/activate && pytest tests -v --junitxml=reports/unit.xml'
                        }
                    }
                }
            }
            post {
                // `always` = run even when tests failed, so you can SEE which ones failed.
                always {
                    junit testResults: 'services/*/reports/unit.xml', allowEmptyResults: false
                }
            }
        }

        // =============================================================
        // STAGE 4 - DOCKER IMAGES
        // Build one image per service, tag it twice (IMAGE_TAG + latest),
        // push both to DockerHub. Kubernetes deploys IMAGE_TAG, never latest.
        // =============================================================
        stage('4. Docker Images') {
            steps {
                script {
                    // folder name -> image name
                    def images = [
                        'catalog-service': 'novacart-catalog',
                        'order-service'  : 'novacart-order',
                        'frontend'       : 'novacart-frontend'
                    ]
                    // withRegistry logs in to DockerHub with the stored credential
                    // (the password never appears in the log) and logs out afterwards.
                    docker.withRegistry('https://index.docker.io/v1/', 'dockerhub-creds') {
                        images.each { folder, name ->
                            def img = docker.build("${DOCKERHUB_USER}/${name}:${IMAGE_TAG}",
                                                   "--label project=novacart services/${folder}")
                            img.push()            // pushes :IMAGE_TAG
                            img.push('latest')    // also moves :latest to this build
                            echo "Pushed ${DOCKERHUB_USER}/${name}:${IMAGE_TAG}"
                        }
                    }
                }
                sh 'docker images --filter label=project=novacart'
            }
        }

        // =============================================================
        // STAGE 5 - FUNCTIONAL TESTS (Selenium)
        // Start the JUST-BUILT images + Postgres + a Selenium Chrome in a
        // temporary Compose network, then drive real user journeys.
        // =============================================================
        stage('5. Functional Tests') {
            steps {
                sh 'docker compose -f docker-compose.test.yml -p novacart-test up -d'
                sh 'docker compose -f docker-compose.test.yml -p novacart-test ps'
                // Run pytest in a throw-away python container that joins the test network,
                // so it can reach http://frontend:5000 and http://selenium:4444 by name.
                // --user keeps report files owned by jenkins (so cleanWs can delete them).
                sh '''
                    mkdir -p reports/screenshots
                    docker run --rm --network novacart-test \
                        --user "$(id -u):$(id -g)" -e HOME=/tmp \
                        -e BASE_URL=http://frontend:5000 \
                        -e SELENIUM_URL=http://selenium:4444 \
                        -e SCREENSHOT_DIR=/w/reports/screenshots \
                        -v "$PWD":/w -w /w python:3.12-slim sh -c '
                            python -m venv /tmp/venv && . /tmp/venv/bin/activate &&
                            pip install -q -r tests/functional/requirements.txt &&
                            pytest tests/functional -v \
                                --junitxml=reports/functional.xml \
                                --html=reports/functional.html --self-contained-html'
                '''
            }
            post {
                always {
                    junit testResults: 'reports/functional.xml', allowEmptyResults: true
                    publishHTML(target: [
                        reportName: 'Selenium Report', reportDir: 'reports',
                        reportFiles: 'functional.html', keepAll: true,
                        alwaysLinkToLastBuild: true, allowMissing: true
                    ])
                    // Screenshots exist only for FAILED tests (see tests/functional/conftest.py).
                    archiveArtifacts artifacts: 'reports/screenshots/*.png', allowEmptyArchive: true
                    // Logs help when a test fails because a container crashed.
                    sh 'docker compose -f docker-compose.test.yml -p novacart-test logs --no-color > reports/compose.log 2>&1 || true'
                    archiveArtifacts artifacts: 'reports/compose.log', allowEmptyArchive: true
                    sh 'docker compose -f docker-compose.test.yml -p novacart-test down -v --remove-orphans || true'
                }
            }
        }

        // =============================================================
        // STAGE 6 - DEPLOY TO KUBERNETES (Minikube)
        // =============================================================
        stage('6. Deploy to Kubernetes') {
            steps {
                sh '''
                    echo "== Cluster =="
                    kubectl cluster-info
                    kubectl get nodes -o wide

                    echo "== Namespace, database secret, storage, database =="
                    kubectl apply -f k8s/namespace.yaml
                    '''
                withCredentials([
                    string(credentialsId: 'postgres-password',
                           variable: 'DB_PASSWORD')
                ]) {
                    sh 'bash scripts/create-secrets.sh postgres'
                }
                sh '''
                    kubectl apply -f k8s/postgres/pv.yaml
                    kubectl apply -f k8s/postgres/pvc.yaml
                    kubectl apply -f k8s/postgres/service.yaml
                    kubectl apply -f k8s/postgres/deployment.yaml
                    kubectl rollout status deploy/postgres -n $NS --timeout=180s

                    echo "== Application services (image tag ${IMAGE_TAG}) =="
                    for svc in catalog order frontend; do
                        # Fill the placeholders, then pipe the result straight into kubectl.
                        sed -e "s|DOCKERHUB_USER|${DOCKERHUB_USER}|g" \
                            -e "s|IMAGE_TAG|${IMAGE_TAG}|g" \
                            k8s/$svc/deployment.yaml | kubectl apply -f -
                        kubectl apply -f k8s/$svc/service.yaml
                    done
                    kubectl apply -f k8s/catalog/hpa.yaml

                    # Wait until every new pod is READY (readiness probes pass).
                    # On a re-deploy this IS the rolling update.
                    for svc in catalog order frontend; do
                        kubectl rollout status deploy/$svc -n $NS --timeout=240s
                    done
                '''
            }
        }

        stage('6b. Verify Deployment') {
            steps {
                sh '''
                    echo "== Everything in the namespace =="
                    kubectl get deploy,rs,pods,svc,hpa,pvc -n $NS -o wide
                    kubectl get pv novacart-pg-pv

                    echo "== PVC must be Bound to our PV =="
                    test "$(kubectl get pvc postgres-pvc -n $NS -o jsonpath='{.status.phase}')" = "Bound"

                    echo "== Images actually running (must be ${IMAGE_TAG}) =="
                    kubectl get deploy -n $NS -o custom-columns=NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image

                    echo "== Smoke test through the NodePort =="
                    URL="http://$(minikube ip):30080"
                    for path in /healthz / /status /orders; do
                        code=$(curl -s -o /dev/null -w "%{http_code}" "$URL$path")
                        echo "GET $path -> $code"
                        test "$code" = "200"
                    done

                    echo "== Self-healing check: delete one frontend pod =="
                    VICTIM=$(kubectl get pod -n $NS -l app=frontend -o jsonpath='{.items[0].metadata.name}')
                    kubectl delete pod "$VICTIM" -n $NS --wait=false
                    curl -s -o /dev/null -w "site during failure -> %{http_code}\\n" "$URL/"
                    kubectl rollout status deploy/frontend -n $NS --timeout=120s
                    kubectl get pods -n $NS -l app=frontend
                    echo "Replacement pod created; ${VICTIM} is gone."
                '''
            }
        }

        // =============================================================
        // STAGE 7 - MONITORING (Prometheus + Grafana via Helm)
        // =============================================================
        stage('7. Monitoring') {
            when { expression { params.INSTALL_MONITORING } }
            steps {
                    withCredentials([
                    string(credentialsId: 'grafana-password',
                        variable: 'GRAFANA_PASSWORD')
                ]) {
            sh 'bash scripts/create-secrets.sh grafana'
        }
                sh '''
                    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
                    helm repo update
                    # upgrade --install = install the first time, upgrade afterwards (idempotent).
                    helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
                        -n monitoring --create-namespace \
                        -f monitoring/values.yaml --wait --timeout 15m

                    kubectl apply -f monitoring/servicemonitor.yaml
                    kubectl apply -f monitoring/dashboards/

                    kubectl get pods,svc -n monitoring
                    echo "Prometheus: http://$(minikube ip):30090   Grafana: http://$(minikube ip):30300"

                    echo "== Waiting for Prometheus to scrape the NovaCart targets =="
                    PROM="http://$(minikube ip):30090"
                    for i in $(seq 1 20); do
                        UP=$(curl -s "$PROM/api/v1/query?query=sum(up%7Bnamespace%3D%22novacart%22%7D)" \
                             | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(int(float(r[0]['value'][1])) if r else 0)")
                        echo "novacart targets UP: $UP"
                        [ "$UP" -ge 5 ] && break
                        sleep 15
                    done
                '''
            }
        }

        // =============================================================
        // STAGE 8 - CLEANUP
        // Wait so you can check the app and Grafana, then remove everything.
        // Skipped when KEEP_DEPLOYMENT is ticked (for demos).
        // =============================================================
        stage('8. Cleanup') {
            when {
    allOf {
        triggeredBy 'UserIdCause'
        expression { !params.KEEP_DEPLOYMENT }
    }
}
            steps {
                echo "Verification window: ${params.CLEANUP_DELAY_MIN} minute(s). Check the app and Grafana now."
                sleep(time: params.CLEANUP_DELAY_MIN.toInteger(), unit: 'MINUTES')
                sh '''
                    echo "== Kubernetes application resources =="
                    kubectl delete -f load/hpa-load.yaml --ignore-not-found
                    kubectl delete hpa --all -n $NS --ignore-not-found
                    # Deleting the namespace removes its Deployments, ReplicaSets, Pods,
                    # Services, PVC and Secret in one step.
                    kubectl delete namespace $NS --ignore-not-found --wait=true --timeout=180s
                    # The PV is cluster-wide, so it must be deleted separately.
                    kubectl delete pv novacart-pg-pv --ignore-not-found

                    echo "== Monitoring stack =="
                    helm uninstall monitoring -n monitoring || true
                    kubectl delete namespace monitoring --ignore-not-found --wait=true --timeout=180s
                    # Helm leaves the Prometheus Operator CRDs behind on purpose; remove them too.
                    kubectl get crd -o name | grep monitoring.coreos.com | xargs -r kubectl delete

                    echo "== Docker containers and images =="
                    docker compose -f docker-compose.test.yml -p novacart-test down -v --remove-orphans || true
                    docker ps -aq --filter label=project=novacart | xargs -r docker rm -f
                    docker images -q --filter label=project=novacart | sort -u | xargs -r docker rmi -f
                    docker image prune -f

                    echo "== Proof that it is all gone =="
                    kubectl get ns
                    kubectl get pv
                    docker images --filter label=project=novacart
                '''
            }
        }
    }

    // Runs after all stages, whatever happened.
    post {
        success {
            echo "SUCCESS: ${DOCKERHUB_USER}/novacart-*:${env.IMAGE_TAG} built, tested and deployed."
        }
        failure {
            echo "FAILED in stage: check the red stage in Stage View. Later stages were skipped on purpose."
        }
        always {
            cleanWs(deleteDirs: true, notFailBuild: true)   // empty the workspace for the next build
        }
    }
}
