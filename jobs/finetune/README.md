# M10t – Fine-tuning pipeline

All commands run from the repository root with the system up (`docker compose up`), because the
dataset builder reads cards from the knowledge base and drafts labels through the tool layer.

| Step | Command | Who |
| --- | --- | --- |
| 1. Draft about 360 labels (60 ideas x 6 dimensions) | `KB_URL=http://localhost:8006 TOOLS_URL=http://localhost:8005 python -m finetune.build_dataset --ideas 60` | Ali |
| 2. Split by idea (25% of ideas go to test) | `python -m finetune.split` | Ali |
| 3. Hand-check the test examples (at least 60) | `python -m finetune.review --member "Abdul Moez" --part 1 --of 2` and `--member "Ali Ajmal" --part 2 --of 2` | Both |
| 4. Export train/test chat files, with checks | `python -m finetune.export` | Ali |
| 5. Train on Colab/Kaggle T4 | open `jobs/finetune/train_colab.ipynb`, upload `data/finetune/train.jsonl` and `test.jsonl`, run all | Ali |
| 6. Publish the GGUF files | GitHub → Releases → new release `scorer-v1` → attach `scorer-lora-v1.Q4_K_M.gguf` and `qwen-base.Q4_K_M.gguf` | Ali |
| 7. Compare models | start two llama.cpp servers (below), then `python -m finetune.evaluate --base http://localhost:8081 --tuned http://localhost:8082 --hosted` | Ali |

Run the PYTHONPATH from the repo root: `export PYTHONPATH=libs/schemas/src:jobs/finetune`.

Step 5 on a local NVIDIA GPU instead of Colab (Docker Desktop with WSL 2; tested setting for an 8 GB card):

```
docker build -f jobs/finetune/Dockerfile.train -t scorer-train .
docker run --rm --gpus all -v "$PWD/data:/data" scorer-train
```

It writes both GGUF files to `data/models/` and the losses, minutes and GPU to `data/finetune/train_summary.json`.
Batch 2 with 8 accumulation steps keeps the notebook's effective batch of 16 within 8 GB.

Serving both GGUF files locally for step 7:

```
docker run --rm -p 8081:8080 -v $PWD/data/models:/models ghcr.io/ggml-org/llama.cpp@sha256:9e7c030bddeb9cbaff272a4998bae7ddc6fb27fe218046d32be994beb87fe167 -m /models/qwen-base.Q4_K_M.gguf --port 8080 --host 0.0.0.0 -c 4096
docker run --rm -p 8082:8080 -v $PWD/data/models:/models ghcr.io/ggml-org/llama.cpp@sha256:9e7c030bddeb9cbaff272a4998bae7ddc6fb27fe218046d32be994beb87fe167 -m /models/scorer-lora-v1.Q4_K_M.gguf --port 8080 --host 0.0.0.0 -c 4096
```

Settings and results are recorded in `config.yaml`. Weights never go into git (`*.gguf` is in `.gitignore`).
Ideas in `eval/labelled_ideas.jsonl` (the tuning set) are excluded from the dataset automatically.
