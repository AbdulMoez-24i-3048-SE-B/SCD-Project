# Idea Validator: Idea Generator with Go/No-Go

CS4032 Software Construction and Design, Fall 2026. Abdul Moez (24i-3048) and Ali Ajmal (24i-3049).

A student describes their skills and time. The system finds problems people are complaining about
(GitHub, Hacker News, Product Hunt), suggests project ideas that fit, and gives each idea a GO, PIVOT, NO-GO or
INSUFFICIENT EVIDENCE verdict with the evidence behind it. Language models score; the verdict itself is
decided by plain code (M11) from rules in `config/verdict.yaml`.

See `COLD-START.md` for bringing everything back up after a restart.

## Layout

| Path | What is there |
| --- | --- |
| `services/` | One folder per module, each with its own Dockerfile: gateway (M1), profile (M2), orchestrator (M3), scouts (M4), tools (M5), kb (M6), analyst (M7), ideation (M8), validators (M9), scorer (M10), verdict (M11), critic (M12), agentops (M13), ui |
| `jobs/` | ingestion (M6i), finetune (M10t), evaluation (M13 harness, tuning, drift) |
| `libs/schemas` | Shared Pydantic formats, used on both sides of every call |
| `config/`, `rubrics/`, `prompts/` | Verdict rules, budgets, tool policy; versioned rubrics and prompts |
| `eval/` | Retrieval set, labelled tuning set, evaluation baseline |
| `k8s/` | Kubernetes manifests |
| `.github/workflows/`, `Jenkinsfile` | Pull request checks; delivery pipeline |
| `docs/` | Report, decision records, AI-usage log |

## 1. Run it with Docker Compose (development)

Needs Docker Desktop.

```
cp .env.example .env          # set POSTGRES_PASSWORD and JWT_SECRET; add the API keys you have
docker compose up --build -d
docker compose ps             # every service "running"
```

- UI: http://localhost:5173 (register, fill in the profile, then Discover or Validate)
- API: http://localhost:8000/health
- AgentOps dashboard: http://localhost:8013/dashboard

Load the knowledge base from the committed snapshot (no internet needed):

```
docker compose --profile jobs run --rm ingestion snapshot-in --file /data/snapshot/cards.jsonl
```

Without `GEMINI_API_KEY` the scorers cannot run, and Validate ends with INSUFFICIENT EVIDENCE.

## 2. Run the tests

```
pip install -r requirements-dev.txt
ruff check . && mypy services && pytest
cd services/ui && npm ci && npm test
```

## 3. Deploy to Kubernetes (minikube)

Needs minikube and kubectl. Calico is the network plugin because it enforces NetworkPolicy.

```
minikube start --cni=calico --cpus=4 --memory=8g --kubernetes-version=v1.31.4
minikube addons enable registry
minikube addons enable ingress
minikube addons enable metrics-server
```

Forward the registry so images pushed to `localhost:5000` land in minikube (leave it running):

```
docker run -d --name registry-fwd --network=host alpine:3.21 \
  sh -c "apk add --no-cache socat && socat TCP-LISTEN:5000,reuseaddr,fork TCP:$(minikube ip):5000"
```

Build, push and deploy one commit (on Windows run these from Git Bash):

```
TAG=$(git rev-parse --short=7 HEAD)
bash scripts/push_images.sh build $TAG
bash scripts/push_images.sh push $TAG
bash scripts/k8s_secrets.sh         # once: creates the app-secrets Secret from .env
bash scripts/k8s_deploy.sh $TAG
kubectl get pods -n idea-validator  # every pod Running and ready
```

Load the knowledge base (keep the mount running in its own terminal while the Job runs):

```
minikube mount ./data:/mnt/data
kubectl delete job kb-import -n idea-validator --ignore-not-found
sed "s/IMAGE_TAG/$TAG/" k8s/50-jobs.yaml | kubectl apply -f - -l job=kb-import
```

Open the UI: run `minikube tunnel` in its own terminal, add
`127.0.0.1 idea-validator.local api.idea-validator.local` to the hosts file
(`C:\Windows\System32\drivers\etc\hosts`), then open http://idea-validator.local.

### Fine-tuned scorer

Download `scorer-lora-v1.Q4_K_M.gguf` from the `scorer-v1` GitHub release into `data/models/` and write its
checksum next to it (`cd data/models && sha256sum scorer-lora-v1.Q4_K_M.gguf > scorer-lora-v1.Q4_K_M.gguf.sha256`).
Then, with the mount running:

```
kubectl delete job model-import -n idea-validator --ignore-not-found
sed "s/IMAGE_TAG/$TAG/" k8s/50-jobs.yaml | kubectl apply -f - -l job=model-import
kubectl scale deploy/model-server -n idea-validator --replicas=1
kubectl patch configmap service-urls -n idea-validator --type merge -p '{"data":{"SCORER_BACKEND":"local"}}'
kubectl rollout restart deploy/scorer -n idea-validator
```

### Checks

| Check | Command |
| --- | --- |
| NetworkPolicy both ways (only M5 reaches the internet) | `bash scripts/netpol_test.sh` |
| Smoke test | `bash scripts/smoke_test.sh` |
| Requests and limits from measurements | `bash scripts/measure_resources.sh` while the eval Job runs |
| Autoscaler | `kubectl get hpa -n idea-validator` |
| Rolling update | `kubectl set image deploy/gateway gateway=localhost:5000/gateway:<other tag> -n idea-validator` then `kubectl rollout status deploy/gateway -n idea-validator` |
| Rollback | `kubectl rollout undo deploy/gateway -n idea-validator` |
| Evaluation Job | `bash scripts/check_eval.sh $TAG` |

## 4. Jenkins (delivery)

Jenkins runs in a container that uses Docker Desktop's engine and sits on minikube's Docker network.

```
docker build -t jenkins-iv -f jenkins/Dockerfile .
docker run -d --name jenkins --network minikube --group-add 0 -p 8081:8080 \
  -v jenkins_home:/var/jenkins_home -v //var/run/docker.sock:/var/run/docker.sock jenkins-iv
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
bash scripts/jenkins_kubeconfig.sh
```

In http://localhost:8081: finish the setup wizard, then

1. Manage Jenkins, Credentials, add a **Secret file** with id `minikube-kubeconfig` from
   `kubeconfig-jenkins.yaml` in your home folder, then delete that file.
2. New Item, **Pipeline**, "Pipeline script from SCM", Git, this repository, branch `*/main`,
   script path `Jenkinsfile`.

The pipeline polls GitHub every 2 minutes (a webhook cannot reach a laptop) and runs the evaluation
stage nightly. Stages: checkout, build and tag by commit SHA, push, deploy, smoke test, nightly
evaluation against `eval/verdict/baseline.json`. A failure stops the pipeline.

## 5. Evaluation and tuning

See `jobs/evaluation/README.md`: labelling the tuning set, running the harness, tuning thresholds, and
the drift report that runs after each ingestion.
