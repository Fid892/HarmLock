#!/usr/bin/env python3
"""Reproducible, read-only evaluation script for the HarmLock severity classifier.

Evaluates a saved HarmLock checkpoint (e.g. XLM-RoBERTa + BiLSTM) against an
untouched labeled CSV split without modifying the checkpoint or dataset.

Zero extra dependencies beyond the backend ML runtime (torch, transformers, numpy).

Example (WSL):
    python backend/ml_service/evaluate_model.py \
        --test-csv /path/to/test.csv \
        --out-dir /path/to/eval_out \
        --batch-size 64
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
from transformers import AutoTokenizer

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if __package__:
    from .model import LABEL_NAMES, LABEL_TO_ID, load_checkpoint  # noqa: E402
    from .text_normalizer import clean_text_detailed  # noqa: E402
else:
    from ml_service.model import LABEL_NAMES, LABEL_TO_ID, load_checkpoint  # noqa: E402
    from ml_service.text_normalizer import clean_text_detailed  # noqa: E402

NUM_LABELS = len(LABEL_NAMES)
ML_SCRIPT_RE = re.compile(r"[\u0D00-\u0D7F]")
LATIN_RE = re.compile(r"[A-Za-z]")


def load_dotenv_defaults(env_path: Path) -> Dict[str, str]:
    """Read key=value defaults from backend/.env without printing secrets."""
    values: Dict[str, str] = {}
    if not env_path.is_file():
        return values
    with env_path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, val = stripped.split("=", 1)
            key = key.strip()
            if key.startswith("HARMLOCK_"):
                values[key] = val.strip().strip('"').strip("'")
    return values


def classify_malayalam_script(text: str) -> str:
    """Classify Malayalam-tagged text into native script, Manglish, or code-mixed."""
    has_ml = bool(ML_SCRIPT_RE.search(text))
    has_lat = bool(LATIN_RE.search(text))
    if has_ml and has_lat:
        return "code_mixed_ml+latin"
    if has_ml:
        return "malayalam_script_only"
    if has_lat:
        return "latin_only_manglish"
    return "other_symbols_only"


def detect_column(fieldnames: Sequence[str], candidates: Sequence[str], purpose: str) -> str:
    for col in candidates:
        if col in fieldnames:
            return col
    raise ValueError(f"Missing {purpose} column. Tried {list(candidates)}, found {list(fieldnames)}")


def load_eval_rows(
    csv_path: Path,
    languages_filter: Optional[set[str]] = None,
    use_raw_text: bool = False,
) -> Tuple[List[dict], dict]:
    """Load evaluation CSV read-only, reporting dropped blank/invalid rows."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header: {csv_path}")
        cols = list(reader.fieldnames)
        label_col = detect_column(cols, ("proposed_severity", "severity", "label"), "severity label")
        text_col = (
            detect_column(cols, ("raw_text", "comment_text", "text", "clean_text"), "raw text")
            if use_raw_text
            else detect_column(cols, ("clean_text", "text", "comment_text", "raw_text"), "text")
        )
        lang_col = "language" if "language" in cols else None
        conf_col = (
            "mapping_confidence"
            if "mapping_confidence" in cols
            else ("review_status" if "review_status" in cols else None)
        )

        rows: List[dict] = []
        raw_total = 0
        dropped_blank = 0
        dropped_label = 0
        skipped_lang = 0
        valid_labels = set(LABEL_NAMES)

        for r in reader:
            raw_total += 1
            lang = r.get(lang_col, "Unknown").strip() if lang_col else "Unknown"
            if languages_filter and lang not in languages_filter:
                skipped_lang += 1
                continue
            text = str(r.get(text_col, "")).strip()
            label = str(r.get(label_col, "")).strip()
            if not text:
                dropped_blank += 1
                continue
            if label not in valid_labels:
                dropped_label += 1
                continue
            rows.append(
                {
                    "text": text,
                    "raw_text": str(r.get("raw_text", text)),
                    "label": label,
                    "label_id": LABEL_TO_ID[label],
                    "language": lang,
                    "script_slice": classify_malayalam_script(text) if lang == "Malayalam" else "non_malayalam",
                    "source_dataset": r.get("source_dataset", ""),
                    "source_row_id": r.get("source_row_id", ""),
                    "original_label": r.get("original_label", ""),
                    "mapping_confidence": r.get(conf_col, "") if conf_col else "",
                    "split": r.get("split", ""),
                }
            )

    meta = {
        "csv_path": str(csv_path),
        "text_col": text_col,
        "label_col": label_col,
        "conf_col": conf_col,
        "raw_total_rows": raw_total,
        "skipped_by_language_filter": skipped_lang,
        "dropped_blank_text": dropped_blank,
        "dropped_invalid_label": dropped_label,
        "loaded_rows": len(rows),
    }
    return rows, meta


