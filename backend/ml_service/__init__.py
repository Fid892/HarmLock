"""HarmLock ML inference package.

Modules are imported lazily so the FastAPI backend can start safely even when
optional ML runtime libraries (PyTorch / Transformers) or checkpoint weights
are unavailable in the current environment.
"""

from .text_normalizer import clean_comment_text, clean_text_detailed

LABEL_NAMES = ["Neither", "Low", "Moderate", "Severe"]

__all__ = [
    "LABEL_NAMES",
    "clean_comment_text",
    "clean_text_detailed",
]
