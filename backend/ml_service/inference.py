#!/usr/bin/env python3
"""Lazy, thread-safe inference wrapper for the HarmLock severity classifier.

Configuration via environment variables (typically stored in ``backend/.env``):
  - ``HARMLOCK_MODEL_PATH``        : Local path to the trained checkpoint (e.g. ``best_model.pt``).
                                     Required for live inference. Never commit weights to Git.
  - ``HARMLOCK_TOKENIZER_PATH``    : Optional local path to saved tokenizer directory.
                                     Defaults to ``<checkpoint_dir>/tokenizer`` if present,
                                     otherwise falls back to the backbone name stored in the
                                     checkpoint config (``xlm-roberta-base``).
  - ``HARMLOCK_BACKBONE_NAME``     : Fallback backbone name or local HF model directory
                                     (default: ``xlm-roberta-base``).
  - ``HARMLOCK_HF_LOCAL_FILES_ONLY``: Set to ``true`` to disable Hugging Face network calls
                                     and require locally cached/mounted model & tokenizer files
                                     (default: ``false``).
  - ``HARMLOCK_HF_CACHE_DIR``      : Optional local Hugging Face cache directory.
  - ``HARMLOCK_MAX_LENGTH``        : Max token sequence length (default: ``128``).
  - ``HARMLOCK_DEVICE``            : Inference device (``cpu``, ``cuda``, or ``auto``;
                                     default: ``cpu``).

PyTorch and Transformers are imported lazily inside ``_load()`` so FastAPI startup
and non-ML endpoints continue working cleanly even when model weights are absent or
Windows Application Control blocks PyTorch DLL loading.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .text_normalizer import clean_text_detailed

logger = logging.getLogger(__name__)

DEFAULT_BACKBONE_NAME = "xlm-roberta-base"
DEFAULT_HEAD_TYPE = "bilstm"
DEFAULT_RNN_HIDDEN_SIZE = 256
DEFAULT_DROPOUT = 0.3
DEFAULT_MAX_LENGTH = 128
LABEL_NAMES: List[str] = ["Neither", "Low", "Moderate", "Severe"]


def _parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


class ModelLoadError(RuntimeError):
    """Base error raised when the HarmLock ML model cannot be loaded."""


class ModelNotConfiguredError(ModelLoadError):
    """Raised when HARMLOCK_MODEL_PATH is not configured."""


class ModelCheckpointNotFoundError(ModelLoadError):
    """Raised when the configured checkpoint file does not exist locally."""


class ModelUnavailableError(ModelLoadError):
    """Raised when ML runtime dependencies or checkpoint loading fail."""


class HarmLockPredictor:
    """Thread-safe lazy singleton for XLM-RoBERTa + BiLSTM severity inference."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._tokenizer = None
        self._device: Optional[str] = None
        self._model_config: Dict[str, object] = {}
        self._tokenizer_source_type: str = "missing"
        self._load_count: int = 0
        self._runtime_error: Optional[str] = None

    @staticmethod
    def _get_model_path() -> str:
        return os.getenv("HARMLOCK_MODEL_PATH", "").strip()

    @staticmethod
    def _get_tokenizer_path() -> str:
        return os.getenv("HARMLOCK_TOKENIZER_PATH", "").strip()

    @staticmethod
    def _get_backbone_override() -> Optional[str]:
        raw = os.getenv("HARMLOCK_BACKBONE_NAME", "").strip()
        if not raw or raw == DEFAULT_BACKBONE_NAME:
            return None
        return raw

    @staticmethod
    def _get_hf_local_files_only() -> bool:
        return _parse_bool_env("HARMLOCK_HF_LOCAL_FILES_ONLY", default=False)

    @staticmethod
    def _get_hf_cache_dir() -> Optional[str]:
        raw = os.getenv("HARMLOCK_HF_CACHE_DIR", "").strip()
        return raw or None

    @staticmethod
    def _get_max_length() -> int:
        raw = os.getenv("HARMLOCK_MAX_LENGTH", str(DEFAULT_MAX_LENGTH)).strip()
        try:
            value = int(raw)
            if value <= 0 or value > 512:
                raise ValueError("must be between 1 and 512")
            return value
        except ValueError:
            logger.warning(
                "Invalid HARMLOCK_MAX_LENGTH=%r; falling back to %d.",
                raw,
                DEFAULT_MAX_LENGTH,
            )
            return DEFAULT_MAX_LENGTH

    @staticmethod
    def _resolve_device(torch_module) -> str:
        requested = os.getenv("HARMLOCK_DEVICE", "cpu").strip().lower() or "cpu"
        if requested == "auto":
            return "cuda" if torch_module.cuda.is_available() else "cpu"
        if requested.startswith("cuda") and not torch_module.cuda.is_available():
            logger.warning("HARMLOCK_DEVICE=%r requested but CUDA is unavailable; using cpu.", requested)
            return "cpu"
        return requested

    @classmethod
    def _resolve_tokenizer_info(
        cls,
        checkpoint_path: Optional[Path],
        backbone_name: str,
    ) -> Tuple[Optional[str], str, bool]:
        """Resolve tokenizer source without leaking raw local filesystem paths."""
        custom_tok = cls._get_tokenizer_path()
        if custom_tok:
            tok_path = Path(custom_tok).expanduser()
            if tok_path.is_dir():
                return str(tok_path), "custom_path", True
            return None, "missing", False

        if checkpoint_path is not None and checkpoint_path.is_file():
            sibling_tok = checkpoint_path.parent / "tokenizer"
            if sibling_tok.is_dir():
                return str(sibling_tok), "checkpoint_sibling", True

        # Fall back to Hugging Face backbone name or local backbone directory.
        backbone_path = Path(backbone_name).expanduser()
        if backbone_path.is_dir():
            return str(backbone_path), "backbone_local_dir", True

        return backbone_name, "backbone_fallback", not cls._get_hf_local_files_only()

    def _load(self) -> None:
        if self._model is not None and self._tokenizer is not None:
            return

        with self._lock:
            if self._model is not None and self._tokenizer is not None:
                return

            if self._runtime_error is not None:
                raise ModelUnavailableError(self._runtime_error)

            raw_model_path = self._get_model_path()
            if not raw_model_path:
                raise ModelNotConfiguredError(
                    "ML model checkpoint is not configured. "
                    "Set HARMLOCK_MODEL_PATH in backend/.env to your local checkpoint file."
                )

            checkpoint_path = Path(raw_model_path).expanduser()
            if not checkpoint_path.is_file():
                raise ModelCheckpointNotFoundError(
                    "Configured ML model checkpoint file was not found on this server."
                )

            cache_dir = self._get_hf_cache_dir()
            if cache_dir:
                cache_path = Path(cache_dir).expanduser()
                if not cache_path.is_dir():
                    raise ModelUnavailableError(
                        "Configured HARMLOCK_HF_CACHE_DIR directory was not found on this server."
                    )
                cache_dir = str(cache_path)

            local_files_only = self._get_hf_local_files_only()

            try:
                import torch
                from transformers import AutoTokenizer
            except (ImportError, OSError) as exc:
                self._runtime_error = (
                    "ML runtime libraries (PyTorch / Transformers) could not be loaded "
                    f"in this environment: {exc.__class__.__name__}."
                )
                logger.exception("Failed to import ML runtime libraries.")
                raise ModelUnavailableError(self._runtime_error) from exc

            try:
                from .model import load_checkpoint

                backbone_override = self._get_backbone_override()
                if backbone_override:
                    override_path = Path(backbone_override).expanduser()
                    if override_path.is_dir():
                        backbone_override = str(override_path)

                device = self._resolve_device(torch)
                logger.info(
                    "Loading HarmLock checkpoint onto device=%s (local_files_only=%s)",
                    device,
                    local_files_only,
                )
                model, payload = load_checkpoint(
                    str(checkpoint_path),
                    device=device,
                    local_files_only=local_files_only,
                    cache_dir=cache_dir,
                    backbone_name_override=backbone_override,
                )

                model_cfg = dict(payload.get("model_config") or {})
                backbone_name = str(
                    backbone_override
                    or model_cfg.get("backbone_name")
                    or DEFAULT_BACKBONE_NAME
                )
                tokenizer_source, tokenizer_source_type, _ = self._resolve_tokenizer_info(
                    checkpoint_path,
                    backbone_name,
                )
                if not tokenizer_source:
                    raise ModelUnavailableError(
                        "Configured HARMLOCK_TOKENIZER_PATH directory does not exist."
                    )

                hf_tok_kwargs: Dict[str, object] = {"local_files_only": local_files_only}
                if cache_dir:
                    hf_tok_kwargs["cache_dir"] = cache_dir
                tokenizer = AutoTokenizer.from_pretrained(tokenizer_source, **hf_tok_kwargs)

                self._model = model
                self._tokenizer = tokenizer
                self._device = device
                self._model_config = model_cfg
                self._tokenizer_source_type = tokenizer_source_type
                self._load_count += 1
                self._runtime_error = None
                logger.info(
                    "HarmLock ML model loaded successfully (backbone=%s, head=%s, device=%s, tokenizer=%s, load_count=%d).",
                    backbone_name,
                    model_cfg.get("head_type", DEFAULT_HEAD_TYPE),
                    device,
                    tokenizer_source_type,
                    self._load_count,
                )
            except ModelLoadError:
                raise
            except Exception as exc:
                hint = (
                    " Ensure Hugging Face backbone/tokenizer files are cached locally or disable HARMLOCK_HF_LOCAL_FILES_ONLY."
                    if local_files_only
                    else ""
                )
                self._runtime_error = (
                    f"Failed to load HarmLock ML checkpoint: {exc.__class__.__name__}.{hint}"
                )
                logger.exception("Failed to initialize HarmLock ML model.")
                raise ModelUnavailableError(self._runtime_error) from exc

    def predict(self, text: str) -> Dict[str, object]:
        """Normalize text, run model inference, and return 4-class probabilities."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Comment text must be a non-empty string.")

        norm = clean_text_detailed(text)
        clean_text = norm.clean_text.strip()
        if not clean_text:
            raise ValueError("Comment text is empty after preprocessing.")

        self._load()

        import torch

        max_length = self._get_max_length()
        encoded = self._tokenizer(
            clean_text,
            truncation=True,
            max_length=max_length,
            padding=True,
            return_tensors="pt",
        )
        input_ids = encoded["input_ids"].to(self._device)
        attention_mask = encoded["attention_mask"].to(self._device)

        with torch.inference_mode():
            logits, _ = self._model(input_ids=input_ids, attention_mask=attention_mask)
            probs_tensor = torch.softmax(logits, dim=-1).squeeze(0).detach().cpu()

        label_names = list(self._model_config.get("label_names") or LABEL_NAMES)
        probs_list = probs_tensor.tolist()
        if len(probs_list) != len(label_names):
            raise ModelUnavailableError(
                "Loaded model output dimension does not match the 4 HarmLock severity classes."
            )

        probabilities = {
            label: round(float(prob), 4)
            for label, prob in zip(label_names, probs_list)
        }
        pred_idx = int(torch.argmax(probs_tensor).item())
        severity = label_names[pred_idx]
        confidence = round(float(probs_tensor[pred_idx].item()), 4)

        return {
            "success": True,
            "severity": severity,
            "confidence": confidence,
            "probabilities": probabilities,
        }

    def get_status(self) -> Dict[str, object]:
        """Return safe, non-sensitive ML readiness metadata without loading weights."""
        raw_model_path = self._get_model_path()
        configured = bool(raw_model_path)
        checkpoint_path = Path(raw_model_path).expanduser() if configured else None
        checkpoint_exists = bool(checkpoint_path and checkpoint_path.is_file())

        model_loaded = self._model is not None
        tokenizer_loaded = self._tokenizer is not None
        backbone_name = str(
            self._model_config.get("backbone_name")
            or os.getenv("HARMLOCK_BACKBONE_NAME", DEFAULT_BACKBONE_NAME).strip()
            or DEFAULT_BACKBONE_NAME
        )

        if tokenizer_loaded:
            tokenizer_available = True
            tokenizer_source_type = self._tokenizer_source_type
        else:
            _, tokenizer_source_type, tokenizer_available = self._resolve_tokenizer_info(
                checkpoint_path if checkpoint_exists else None,
                backbone_name,
            )

        error = self._runtime_error
        ready = model_loaded and tokenizer_loaded and error is None

        if ready:
            status_detail = "Model and tokenizer loaded; ready for inference."
        elif error is not None:
            status_detail = error
        elif not configured:
            status_detail = "HARMLOCK_MODEL_PATH is not configured."
        elif not checkpoint_exists:
            status_detail = "Configured checkpoint file was not found."
        elif self._get_tokenizer_path() and tokenizer_source_type == "missing":
            status_detail = "Configured HARMLOCK_TOKENIZER_PATH directory was not found."
        else:
            status_detail = "Checkpoint found; model will load lazily on first prediction request."

        return {
            "configured": configured,
            "checkpoint_exists": checkpoint_exists,
            "loaded": ready,
            "model_loaded": model_loaded,
            "tokenizer_available": tokenizer_available,
            "tokenizer_loaded": tokenizer_loaded,
            "tokenizer_source_type": tokenizer_source_type,
            "ready": ready,
            "error": error,
            "load_count": self._load_count,
            "device": self._device or (os.getenv("HARMLOCK_DEVICE", "cpu").strip().lower() or "cpu"),
            "max_length": self._get_max_length(),
            "backbone": backbone_name,
            "head_type": str(self._model_config.get("head_type") or DEFAULT_HEAD_TYPE),
            "labels": list(self._model_config.get("label_names") or LABEL_NAMES),
            "hf_local_files_only": self._get_hf_local_files_only(),
            "hf_cache_configured": bool(self._get_hf_cache_dir()),
            "status_detail": status_detail,
        }


_predictor = HarmLockPredictor()


def get_predictor() -> HarmLockPredictor:
    """Return the process-wide HarmLockPredictor singleton."""
    return _predictor