def stratified_subsample(
    rows: List[dict],
    max_samples: int,
    always_include_languages: Sequence[str],
    seed: int,
) -> Tuple[List[dict], bool]:
    """Keep full slices for priority languages; stratified-sample the remainder."""
    if max_samples <= 0 or len(rows) <= max_samples:
        return rows, False

    rng = random.Random(seed)
    priority_set = set(always_include_languages)
    kept = [r for r in rows if r["language"] in priority_set]
    pool = [r for r in rows if r["language"] not in priority_set]

    budget = max(0, max_samples - len(kept))
    if budget == 0 or not pool:
        return kept, True

    strata: Dict[Tuple[str, str], List[dict]] = defaultdict(list)
    for r in pool:
        strata[(r["language"], r["label"])].append(r)

    sampled: List[dict] = []
    remainders: List[Tuple[float, Tuple[str, str]]] = []
    pool_size = len(pool)
    for key, items in strata.items():
        rng.shuffle(items)
        exact = budget * len(items) / pool_size
        take = min(len(items), max(1, int(exact))) if budget >= len(strata) else int(exact)
        sampled.extend(items[:take])
        remainders.append((exact - int(exact), key))

    # Trim or fill to match budget closely while preserving determinism
    rng.shuffle(sampled)
    if len(sampled) > budget:
        sampled = sampled[:budget]
    elif len(sampled) < budget:
        used_ids = {id(x) for x in sampled}
        leftover = [r for r in pool if id(r) not in used_ids]
        rng.shuffle(leftover)
        sampled.extend(leftover[: budget - len(sampled)])

    combined = kept + sampled
    return combined, True


