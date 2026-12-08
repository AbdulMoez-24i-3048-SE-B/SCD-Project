# Cold start and recovery

How to bring the Idea Validator up after a reboot or a Docker Desktop / minikube restart, and what to do when something does not come back. Full first-time setup is in `README.md`. On Windows run every command from Git Bash.

## Where the app runs

| Stack | UI | API | Started by |
| --- | --- | --- | --- |
| Docker Compose | http://localhost:5173 | http://localhost:8000/health | `docker compose up -d` |
| Kubernetes (minikube) | http://idea-validator.local | http://api.idea-validator.local | `minikube start`, plus the steps below (tunnel as Administrator, hosts entry) |
| Jenkins | http://localhost:8081 | | `docker start jenkins` |

Use one stack at a time for a demo. Compose is the quicker one to start.

Demo logins are in `DEMO-LOGINS.md` (local file, ignored by git). Compose and Kubernetes have separate databases, so each login works on one stack only.

## A. Docker Compose

```
docker compose up -d
docker compose ps                  # every service "running"
```

- Local fine-tuned scorer: `docker compose --profile model up -d`, with `SCORER_BACKEND=local` in `.env`.
- Hosted scorer (Groq): `SCORER_BACKEND=hosted` and the key in `.env`. The key stays in `.env` and is never committed.
- Knowledge base empty after a volume reset: `docker compose --profile jobs run --rm ingestion snapshot-in --file /data/snapshot/cards.jsonl`
- A changed `config/tools.yaml` does not reach a running container: `docker compose cp config/tools.yaml tools:/app/config/tools.yaml`, then `docker compose restart tools`.

## B. Kubernetes (minikube)

1. Start Docker Desktop, then `minikube start`. Wait for `Done!`.
2. **Recreate the registry forwarder.** It bakes in the minikube IP when it starts, so after a restart it can point at a dead address. Symptom: `docker push` ends with `EOF`.
   ```
   docker rm -f registry-fwd
   docker run -d --name registry-fwd --network=host alpine:3.21 \
     sh -c "apk add --no-cache socat && socat TCP-LISTEN:5000,reuseaddr,fork TCP:$(minikube ip):5000"
   ```
   Wait about 10 seconds. Push to `localhost:5000`, not to the port that minikube prints (for example 63562). That port is only a hint for the Docker driver; the forwarder above is what this project uses.
3. **Check whether the registry kept its images.** The addon's store is not persistent, so after a restart it can be empty. Pods that were already running keep their cached images, but CronJobs and any restarted pod pull again and fail with `ImagePullBackOff` (`not found`).
   ```
   curl -s http://localhost:5000/v2/_catalog
   ```
   If the list is empty or misses a service, push again:
   ```
   TAG=$(git rev-parse --short=7 HEAD)
   bash scripts/push_images.sh build $TAG
   bash scripts/push_images.sh push $TAG
   ```
   The manifests carry the tag they were deployed with. A pod that asks for a different tag than the one you pushed stays in `ImagePullBackOff`. Read the exact tag with `kubectl describe pod <pod> -n idea-validator | tail -15`, then build and push that tag.
4. Check the pods: `kubectl get pods -n idea-validator`. Every pod should be `Running` and `1/1`. A pod that was waiting on the registry recovers by itself after the push, or delete it so a new one starts.
5. **Open the UI.** Three things must all be true:
   - `minikube tunnel` is running in its own terminal opened **as Administrator** (Start menu, right-click PowerShell, Run as administrator). Leave it open for the whole session. It must be started again after every reboot or minikube restart.
   - The hosts file `C:\Windows\System32\drivers\etc\hosts` contains `127.0.0.1 idea-validator.local api.idea-validator.local`. Edit it with Notepad as Administrator. Check with `grep idea-validator /c/Windows/System32/drivers/etc/hosts`; it prints nothing if the line is missing.
   - You type `http://idea-validator.local` with the `http://` prefix (use a private window if the browser cached an earlier failure).
6. Quick check: `bash scripts/smoke_test.sh`.

If the UI does not open, test the chain from the inside out:

```
kubectl get pods -n ingress-nginx      # controller 1/1 Running
kubectl get ingress -n idea-validator  # ADDRESS filled in
curl -s -o /dev/null -w "direct: %{http_code}\n" -H "Host: idea-validator.local" http://127.0.0.1/
```

- `direct: 000`: nothing listens on port 80, so the tunnel is not running (or was not started as Administrator). Start it and test again.
- `direct: 200` but the browser fails: the hosts entry is missing (see above).
- Port 80 taken by another program: `netstat -ano | findstr ":80"` in PowerShell shows which.

Notes:

- `kubectl is version 1.36 ... may have incompatibilities with Kubernetes 1.31` is a warning only.
- Run the ingestion job by hand: `kubectl delete job ingestion-manual -n idea-validator --ignore-not-found`, then `kubectl create job ingestion-manual --from=cronjob/ingestion -n idea-validator`. Its `ingest` init container uses the `ingestion` image and its `drift` container uses the `evaluation` image, so both must be in the registry.
- One-off Jobs (`kb-import`, `model-import`) are kept for 24 hours after they finish, and applying one again in that time fails with `field is immutable`. Delete the old one first: `kubectl delete job kb-import -n idea-validator --ignore-not-found`.
- Hosted scorer: `SCORER_BACKEND` is in the `service-urls` ConfigMap, then `kubectl rollout restart deploy/scorer -n idea-validator`.

## C. Jenkins

```
docker start jenkins
```

Open http://localhost:8081. There is no fixed login. The username and password are the ones created in the setup wizard, and they survive restarts because `jenkins_home` is a volume. On a fresh volume the one-time password is:

```
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

To start over, run `docker rm -f jenkins` and `docker volume rm jenkins_home`, then repeat section 4 of `README.md`. This deletes the account, the `minikube-kubeconfig` credential and the pipeline job.

## D. Getting a verdict other than INSUFFICIENT EVIDENCE

The evidence gate runs before scoring, and it needs at least 3 sources on at least 2 platforms. Ideas in an area the knowledge base does not cover end in INSUFFICIENT EVIDENCE whatever the scorer says. The orchestrator also caches each step for 6 hours, abstentions included. After a failed run, restart it to clear the cache: `docker compose restart orchestrator`, or `kubectl rollout restart deploy/orchestrator -n idea-validator`.

An input that reached GO (BORDERLINE, 75/100):

- Profile: skills `python, fastapi, react, pytorch, docker, sql`; 15 h/week; 16 weeks; team of 2; free GPU; goal portfolio; interests `ai, education, developer tools`.
- Title: Cost and shared-memory dashboard for small teams running AI coding agents
- Customer: small software teams that use several AI coding agents daily
- Description: Small developer teams now run several AI coding agents side by side (Claude Code, Codex, Cursor, OpenCode, Qwen Code) and complain that they cannot see what each agent costs per task, and that what one agent learns about the codebase is lost for the others. This open-source, self-hosted dashboard reads the session logs of each agent, shows token cost per task, per developer and per agent in one view, and keeps a shared project memory that every coding agent can query. Unlike single-agent tools, it compares cost across different agents for the whole team. It targets teams of 2 to 10 developers who self-host, and stores all logs on the team's own server, with no customer data and no dependency on one vendor's API.

Challenge on a verdict lowers one dimension by 0.5 and its confidence by 0.1 (`config/verdict.yaml`), so the score drops. A verdict near a threshold can change after a challenge.
