#!/usr/bin/env python3
"""
HarmLock Multilingual Severity Classifier (PyTorch)
---------------------------------------------------
Supports the project's SRS comparison experiments on a single clean interface:
  - Backbones : xlm-roberta-base (default, 6 languages) | bert-base-multilingual-cased (mBERT)
  - Heads     : linear (transformer-only baseline) | bilstm (primary) | bigru (ablation)
  - Output    : 4 HarmLock severity classes in fixed order:
                0: Neither | 1: Low | 2: Moderate | 3: Severe

Designed for Colab T4 GPU training and CPU inference (HF Spaces).
All preliminary outputs trained on `proposed_severity` are PROVISIONAL until
manual annotation review and final severity mapping are completed.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import torch
import torch.nn as nn
from transformers import AutoConfig, AutoModel

LABEL_NAMES: List[str] = ["Neither", "Low", "Moderate", "Severe"]
LABEL_TO_ID: Dict[str, int] = {name: idx for idx, name in enumerate(LABEL_NAMES)}
ID_TO_LABEL: Dict[int, str] = {idx: name for idx, name in enumerate(LABEL_NAMES)}


def masked_mean_max_pool(
    hidden_states: torch.Tensor,
    attention_mask: torch.Tensor,
) -> torch.Tensor:
    """
    Compute concatenated masked mean + max pooling over sequence dimension.

    Args:
        hidden_states: Tensor of shape (B, L, H)
        attention_mask: Tensor of shape (B, L) with 1 for real tokens, 0 for pad

    Returns:
        Tensor of shape (B, 2 * H)
    """
    mask_expanded = attention_mask.unsqueeze(-1).type_as(hidden_states)  # (B, L, 1)
    lengths = mask_expanded.sum(dim=1).clamp(min=1e-6)  # (B, 1)
    mean_pool = (hidden_states * mask_expanded).sum(dim=1) / lengths

    # Set pad positions to a very negative number before max pooling
    very_neg = torch.finfo(hidden_states.dtype).min / 2
    masked_for_max = hidden_states.masked_fill(mask_expanded == 0, very_neg)
    max_pool = masked_for_max.max(dim=1).values
    return torch.cat([mean_pool, max_pool], dim=-1)


class HarmLockSeverityClassifier(nn.Module):
    """
    Multilingual Transformer + optional Bi-LSTM / Bi-GRU sequence head.

    Architecture matches HarmLock SRS blueprint (Section 3.4):
      - `linear`: transformer hidden states -> masked mean+max pool -> Dropout -> Linear(4)
      - `bilstm`: transformer hidden states -> 1-layer Bi-LSTM -> masked mean+max pool -> Dropout -> Linear(4)
      - `bigru` : transformer hidden states -> 1-layer Bi-GRU  -> masked mean+max pool -> Dropout -> Linear(4)
    """

    def __init__(
        self,
        backbone_name: str = "xlm-roberta-base",
        head_type: str = "bilstm",
        num_labels: int = len(LABEL_NAMES),
        rnn_hidden_size: int = 256,
        dropout: float = 0.3,
        freeze_backbone: bool = False,
        local_files_only: bool = False,
        cache_dir: Optional[str] = None,
    ) -> None:
        super().__init__()
        head_type = head_type.lower()
        if head_type not in {"linear", "bilstm", "bigru"}:
            raise ValueError(f"Unsupported head_type={head_type!r}. Choose: linear, bilstm, bigru.")

        self.backbone_name = backbone_name
        self.head_type = head_type
        self.num_labels = num_labels
        self.rnn_hidden_size = rnn_hidden_size
        self.dropout_rate = dropout

        hf_kwargs: Dict[str, object] = {"local_files_only": local_files_only}
        if cache_dir:
            hf_kwargs["cache_dir"] = cache_dir

        self.config = AutoConfig.from_pretrained(backbone_name, **hf_kwargs)
        self.encoder = AutoModel.from_pretrained(backbone_name, config=self.config, **hf_kwargs)
        hidden_size = self.config.hidden_size

        if freeze_backbone:
            for p in self.encoder.parameters():
                p.requires_grad = False

        if head_type == "linear":
            self.rnn: Optional[nn.Module] = None
            feat_dim = hidden_size * 2
        elif head_type == "bilstm":
            self.rnn = nn.LSTM(
                input_size=hidden_size,
                hidden_size=rnn_hidden_size,
                num_layers=1,
                batch_first=True,
                bidirectional=True,
            )
            feat_dim = rnn_hidden_size * 4  # bi (2) * mean+max (2)
        else:  # bigru
            self.rnn = nn.GRU(
                input_size=hidden_size,
                hidden_size=rnn_hidden_size,
                num_layers=1,
                batch_first=True,
                bidirectional=True,
            )
            feat_dim = rnn_hidden_size * 4

        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(feat_dim, num_labels)

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        labels: Optional[torch.Tensor] = None,
        class_weights: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, Optional[torch.Tensor]]:
        outputs = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        seq_out = outputs.last_hidden_state  # (B, L, H)

        if self.rnn is not None:
            seq_out, _ = self.rnn(seq_out)  # (B, L, 2*rnn_hidden)

        pooled = masked_mean_max_pool(seq_out, attention_mask)
        logits = self.classifier(self.dropout(pooled))

        loss = None
        if labels is not None:
            loss_fn = nn.CrossEntropyLoss(weight=class_weights)
            loss = loss_fn(logits, labels)
        return logits, loss

    def get_metadata(self) -> Dict[str, object]:
        return {
            "backbone_name": self.backbone_name,
            "head_type": self.head_type,
            "num_labels": self.num_labels,
            "label_names": LABEL_NAMES,
            "rnn_hidden_size": self.rnn_hidden_size,
            "dropout": self.dropout_rate,
            "status": "PROVISIONAL_MANUAL_ANNOTATION_PENDING",
        }


def save_checkpoint(model: HarmLockSeverityClassifier, path: str, extra: Optional[dict] = None) -> None:
    payload = {
        "state_dict": model.state_dict(),
        "model_config": model.get_metadata(),
        "extra": extra or {},
    }
    torch.save(payload, path)


def load_checkpoint(
    path: str,
    device: str = "cpu",
    local_files_only: bool = False,
    cache_dir: Optional[str] = None,
    backbone_name_override: Optional[str] = None,
) -> Tuple[HarmLockSeverityClassifier, dict]:
    payload = torch.load(
        path,
        map_location="cpu",
        mmap=True,
        weights_only=True,
    )
    cfg = payload["model_config"]
    backbone_name = backbone_name_override or cfg["backbone_name"]
    model = HarmLockSeverityClassifier(
        backbone_name=backbone_name,
        head_type=cfg["head_type"],
        num_labels=cfg["num_labels"],
        rnn_hidden_size=cfg["rnn_hidden_size"],
        dropout=cfg["dropout"],
        local_files_only=local_files_only,
        cache_dir=cache_dir,
    )
    model.load_state_dict(payload["state_dict"])
    model.to(device)
    model.eval()
    return model, payload
