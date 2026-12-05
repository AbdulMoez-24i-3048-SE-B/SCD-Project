"""Fine-tunes the scorer on a local NVIDIA GPU (same steps as train_colab.ipynb).

Runs inside the image from jobs/finetune/Dockerfile.train, which has CUDA, Unsloth and the pinned
training libraries, so nothing is installed on the laptop itself:

    docker build -f jobs/finetune/Dockerfile.train -t scorer-train .
    docker run --rm --gpus all -v "$PWD/data:/data" scorer-train

Reads data/finetune/train.jsonl and test.jsonl, writes the two GGUF files to data/models/ and a
summary (losses, minutes, GPU) to data/finetune/train_summary.json for config.yaml and the report.

An 8 GB card does not fit batch 4 at 2048 tokens, so the default is batch 2 with 8 accumulation steps:
the same effective batch of 16 as the notebook.
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

# Unsloth patches transformers and trl when imported, so it has to come first
from unsloth import FastLanguageModel  # isort: skip
from unsloth.chat_templates import train_on_responses_only  # isort: skip

import torch
from datasets import load_dataset
from trl import SFTConfig, SFTTrainer

MAX_LEN = 2048


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("/data"))
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--epochs", type=float, default=3)
    args = ap.parse_args()
    ft, models = args.data / "finetune", args.data / "models"
    models.mkdir(parents=True, exist_ok=True)

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="unsloth/Qwen2.5-1.5B-Instruct-bnb-4bit", max_seq_length=MAX_LEN, load_in_4bit=True)
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth", random_state=3407)

    ds = load_dataset("json", data_files={"train": str(ft / "train.jsonl"), "test": str(ft / "test.jsonl")})
    ds = ds.map(lambda b: {"text": [tokenizer.apply_chat_template(m, tokenize=False) for m in b["messages"]]},
                batched=True, remove_columns=ds["train"].column_names)
    # 10% of the training rows give the validation loss; test.jsonl stays untouched for the comparison
    split = ds["train"].train_test_split(test_size=0.1, seed=3407)

    trainer = SFTTrainer(
        model=model, tokenizer=tokenizer, train_dataset=split["train"], eval_dataset=split["test"],
        args=SFTConfig(
            dataset_text_field="text", max_seq_length=MAX_LEN, per_device_train_batch_size=args.batch,
            gradient_accumulation_steps=args.accum, num_train_epochs=args.epochs, learning_rate=2e-4,
            warmup_ratio=0.05, lr_scheduler_type="cosine", logging_steps=5, eval_strategy="steps", eval_steps=20,
            output_dir="/tmp/outputs", seed=3407, fp16=not torch.cuda.is_bf16_supported(),
            bf16=torch.cuda.is_bf16_supported(), report_to="none"))
    trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\n",
                                      response_part="<|im_start|>assistant\n")
    start = time.time()
    trainer.train()
    minutes = round((time.time() - start) / 60, 1)

    log = trainer.state.log_history
    train_losses = [x["loss"] for x in log if "loss" in x]
    val_losses = [x["eval_loss"] for x in log if "eval_loss" in x]
    summary = {"gpu": torch.cuda.get_device_name(0), "train_minutes": minutes,
               "final_train_loss": train_losses[-1] if train_losses else None,
               "final_val_loss": val_losses[-1] if val_losses else None,
               "batch": args.batch, "accumulation": args.accum, "epochs": args.epochs, "log": log}
    (ft / "train_summary.json").write_text(json.dumps(summary, indent=2))
    print("trained in", minutes, "min; train loss", summary["final_train_loss"], "val loss", summary["final_val_loss"])

    model.save_pretrained_gguf("/tmp/scorer-lora-v1", tokenizer, quantization_method="q4_k_m")
    base, btok = FastLanguageModel.from_pretrained("unsloth/Qwen2.5-1.5B-Instruct", max_seq_length=MAX_LEN,
                                                   load_in_4bit=False)
    base.save_pretrained_gguf("/tmp/qwen-base", btok, quantization_method="q4_k_m")
    outputs = (("/tmp/scorer-lora-v1", "scorer-lora-v1.Q4_K_M.gguf"), ("/tmp/qwen-base", "qwen-base.Q4_K_M.gguf"))
    for src, name in outputs:
        gguf = next(Path(src).glob("*.gguf"))
        shutil.copy(gguf, models / name)
        print("wrote", models / name)


if __name__ == "__main__":
    main()
