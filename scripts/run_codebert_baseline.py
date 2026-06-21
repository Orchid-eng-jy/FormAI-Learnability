"""

CodeBERT fine-tuning baseline (CCF-B strong learner).

Requires: pip install torch transformers



Default 90k stratified subsample for feasible runtime on CPU.

Full dataset (246k): use --max-samples 0 with GPU; on 8GB VRAM see run_codebert_full.ps1.

"""



import argparse

import time

from pathlib import Path



import numpy as np

import torch

from sklearn.metrics import accuracy_score, f1_score

from torch.cuda.amp import GradScaler, autocast

from torch.utils.data import DataLoader, Dataset

from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup



from experiment_core import combine_text, load_dataset, metric_dict, save_json, stratified_split





class TextLabelDataset(Dataset):

    def __init__(self, texts, labels, label2id, tokenizer, max_length):

        self.texts = list(texts)

        self.labels = [label2id[y] for y in labels]

        self.tokenizer = tokenizer

        self.max_length = max_length



    def __len__(self):

        return len(self.texts)



    def __getitem__(self, idx):

        enc = self.tokenizer(

            self.texts[idx],

            truncation=True,

            max_length=self.max_length,

            padding="max_length",

            return_tensors="pt",

        )

        return {

            "input_ids": enc["input_ids"].squeeze(0),

            "attention_mask": enc["attention_mask"].squeeze(0),

            "labels": torch.tensor(self.labels[idx], dtype=torch.long),

        }





def _gpu_info(device: torch.device) -> dict:

    if device.type != "cuda":

        return {"gpu_name": None, "gpu_mem_gb": None}

    props = torch.cuda.get_device_properties(device)

    return {

        "gpu_name": props.name,

        "gpu_mem_gb": round(props.total_memory / (1024**3), 2),

    }





def train_epochs(

    model,

    loader,

    optimizer,

    scheduler,

    device,

    epochs: int,

    grad_accum_steps: int,

    fp16: bool,

    max_train_batches: int,

    log_interval: int,

    val_loader=None,

    y_val=None,

    labels=None,

    id2label=None,

):

    scaler = GradScaler(enabled=fp16)

    t0 = time.time()

    global_step = 0

    optimizer.zero_grad(set_to_none=True)

    epoch_history = []



    for epoch in range(epochs):

        print(f"epoch {epoch + 1}/{epochs}")

        model.train()

        running_loss = 0.0

        micro_steps = 0



        for step, batch in enumerate(loader):

            if max_train_batches > 0 and step >= max_train_batches:

                break



            batch = {k: v.to(device, non_blocking=True) for k, v in batch.items()}

            with autocast(enabled=fp16 and device.type == "cuda"):

                out = model(**batch)

                loss = out.loss / grad_accum_steps



            if fp16:

                scaler.scale(loss).backward()

            else:

                loss.backward()



            running_loss += out.loss.item()

            micro_steps += 1



            if micro_steps % grad_accum_steps == 0:

                if fp16:

                    scaler.step(optimizer)

                    scaler.update()

                else:

                    optimizer.step()

                optimizer.zero_grad(set_to_none=True)

                if scheduler is not None:

                    scheduler.step()

                global_step += 1

                if log_interval > 0 and global_step % log_interval == 0:

                    elapsed = time.time() - t0

                    print(

                        f"  step {global_step}/{len(loader) * epochs // grad_accum_steps} "

                        f"loss={running_loss / micro_steps:.4f} elapsed={elapsed:.0f}s"

                    )



        remainder = micro_steps % grad_accum_steps

        if remainder > 0:

            if fp16:

                scaler.step(optimizer)

                scaler.update()

            else:

                optimizer.step()

            optimizer.zero_grad(set_to_none=True)

            if scheduler is not None:

                scheduler.step()

            global_step += 1



        if val_loader is not None and y_val is not None and labels is not None and id2label is not None:

            y_pred_ids = predict(model, val_loader, device, fp16)

            y_pred = np.array([id2label[i] for i in y_pred_ids])

            val_m = metric_dict(y_val, y_pred, labels)

            epoch_history.append(

                {

                    "epoch": epoch + 1,

                    "val_macro_f1": val_m["macro_f1"],

                    "val_accuracy": val_m["accuracy"],

                    "val_unknown_recall": val_m["per_class_recall"].get("UNKNOWN (time out)"),

                }

            )

            print(

                f"  val macro_f1={val_m['macro_f1']:.4f} "

                f"unk_recall={val_m['per_class_recall'].get('UNKNOWN (time out)')}"

            )



    return time.time() - t0, global_step, epoch_history





@torch.no_grad()

def predict(model, loader, device, fp16: bool):

    model.eval()

    preds = []

    for batch in loader:

        batch.pop("labels")

        batch = {k: v.to(device, non_blocking=True) for k, v in batch.items()}

        with autocast(enabled=fp16 and device.type == "cuda"):

            logits = model(**batch).logits

        preds.extend(logits.argmax(dim=-1).cpu().numpy().tolist())

    return np.array(preds)