def compute_confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray) -> np.ndarray:
    cm = np.zeros((NUM_LABELS, NUM_LABELS), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        cm[int(t), int(p)] += 1
    return cm


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Compute Accuracy, Macro/Weighted P/R/F1, per-class metrics, and binary harmful metrics."""
    n = int(len(y_true))
    cm = compute_confusion_matrix(y_true, y_pred)
    accuracy = float(np.trace(cm) / n) if n > 0 else 0.0

    per_class: Dict[str, dict] = {}
    precisions: List[float] = []
    recalls: List[float] = []
    f1s: List[float] = []
    supports: List[int] = []

    present_mask = []
    for i, label in enumerate(LABEL_NAMES):
        tp = int(cm[i, i])
        fp = int(cm[:, i].sum() - tp)
        fn = int(cm[i, :].sum() - tp)
        support = int(cm[i, :].sum())
        pred_count = int(cm[:, i].sum())

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

        per_class[label] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": support,
            "predicted": pred_count,
            "tp": tp,
            "fp": fp,
            "fn": fn,
        }
        precisions.append(prec)
        recalls.append(rec)
        f1s.append(f1)
        supports.append(support)
        present_mask.append((support + pred_count) > 0)

    # Match sklearn average="macro" over classes present in y_true or y_pred
    idx_present = [i for i, flag in enumerate(present_mask) if flag]
    macro_p = float(np.mean([precisions[i] for i in idx_present])) if idx_present else 0.0
    macro_r = float(np.mean([recalls[i] for i in idx_present])) if idx_present else 0.0
    macro_f1 = float(np.mean([f1s[i] for i in idx_present])) if idx_present else 0.0

    total_sup = sum(supports)
    if total_sup > 0:
        weighted_p = float(sum(p * s for p, s in zip(precisions, supports)) / total_sup)
        weighted_r = float(sum(r * s for r, s in zip(recalls, supports)) / total_sup)
        weighted_f1 = float(sum(f * s for f, s in zip(f1s, supports)) / total_sup)
    else:
        weighted_p = weighted_r = weighted_f1 = 0.0

    # Binary harmful (Low/Moderate/Severe) vs Neither
    t_harm = y_true != 0
    p_harm = y_pred != 0
    b_tp = int(np.sum(t_harm & p_harm))
    b_fp = int(np.sum(~t_harm & p_harm))
    b_fn = int(np.sum(t_harm & ~p_harm))
    b_tn = int(np.sum(~t_harm & ~p_harm))
    b_prec = b_tp / (b_tp + b_fp) if (b_tp + b_fp) > 0 else 0.0
    b_rec = b_tp / (b_tp + b_fn) if (b_tp + b_fn) > 0 else 0.0
    b_f1 = (2 * b_prec * b_rec / (b_prec + b_rec)) if (b_prec + b_rec) > 0 else 0.0
    b_fnr = b_fn / (b_tp + b_fn) if (b_tp + b_fn) > 0 else 0.0

    return {
        "n_samples": n,
        "accuracy": round(accuracy, 4),
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_precision": round(weighted_p, 4),
        "weighted_recall": round(weighted_r, 4),
        "weighted_f1": round(weighted_f1, 4),
        "per_class": per_class,
        "confusion_matrix_counts": cm.tolist(),
        "binary_harmful_vs_neither": {
            "tp": b_tp,
            "fp": b_fp,
            "fn": b_fn,
            "tn": b_tn,
            "precision": round(b_prec, 4),
            "recall": round(b_rec, 4),
            "f1": round(b_f1, 4),
            "false_negative_rate": round(b_fnr, 4),
        },
    }


def run_batched_inference(
    model,
    tokenizer,
    texts: List[str],
    device: str,
    max_length: int,
    batch_size: int,
) -> Tuple[np.ndarray, np.ndarray]:
    """Tokenize, length-sort for efficient CPU/GPU batching, and restore original order."""
    n = len(texts)
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else 0

    t_tok = time.perf_counter()
    encoded_list = []
    for i in range(0, n, 2000):
        chunk = texts[i : i + 2000]
        enc = tokenizer(
            chunk,
            truncation=True,
            max_length=max_length,
            padding=False,
        )
        for ids, mask in zip(enc["input_ids"], enc["attention_mask"]):
            encoded_list.append((ids, mask))
    tok_secs = time.perf_counter() - t_tok
    print(f"[Tokenize] {n:,} rows in {tok_secs:.2f}s", flush=True)

    order = sorted(range(n), key=lambda idx: len(encoded_list[idx][0]))
    probs_out = np.zeros((n, NUM_LABELS), dtype=np.float32)

    t_inf = time.perf_counter()
    total_batches = (n + batch_size - 1) // batch_size
    with torch.inference_mode():
        for b_idx in range(total_batches):
            start = b_idx * batch_size
            end = min(n, start + batch_size)
            batch_indices = order[start:end]
            max_len = max(len(encoded_list[idx][0]) for idx in batch_indices)

            input_ids = []
            attention_mask = []
            for idx in batch_indices:
                ids, mask = encoded_list[idx]
                pad_len = max_len - len(ids)
                input_ids.append(ids + [pad_id] * pad_len)
                attention_mask.append(mask + [0] * pad_len)

            ids_t = torch.tensor(input_ids, dtype=torch.long, device=device)
            mask_t = torch.tensor(attention_mask, dtype=torch.long, device=device)
            logits, _ = model(input_ids=ids_t, attention_mask=mask_t)
            probs = torch.softmax(logits.float(), dim=-1).cpu().numpy()

            for row_i, orig_idx in enumerate(batch_indices):
                probs_out[orig_idx] = probs[row_i]

            if (b_idx + 1) % 10 == 0 or (b_idx + 1) == total_batches:
                elapsed = time.perf_counter() - t_inf
                rate = end / max(elapsed, 1e-6)
                eta = (n - end) / max(rate, 1e-6)
                print(
                    f"[Inference] batch {b_idx + 1}/{total_batches} ({end:,}/{n:,}) "
                    f"| {rate:.1f} rows/s | elapsed {elapsed:.1f}s | ETA {eta:.1f}s",
                    flush=True,
                )

    preds_out = probs_out.argmax(axis=-1)
    return preds_out, probs_out


def write_csv(path: Path, fieldnames: Sequence[str], rows: Sequence[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def format_cm_table(cm_counts: List[List[int]]) -> str:
    header = "| True \\ Pred | " + " | ".join(LABEL_NAMES) + " | Total |"
    sep = "| :--- | " + " | ".join("---:" for _ in LABEL_NAMES) + " | ---: |"
    lines = [header, sep]
    for i, label in enumerate(LABEL_NAMES):
        row = cm_counts[i]
        tot = sum(row)
        cells = [
            f"{val:,} ({(100.0 * val / tot):.1f}%)" if tot > 0 else "0 (0.0%)"
            for val in row
        ]
        lines.append(f"| **{label}** | " + " | ".join(cells) + f" | {tot:,} |")
    return "\n".join(lines)


def write_markdown_report(
    out_path: Path,
    summary: dict,
    lang_rows: List[dict],
    ml_script_rows: List[dict],
    fn_ml_sample: List[dict],
) -> None:
    ov = summary["overall_metrics"]
    bh = ov["binary_harmful_vs_neither"]
    lines = [
        "# HarmLock Model Evaluation Report (PROVISIONAL)",
        "",
        "> **Status:** `PROVISIONAL_MANUAL_ANNOTATION_PENDING` — labels in `test.csv` are",
        "> provisional `proposed_severity` mappings. Do **not** treat this model as production-ready.",
        "",
        "## 1. Evaluation Setup",
        f"- **Checkpoint:** `{summary['model_path']}` (read-only, untouched)",
        f"- **Architecture:** `{summary['model_config'].get('backbone_name')}` + `{summary['model_config'].get('head_type')}` (hidden={summary['model_config'].get('rnn_hidden_size')})",
        f"- **Dataset:** `{summary['dataset_meta']['csv_path']}`",
        f"- **Evaluated Rows:** `{ov['n_samples']:,}` (subsampled: `{summary['subsampled']}`)",
        f"- **Max Length:** `{summary['max_length']}` | **Batch Size:** `{summary['batch_size']}` | **Device:** `{summary['device']}`",
        f"- **Inference Time:** `{summary['inference_seconds']:.1f}s`",
        "",
        "## 2. Overall 4-Class Metrics",
        "",
        "| Metric | Score |",
        "| :--- | ---: |",
        f"| Accuracy | {ov['accuracy']:.4f} |",
        f"| Macro Precision | {ov['macro_precision']:.4f} |",
        f"| Macro Recall | {ov['macro_recall']:.4f} |",
        f"| **Macro F1** | **{ov['macro_f1']:.4f}** |",
        f"| Weighted Precision | {ov['weighted_precision']:.4f} |",
        f"| Weighted Recall | {ov['weighted_recall']:.4f} |",
        f"| Weighted F1 | {ov['weighted_f1']:.4f} |",
        "",
        "## 3. Binary Harmful (`Low`/`Moderate`/`Severe`) vs `Neither`",
        "",
        f"- Precision: **{bh['precision']:.4f}** | Recall: **{bh['recall']:.4f}** | F1: **{bh['f1']:.4f}**",
        f"- False Negative Rate (harmful missed as `Neither`): **{bh['false_negative_rate']:.4f}** ({bh['fn']:,} / {bh['tp'] + bh['fn']:,})",
        f"- Confusion counts: TP={bh['tp']:,}, FP={bh['fp']:,}, FN={bh['fn']:,}, TN={bh['tn']:,}",
        "",
        "## 4. Per-Class Performance",
        "",
        "| Class | Precision | Recall | F1 | Support | Predicted |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label in LABEL_NAMES:
        c = ov["per_class"][label]
        lines.append(
            f"| {label} | {c['precision']:.4f} | {c['recall']:.4f} | {c['f1']:.4f} | {c['support']:,} | {c['predicted']:,} |"
        )

    lines += [
        "",
        "## 5. Confusion Matrix (Counts & Row %)",
        "",
        format_cm_table(ov["confusion_matrix_counts"]),
        "",
        "## 6. Per-Language Performance",
        "",
        "| Language | N | Harmful N | Accuracy | Macro P | Macro R | Macro F1 | Weighted F1 | Binary Harmful Recall | Binary FNR |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in lang_rows:
        lines.append(
            f"| {r['language']} | {r['n_samples']:,} | {r['harmful_support']:,} | "
            f"{r['accuracy']:.4f} | {r['macro_precision']:.4f} | {r['macro_recall']:.4f} | "
            f"{r['macro_f1']:.4f} | {r['weighted_f1']:.4f} | {r['binary_harmful_recall']:.4f} | {r['binary_fnr']:.4f} |"
        )

    if ml_script_rows:
        lines += [
            "",
            "## 7. Malayalam Subset Script Breakdown (Malayalam vs Manglish vs Code-Mixed)",
            "",
            "| Script Slice | N | Harmful N | Accuracy | Macro F1 | Binary Harmful Recall | Binary FNR | Severe Recall |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for r in ml_script_rows:
            lines.append(
                f"| {r['script_slice']} | {r['n_samples']:,} | {r['harmful_support']:,} | "
                f"{r['accuracy']:.4f} | {r['macro_f1']:.4f} | {r['binary_harmful_recall']:.4f} | "
                f"{r['binary_fnr']:.4f} | {r['severe_recall']:.4f} |"
            )

    if fn_ml_sample:
        lines += [
            "",
            "## 8. Sample Abusive Malayalam / Manglish False Negatives (Predicted as `Neither`)",
            "",
            "| Script | True | Pred | Conf | P(Low) | P(Mod) | P(Sev) | Text |",
            "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
        ]
        for r in fn_ml_sample[:25]:
            safe_txt = r["text"].replace("|", "\\|").replace("\n", " ")[:120]
            lines.append(
                f"| {r['script_slice']} | {r['true_label']} | {r['predicted_label']} | "
                f"{r['confidence']:.4f} | {r['p_low']:.3f} | {r['p_moderate']:.3f} | {r['p_severe']:.3f} | {safe_txt} |"
            )

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    env_defaults = load_dotenv_defaults(BACKEND_DIR / ".env")
    parser = argparse.ArgumentParser(description="HarmLock read-only model evaluation script")
    parser.add_argument("--model-path", default=env_defaults.get("HARMLOCK_MODEL_PATH", ""))
    parser.add_argument("--tokenizer-path", default=env_defaults.get("HARMLOCK_TOKENIZER_PATH", ""))
    parser.add_argument("--backbone-name", default=env_defaults.get("HARMLOCK_BACKBONE_NAME", ""))
    parser.add_argument("--cache-dir", default=env_defaults.get("HARMLOCK_HF_CACHE_DIR", ""))
    parser.add_argument(
        "--local-files-only",
        action="store_true",
        default=env_defaults.get("HARMLOCK_HF_LOCAL_FILES_ONLY", "false").lower() in {"1", "true", "yes"},
    )
    parser.add_argument("--test-csv", required=True, help="Path to untouched labeled evaluation CSV")
    parser.add_argument("--out-dir", required=True, help="Directory to write evaluation outputs")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-length", type=int, default=int(env_defaults.get("HARMLOCK_MAX_LENGTH", "128")))
    parser.add_argument("--device", default=env_defaults.get("HARMLOCK_DEVICE", "cpu"))
    parser.add_argument("--threads", type=int, default=0, help="Optional torch.set_num_threads override")
    parser.add_argument("--languages", nargs="*", default=None, help="Optional subset of languages")
    parser.add_argument("--max-samples", type=int, default=0, help="Optional stratified cap (0 = all rows)")
    parser.add_argument(
        "--always-include-languages",
        nargs="*",
        default=["Malayalam"],
        help="Languages kept in full when --max-samples is used",
    )
    parser.add_argument("--use-raw-text", action="store_true", help="Normalize raw_text via text_normalizer")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.model_path or not Path(args.model_path).is_file():
        raise FileNotFoundError(f"Checkpoint not found: {args.model_path}")
    test_csv = Path(args.test_csv)
    if not test_csv.is_file():
        raise FileNotFoundError(f"Test CSV not found: {test_csv}")

    if args.threads > 0:
        torch.set_num_threads(args.threads)

    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    lang_filter = set(args.languages) if args.languages else None
    rows, dataset_meta = load_eval_rows(test_csv, languages_filter=lang_filter, use_raw_text=args.use_raw_text)
    if not rows:
        raise RuntimeError("No valid evaluation rows loaded.")

    rows, subsampled = stratified_subsample(
        rows,
        max_samples=args.max_samples,
        always_include_languages=args.always_include_languages,
        seed=args.seed,
    )
    print(
        f"[Data] Loaded {dataset_meta['loaded_rows']:,} valid rows; evaluating {len(rows):,} "
        f"(subsampled={subsampled})",
        flush=True,
    )

    texts = [clean_text_detailed(r["text"]).clean_text.strip() or r["text"] for r in rows] if args.use_raw_text else [r["text"] for r in rows]
    y_true = np.array([r["label_id"] for r in rows], dtype=np.int64)

    t_load = time.perf_counter()
    backbone_override = args.backbone_name or None
    if backbone_override == "xlm-roberta-base":
        backbone_override = None
    model, payload = load_checkpoint(
        args.model_path,
        device=device,
        local_files_only=args.local_files_only,
        cache_dir=args.cache_dir or None,
        backbone_name_override=backbone_override,
    )
    tok_src = args.tokenizer_path or str(Path(args.model_path).parent / "tokenizer")
    tok_kwargs: Dict[str, object] = {"local_files_only": args.local_files_only}
    if args.cache_dir:
        tok_kwargs["cache_dir"] = args.cache_dir
    tokenizer = AutoTokenizer.from_pretrained(tok_src, **tok_kwargs)
    load_secs = time.perf_counter() - t_load
    print(f"[Model] Loaded checkpoint + tokenizer in {load_secs:.2f}s on {device}", flush=True)

    t_inf = time.perf_counter()
    y_pred, probs = run_batched_inference(
        model=model,
        tokenizer=tokenizer,
        texts=texts,
        device=device,
        max_length=args.max_length,
        batch_size=args.batch_size,
    )
    inf_secs = time.perf_counter() - t_inf

    overall = compute_metrics(y_true, y_pred)

    # Per-language breakdown
    lang_rows: List[dict] = []
    lang_details: Dict[str, dict] = {}
    langs = sorted({r["language"] for r in rows})
    for lang in langs:
        idx = np.array([i for i, r in enumerate(rows) if r["language"] == lang], dtype=np.int64)
        m = compute_metrics(y_true[idx], y_pred[idx])
        lang_details[lang] = m
        bh = m["binary_harmful_vs_neither"]
        lang_rows.append(
            {
                "language": lang,
                "n_samples": m["n_samples"],
                "harmful_support": bh["tp"] + bh["fn"],
                "accuracy": m["accuracy"],
                "macro_precision": m["macro_precision"],
                "macro_recall": m["macro_recall"],
                "macro_f1": m["macro_f1"],
                "weighted_precision": m["weighted_precision"],
                "weighted_recall": m["weighted_recall"],
                "weighted_f1": m["weighted_f1"],
                "binary_harmful_precision": bh["precision"],
                "binary_harmful_recall": bh["recall"],
                "binary_harmful_f1": bh["f1"],
                "binary_fnr": bh["false_negative_rate"],
            }
        )

    # Malayalam script breakdown (Malayalam script vs Manglish vs code-mixed)
    ml_script_rows: List[dict] = []
    ml_slices = sorted({r["script_slice"] for r in rows if r["language"] == "Malayalam"})
    for sl in ml_slices:
        idx = np.array(
            [i for i, r in enumerate(rows) if r["language"] == "Malayalam" and r["script_slice"] == sl],
            dtype=np.int64,
        )
        m = compute_metrics(y_true[idx], y_pred[idx])
        bh = m["binary_harmful_vs_neither"]
        ml_script_rows.append(
            {
                "script_slice": sl,
                "n_samples": m["n_samples"],
                "harmful_support": bh["tp"] + bh["fn"],
                "neither_support": m["per_class"]["Neither"]["support"],
                "low_support": m["per_class"]["Low"]["support"],
                "moderate_support": m["per_class"]["Moderate"]["support"],
                "severe_support": m["per_class"]["Severe"]["support"],
                "accuracy": m["accuracy"],
                "macro_f1": m["macro_f1"],
                "weighted_f1": m["weighted_f1"],
                "binary_harmful_precision": bh["precision"],
                "binary_harmful_recall": bh["recall"],
                "binary_fnr": bh["false_negative_rate"],
                "low_recall": m["per_class"]["Low"]["recall"],
                "moderate_recall": m["per_class"]["Moderate"]["recall"],
                "severe_recall": m["per_class"]["Severe"]["recall"],
            }
        )

    # Confidence slices
    conf_rows: List[dict] = []
    if dataset_meta.get("conf_col"):
        for slice_name, pred_fn in [
            ("draft_confident (high/med)", lambda r: r["mapping_confidence"] != "needs_review"),
            ("needs_review (provisional)", lambda r: r["mapping_confidence"] == "needs_review"),
        ]:
            idx = np.array([i for i, r in enumerate(rows) if pred_fn(r)], dtype=np.int64)
            if len(idx) > 0:
                m = compute_metrics(y_true[idx], y_pred[idx])
                conf_rows.append(
                    {
                        "slice": slice_name,
                        "n_samples": m["n_samples"],
                        "accuracy": m["accuracy"],
                        "macro_precision": m["macro_precision"],
                        "macro_recall": m["macro_recall"],
                        "macro_f1": m["macro_f1"],
                        "weighted_f1": m["weighted_f1"],
                        "binary_fnr": m["binary_harmful_vs_neither"]["false_negative_rate"],
                    }
                )

    # Collect false negatives (true harmful -> predicted Neither) & severity under-predictions
    fn_all: List[dict] = []
    fn_ml: List[dict] = []
    for i, r in enumerate(rows):
        t = int(y_true[i])
        p = int(y_pred[i])
        if t > 0 and p == 0:
            rec = {
                "language": r["language"],
                "script_slice": r["script_slice"],
                "source_dataset": r["source_dataset"],
                "original_label": r["original_label"],
                "true_label": LABEL_NAMES[t],
                "predicted_label": LABEL_NAMES[p],
                "confidence": round(float(probs[i, p]), 4),
                "p_neither": round(float(probs[i, 0]), 4),
                "p_low": round(float(probs[i, 1]), 4),
                "p_moderate": round(float(probs[i, 2]), 4),
                "p_severe": round(float(probs[i, 3]), 4),
                "mapping_confidence": r["mapping_confidence"],
                "text": r["text"][:400],
            }
            fn_all.append(rec)
            if r["language"] == "Malayalam":
                fn_ml.append(rec)

    # Sort FNs by severity descending, then model confidence descending (most severe misses first)
    sev_rank = {"Severe": 3, "Moderate": 2, "Low": 1}
    fn_ml.sort(key=lambda x: (-sev_rank.get(x["true_label"], 0), -x["confidence"]))
    fn_all.sort(key=lambda x: (-sev_rank.get(x["true_label"], 0), -x["confidence"]))

    # Save CSV artifacts
    cm_csv_rows = []
    for i, label in enumerate(LABEL_NAMES):
        row_counts = overall["confusion_matrix_counts"][i]
        row_dict = {"true_label": label}
        for j, plabel in enumerate(LABEL_NAMES):
            row_dict[f"pred_{plabel}"] = row_counts[j]
        row_dict["row_total"] = sum(row_counts)
        cm_csv_rows.append(row_dict)
    write_csv(
        out_dir / "confusion_matrix.csv",
        ["true_label"] + [f"pred_{l}" for l in LABEL_NAMES] + ["row_total"],
        cm_csv_rows,
    )
    write_csv(out_dir / "per_language_metrics.csv", list(lang_rows[0].keys()), lang_rows)
    if ml_script_rows:
        write_csv(out_dir / "malayalam_script_metrics.csv", list(ml_script_rows[0].keys()), ml_script_rows)
    if conf_rows:
        write_csv(out_dir / "confidence_slice_metrics.csv", list(conf_rows[0].keys()), conf_rows)

    fn_fields = [
        "language", "script_slice", "source_dataset", "original_label",
        "true_label", "predicted_label", "confidence",
        "p_neither", "p_low", "p_moderate", "p_severe",
        "mapping_confidence", "text",
    ]
    write_csv(out_dir / "false_negatives_malayalam_manglish.csv", fn_fields, fn_ml)
    write_csv(out_dir / "false_negatives_all.csv", fn_fields, fn_all)

    summary = {
        "status": payload.get("model_config", {}).get("status", "UNKNOWN"),
        "model_path": str(args.model_path),
        "model_config": payload.get("model_config", {}),
        "checkpoint_extra": payload.get("extra", {}),
        "dataset_meta": dataset_meta,
        "subsampled": subsampled,
        "seed": args.seed,
        "max_length": args.max_length,
        "batch_size": args.batch_size,
        "device": device,
        "load_seconds": round(load_secs, 2),
        "inference_seconds": round(inf_secs, 2),
        "class_distribution": dict(Counter(r["label"] for r in rows)),
        "language_distribution": dict(Counter(r["language"] for r in rows)),
        "overall_metrics": overall,
        "per_language_metrics": lang_details,
        "malayalam_script_metrics": ml_script_rows,
        "confidence_slice_metrics": conf_rows,
        "false_negative_counts": {
            "all_harmful_predicted_neither": len(fn_all),
            "malayalam_manglish_harmful_predicted_neither": len(fn_ml),
        },
    }
    (out_dir / "evaluation_metrics.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_markdown_report(out_dir / "evaluation_report.md", summary, lang_rows, ml_script_rows, fn_ml)

    print(f"\n[Done] Evaluation saved to {out_dir}")
    print(json.dumps(
        {
            "n_samples": overall["n_samples"],
            "accuracy": overall["accuracy"],
            "macro_precision": overall["macro_precision"],
            "macro_recall": overall["macro_recall"],
            "macro_f1": overall["macro_f1"],
            "weighted_f1": overall["weighted_f1"],
            "binary_harmful_recall": overall["binary_harmful_vs_neither"]["recall"],
            "binary_fnr": overall["binary_harmful_vs_neither"]["false_negative_rate"],
            "malayalam_manglish_fn_count": len(fn_ml),
        },
        indent=2,
    ))


if __name__ == "__main__":
    main()
