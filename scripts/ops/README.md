# Ops scripts

Shortcuts for running the Kubernetes (minikube) stack from **Git Bash** on Windows. Run them from the project folder:

```
cd path/to/SCD-Project      # the folder you cloned
bash scripts/ops/<script>.sh
```

Docker Desktop must be running first. `minikube tunnel` still needs its own **Administrator PowerShell** window. A script can't open it for you, but every script checks it and tells you when it's missing.

| Situation | Command |
| --- | --- |
| Turned the laptop on, want the app back | `bash scripts/ops/cold_start.sh` |
| Pulled or merged new code, want it live | `bash scripts/ops/redeploy.sh` |
| Test a branch before merging it | `bash scripts/ops/redeploy.sh feat/show-the-working` |
| Changed only one or two services | `bash scripts/ops/rollout.sh ui orchestrator` |
| Changed `config/verdict.yaml`, `budgets.yaml`, `tools.yaml` or `k8s/01-config.yaml` | `bash scripts/ops/rollout.sh config` |
| Clear the orchestrator's 6-hour cache | `bash scripts/ops/rollout.sh restart orchestrator` |
| A rollout broke something | `bash scripts/ops/rollout.sh undo <service>` |
| What is running, and is it healthy? | `bash scripts/ops/status.sh` |
| Why is a service failing? | `bash scripts/ops/logs.sh <service>`, add `-f` to follow, `--previous` after a crash |
| Fetch new data now | `bash scripts/ops/ingest.sh` |
| Evaluation after a rubric change | `bash scripts/ops/eval.sh` |
| Done for the day, free the memory | `bash scripts/ops/stop.sh` |

Service names: `gateway profile orchestrator verdict critic agentops tools scouts kb analyst ideation validators scorer ui`.

## What each one does

- **cold_start.sh** starts minikube if needed and recreates the registry forwarder when the minikube IP changed. It checks that the registry still has the images for the tag the cluster runs, and rebuilds any that are missing. It restarts pods stuck on `ImagePullBackOff`, waits for every deployment, then checks the hosts entry and the tunnel and runs the smoke test. It doesn't deploy new code.
- **redeploy.sh [branch]** builds all 16 images from the current checkout, or from `branch` after switching to it and pulling. It then pushes them, runs `scripts/k8s_deploy.sh` and the smoke test. If a service doesn't come up, `k8s_deploy.sh` rolls it back. Set `SKIP_SMOKE=1` to skip the smoke test.
- **rollout.sh** changes part of the system:
  - `<service...>` rebuilds only those images, switches those deployments to them and waits. Anything that doesn't become ready is undone.
  - `config` re-applies the config files and restarts only the services that read them. It restarts everything if `service-urls` changed.
  - `restart` and `undo` restart or roll back the named services.
- **status.sh** shows pods, the image tag each service runs, the registry contents, cron jobs, and whether the browser can reach the app.
- **logs.sh**, **ingest.sh**, **eval.sh**, **stop.sh** do what the table says.

## Tags

Images are tagged with the short commit hash. With uncommitted changes the tag gets a `-dirtyHHMMSS` suffix, so a test build never overwrites the image of a real commit. After `rollout.sh <service>` the services can run different tags; the next `redeploy.sh` puts them all on one tag again.

## When something goes wrong

- **"Docker is not running"**: start Docker Desktop and wait until it says it's running.
- **"nothing answers on port 80"**: open PowerShell as Administrator, run `minikube tunnel` and leave that window open.
- **"the missing images are for X but this checkout is at Y"** (cold start): run `git checkout X` and then cold start again, or deploy what you have with `redeploy.sh`.
- **"you have uncommitted changes"** (redeploy with a branch): commit or `git stash` first.
- **A pod keeps restarting**: `bash scripts/ops/logs.sh <service> --previous`.