def main() -> None:

    parser = argparse.ArgumentParser()

    parser.add_argument("--result-dir", type=str, required=True)

    parser.add_argument("--max-samples", type=int, default=90000, help="0 = full dataset (~246k)")

    parser.add_argument("--split-seed", type=int, default=42)

    parser.add_argument("--model-name", type=str, default="microsoft/codebert-base")

    parser.add_argument("--max-length", type=int, default=256)

    parser.add_argument("--batch-size", type=int, default=16, help="Micro-batch size per forward pass")

    parser.add_argument("--eval-batch-size", type=int, default=0, help="0 = use 2x train batch-size")

    parser.add_argument("--gradient-accumulation-steps", type=int, default=1)

    parser.add_argument("--epochs", type=int, default=2)

    parser.add_argument("--lr", type=float, default=2e-5)

    parser.add_argument("--fp16", action="store_true", help="Mixed precision (recommended on 8GB GPU)")

    parser.add_argument("--num-workers", type=int, default=0)

    parser.add_argument("--log-interval", type=int, default=200)

    parser.add_argument("--max-train-batches", type=int, default=0, help="0=all batches per epoch")

    parser.add_argument("--save-epoch-history", action="store_true")

    args = parser.parse_args()



    result_dir = Path(args.result_dir).resolve()

    result_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    gpu = _gpu_info(device)

    eval_batch_size = args.eval_batch_size or max(args.batch_size * 2, 8)

    effective_batch = args.batch_size * args.gradient_accumulation_steps



    print(

        f"device={device} gpu={gpu['gpu_name']} mem_gb={gpu['gpu_mem_gb']} "

        f"micro_batch={args.batch_size} accum={args.gradient_accumulation_steps} "

        f"effective_batch={effective_batch} fp16={args.fp16}"

    )



    df = load_dataset(args.max_samples)

    record_count = len(df)

    idx_train, idx_val, idx_test, _, y_val, y_test, labels = stratified_split(df, args.split_seed)

    label2id = {l: i for i, l in enumerate(labels)}

    id2label = {i: l for l, i in label2id.items()}



    tokenizer = AutoTokenizer.from_pretrained(args.model_name)

    model = AutoModelForSequenceClassification.from_pretrained(

        args.model_name,

        num_labels=len(labels),

        id2label=id2label,

        label2id=label2id,

    )

    model.to(device)



    train_texts = combine_text(df.loc[idx_train]).tolist()

    val_texts = combine_text(df.loc[idx_val]).tolist()

    test_texts = combine_text(df.loc[idx_test]).tolist()

    y_train = df.loc[idx_train, "Vulnerability type"]



    train_ds = TextLabelDataset(train_texts, y_train, label2id, tokenizer, args.max_length)

    val_ds = TextLabelDataset(val_texts, y_val, label2id, tokenizer, args.max_length)

    test_ds = TextLabelDataset(test_texts, y_test, label2id, tokenizer, args.max_length)



    loader_kwargs = {"num_workers": args.num_workers, "pin_memory": device.type == "cuda"}

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, **loader_kwargs)

    val_loader = DataLoader(val_ds, batch_size=eval_batch_size, **loader_kwargs)

    test_loader = DataLoader(test_ds, batch_size=eval_batch_size, **loader_kwargs)



    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)

    micro_batches_per_epoch = (

        min(len(train_loader), args.max_train_batches) if args.max_train_batches > 0 else len(train_loader)

    )

    optimizer_steps_per_epoch = (micro_batches_per_epoch + args.gradient_accumulation_steps - 1) // args.gradient_accumulation_steps

    total_steps = optimizer_steps_per_epoch * args.epochs

    scheduler = get_linear_schedule_with_warmup(

        optimizer, num_warmup_steps=max(1, total_steps // 10), num_training_steps=total_steps

    )



    print(

        f"records={record_count} train={len(train_ds)} val={len(val_ds)} test={len(test_ds)} "

        f"steps/epoch={optimizer_steps_per_epoch} total_steps={total_steps}"

    )



    train_seconds, global_step, epoch_history = train_epochs(

        model,

        train_loader,

        optimizer,

        scheduler,

        device,

        args.epochs,

        args.gradient_accumulation_steps,

        args.fp16,

        args.max_train_batches,

        args.log_interval,

        val_loader=val_loader if args.save_epoch_history else None,

        y_val=y_val if args.save_epoch_history else None,

        labels=labels if args.save_epoch_history else None,

        id2label=id2label if args.save_epoch_history else None,

    )



    y_pred_ids = predict(model, test_loader, device, args.fp16)

    y_pred = np.array([id2label[i] for i in y_pred_ids])

    test_metrics = metric_dict(y_test, y_pred, labels)



    payload = {

        "model_name": "codebert_finetune",

        "pretrained": args.model_name,

        "max_samples": args.max_samples,

        "record_count": record_count,

        "full_dataset_mode": args.max_samples <= 0,

        "split_seed": args.split_seed,

        "device": str(device),

        "gpu_name": gpu["gpu_name"],

        "gpu_mem_gb": gpu["gpu_mem_gb"],

        "epochs": args.epochs,

        "lr": args.lr,

        "max_length": args.max_length,

        "batch_size": args.batch_size,

        "eval_batch_size": eval_batch_size,

        "gradient_accumulation_steps": args.gradient_accumulation_steps,

        "effective_batch_size": effective_batch,

        "fp16": args.fp16,

        "optimizer_steps": global_step,

        "train_seconds": train_seconds,

        "epoch_history": epoch_history if args.save_epoch_history else None,

        "test": test_metrics,

    }

    save_json(result_dir / "codebert_result.json", payload)

    print(

        f"CodeBERT test Macro-F1={test_metrics['macro_f1']:.4f}, "

        f"UNKNOWN recall={test_metrics['per_class_recall'].get('UNKNOWN (time out)')}, "

        f"train_time={train_seconds:.0f}s"

    )





if __name__ == "__main__":

    main()


