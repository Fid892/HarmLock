#!/usr/bin/env python3
"""
HarmLock Multilingual, Emoji-Preserving & Obfuscation-Aware Text Normalizer
---------------------------------------------------------------------------
Pure Python stdlib module shared across dataset preprocessing, optional
augmentation, unit tests, and future model inference / XAI pipelines.

Design principles:
  1. Never destroy emojis (including repeated emojis, skin tones, ZWJ combos).
  2. Never destroy Malayalam script, chillu letters, vowel signs, or ZWJ/ZWNJ.
  3. Never corrupt normal numbers, prices ($100), years (2026), or ordinary words.
  4. Never auto-classify severity based on keywords alone.
  5. Preserve context and original text separately from clean_text.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# --- Core regexes ---
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
MENTION_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_]+")
WS_RE = re.compile(r"[ \t\r\n\f\v]+")

# Placeholder tokens inserted during cleaning (protected from obfuscation transforms)
PROTECTED_TOKENS = {"[URL]", "[USER]"}

# Unicode ranges for script & emoji detection
MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]")
TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
LATIN_RE = re.compile(r"[A-Za-z]")

# Broad Unicode emoji matcher covering emoticons, pictographs, dingbats, flags,
# variation selectors, skin-tone modifiers, and ZWJ sequences.
EMOJI_ATOM_RE = re.compile(
    r"(?:"
    r"[\U0001F1E6-\U0001F1FF]{2}"  # Regional indicator flag pairs
    r"|[#*0-9]\uFE0F?\u20E3"       # Keycap sequences
    r"|(?:[\U0001F300-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\u2B50\u2B55\u203C\u2049\u2139\u2194-\u2199\u21A9-\u21AA\u3030\u303D\u3297\u3299]"
    r"[\uFE0F\U0001F3FB-\U0001F3FF]*"
    r"(?:\u200D[\U0001F300-\U0001FAFF\u2600-\u27BF\u2640\u2642\u2695\u2696\u2708\u2764][\uFE0F\U0001F3FB-\U0001F3FF]*)*)"
    r")"
)

# Spaced-out single-letter obfuscations: 4+ single ASCII letters separated by spaces
# Example: "i d i o t" -> "idiot", "f u c k" -> "fuck", "s t u p i d" -> "stupid"
# Will NOT match normal phrases like "I am a student" (only 1+2+1+word).
SPACED_LETTERS_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z](?:[ \t]+[A-Za-z]){3,})(?![A-Za-z0-9])"
)

# Repeated ASCII letters (3 or more identical consecutive characters)
REPEAT_ASCII_RE = re.compile(r"([A-Za-z])\1{2,}")

# Candidate obfuscated token: ASCII letters mixed with leetspeak/mask symbols
OBFUSCATED_TOKEN_RE = re.compile(r"^[A-Za-z@$01!3457*#_.\-']+$")
HAS_MASK_SYMBOL_RE = re.compile(r"[*#@$01!3457]")

# Leetspeak character map (applied ONLY to tokens that also contain ASCII letters)
LEET_MAP = str.maketrans({
    "@": "a",
    "$": "s",
    "0": "o",
    "1": "i",
    "!": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
})

# Transparent, configurable lexicon ONLY for resolving masked/obfuscated spelling
# forms into canonical tokens. NEVER used to classify severity on its own!
DEFAULT_CANONICAL_TERMS: Tuple[str, ...] = (
    "idiot",
    "stupid",
    "fuck",
    "fucking",
    "shit",
    "bitch",
    "bastard",
    "asshole",
    "loser",
    "moron",
    "trash",
    "hate",
    "kill",
    "abuse",
)

# Common phonetic / spelling / repeated-letter variants -> canonical form
DEFAULT_SPELLING_VARIANTS: Dict[str, str] = {
    "idiyot": "idiot",
    "idiiot": "idiot",
    "idiotz": "idiot",
    "edeot": "idiot",
    "stpid": "stupid",
    "stupd": "stupid",
    "stoopid": "stupid",
    "stooopid": "stupid",
    "stuppid": "stupid",
    "stuuupid": "stupid",
    "fck": "fuck",
    "fuk": "fuck",
    "fvck": "fuck",
    "phuck": "fuck",
    "fking": "fucking",
    "fckng": "fucking",
    "shyt": "shit",
    "shiit": "shit",
    "biatch": "bitch",
    "btch": "bitch",
    "bich": "bitch",
    "bstrd": "bastard",
    "ashole": "asshole",
    "a55hole": "asshole",
    "looser": "loser",
    "l0ser": "loser",
    "mor0n": "moron",
}

# Wildcard patterns for asterisk / hash / dot / underscore masked words.
# Matches only when token shape & anchors match cleanly so unknown masks
# like "M*********" remain untouched (never guessed/fabricated).
DEFAULT_MASK_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^f[\*#_.\-!@]+c?k$", re.IGNORECASE), "fuck"),
    (re.compile(r"^f[\*#_.\-!@]+k[i1!l\*]+ng$", re.IGNORECASE), "fucking"),
    (re.compile(r"^s[t7][\*#_.\-u]+p[i1!l\*]+d$", re.IGNORECASE), "stupid"),
    (re.compile(r"^st[\*#_.\-]+pid$", re.IGNORECASE), "stupid"),
    (re.compile(r"^[i1!l]d[\*#_.\-i1!]+ot$", re.IGNORECASE), "idiot"),
    (re.compile(r"^sh[\*#_.\-i1!]+t$", re.IGNORECASE), "shit"),
    (re.compile(r"^b[\*#_.\-i1!]+[t7]ch$", re.IGNORECASE), "bitch"),
    (re.compile(r"^b[\*#_.\-a@4]+st[\*#_.\-a@4]+rd$", re.IGNORECASE), "bastard"),
    (re.compile(r"^a[\*#_.\-s$5]{2}h[o0\*#_.\-]+l[e3\*#_.\-]$", re.IGNORECASE), "asshole"),
    (re.compile(r"^m[o0\*#_.\-]+r[o0\*#_.\-]+n$", re.IGNORECASE), "moron"),
)

# Short safe punctuation wrapper regex to preserve leading/trailing punctuation
EDGE_PUNCT_RE = re.compile(r"^([\"'([{<,.;:!?#]+)?(.*?)([\"')\]}>,.;:!?#]+)?$")


@dataclass
class NormalizationResult:
    clean_text: str
    script_profile: str
    has_emoji: bool
    emoji_count: int
    emojis: List[str] = field(default_factory=list)
    has_masked_token: bool = False
    has_spaced_word: bool = False
    has_repeated_chars: bool = False
    normalized_tokens: List[Tuple[str, str]] = field(default_factory=list)


def detect_script_profile(text: str) -> str:
    """Identify script composition without modifying text."""
    has_ml = bool(MALAYALAM_RE.search(text))
    has_ta = bool(TAMIL_RE.search(text))
    has_kn = bool(KANNADA_RE.search(text))
    has_lat = bool(LATIN_RE.search(text))

    if has_ml and has_lat:
        return "malayalam_codemixed"
    if has_ml:
        return "malayalam_script"
    if has_ta and has_lat:
        return "tamil_codemixed"
    if has_ta:
        return "tamil_script"
    if has_kn and has_lat:
        return "kannada_codemixed"
    if has_kn:
        return "kannada_script"
    if has_lat:
        return "latin_only"
    if EMOJI_ATOM_RE.search(text):
        return "emoji_or_symbol_only"
    return "other_script"


def extract_emojis(text: str) -> List[str]:
    """Return all emoji sequences (preserving order, repeats, and ZWJ combos)."""
    return EMOJI_ATOM_RE.findall(text)


def _match_case(original: str, replacement: str) -> str:
    """Preserve uppercase/titlecase cues (tone signal!) when replacing a token."""
    letters = [ch for ch in original if ch.isalpha()]
    if letters and all(ch.isupper() for ch in letters) and len(letters) > 1:
        return replacement.upper()
    if original and original[0].isupper() and not original[1:].isupper():
        return replacement.capitalize()
    return replacement


def _fold_repeats(word: str, max_repeat: int = 2) -> str:
    """Compress 3+ repeated ASCII letters down to max_repeat (default 2)."""
    return REPEAT_ASCII_RE.sub(lambda m: m.group(1) * max_repeat, word)


def _fold_all_repeats(word: str) -> str:
    """Collapse any run of identical ASCII letters to 1 char (lexicon lookup only)."""
    return re.sub(r"([A-Za-z])\1+", r"\1", word)


def _build_single_fold_map(terms: Tuple[str, ...]) -> Dict[str, str]:
    return {_fold_all_repeats(term.lower()): term for term in terms}


_SINGLE_FOLD_LEXICON = _build_single_fold_map(DEFAULT_CANONICAL_TERMS)
_DEFAULT_CANONICAL_SET = frozenset(t.lower() for t in DEFAULT_CANONICAL_TERMS)
_MASK_TRIGGER_CHARS = frozenset("*#_.-@!$013457")


def normalize_obfuscated_token(
    token: str,
    spelling_variants: Optional[Dict[str, str]] = None,
    canonical_terms: Tuple[str, ...] = DEFAULT_CANONICAL_TERMS,
) -> Tuple[str, bool, bool]:
    """
    Attempt safe, conservative de-obfuscation of a single whitespace-delimited token.

    Returns:
      (normalized_token, was_masked_or_leet, had_repeated_chars)

    Guarantees:
      - Protected tokens ([URL], [USER]) are never altered.
      - Pure numbers, prices ($100), dates (2026), and non-ASCII/Malayalam/emoji
        tokens are returned untouched.
      - Unknown asterisk masks like 'M*********' are preserved verbatim (flagged
        as masked so callers know it was obfuscated, without guessing the word).
    """
    if not token or token in PROTECTED_TOKENS:
        return token, False, False

    # Do not touch tokens containing Malayalam/Indic/emoji/non-ASCII chars
    if any(ord(ch) > 127 for ch in token):
        return token, False, False

    m = EDGE_PUNCT_RE.match(token)
    if not m:
        return token, False, False
    prefix = m.group(1) or ""
    core = m.group(2) or ""
    suffix = m.group(3) or ""

    if not core:
        return token, False, False

    # Must contain at least one ASCII letter (protects "$100", "2026", "50%", etc.)
    if not any(ch.isalpha() for ch in core):
        return token, False, False

    if not OBFUSCATED_TOKEN_RE.match(core):
        return token, False, False

    variants = spelling_variants if spelling_variants is not None else DEFAULT_SPELLING_VARIANTS
    canonical_set = (
        _DEFAULT_CANONICAL_SET if canonical_terms is DEFAULT_CANONICAL_TERMS
        else frozenset(t.lower() for t in canonical_terms)
    )
    single_fold_map = (
        _SINGLE_FOLD_LEXICON if canonical_terms is DEFAULT_CANONICAL_TERMS
        else _build_single_fold_map(canonical_terms)
    )

    was_masked = False
    had_repeats = bool(REPEAT_ASCII_RE.search(core))
    low = core.lower()

    # 1. Exact asterisk/symbol mask patterns (high precision — require at least one
    #    actual mask/symbol char so plain words like "shit" or "bitch" are NOT
    #    falsely flagged as masked tokens!)
    if any(ch in _MASK_TRIGGER_CHARS for ch in core):
        for pat, canon in DEFAULT_MASK_PATTERNS:
            if pat.match(core):
                return prefix + _match_case(core, canon) + suffix, True, had_repeats
        # Flag unknown asterisk masks (e.g., "M*********", "x**y") WITHOUT guessing
        if "*" in core:
            return token, True, had_repeats

    # 2. Mixed letter + leetspeak substitution (only when non-letter leet char is present)
    if HAS_MASK_SYMBOL_RE.search(core):
        leet_decoded = low.translate(LEET_MAP)
        # Check exact canonical lexicon or spelling variants or single-fold lexicon
        folded_2 = _fold_repeats(leet_decoded, max_repeat=2)
        folded_1 = _fold_all_repeats(leet_decoded)
        if leet_decoded in canonical_set:
            return prefix + _match_case(core, leet_decoded) + suffix, True, had_repeats
        if leet_decoded in variants:
            return prefix + _match_case(core, variants[leet_decoded]) + suffix, True, had_repeats
        if folded_2 in canonical_set:
            return prefix + _match_case(core, folded_2) + suffix, True, had_repeats
        if folded_2 in variants:
            return prefix + _match_case(core, variants[folded_2]) + suffix, True, had_repeats
        if folded_1 in single_fold_map:
            return prefix + _match_case(core, single_fold_map[folded_1]) + suffix, True, had_repeats
        # Otherwise keep original token intact (protects usernames/codes like "v2", "mp3", "b4")
        return token, False, had_repeats

    # 3. Direct spelling / phonetic variant lookup
    if low in variants:
        return prefix + _match_case(core, variants[low]) + suffix, True, had_repeats

    # 4. Repeated-character compression (3+ identical ASCII letters)
    if had_repeats:
        folded_1 = _fold_all_repeats(low)
        if folded_1 in single_fold_map:
            return prefix + _match_case(core, single_fold_map[folded_1]) + suffix, False, True
        # For non-lexicon words (e.g., "sooooo", "noooo", "yesss", "podaaa"),
        # compress 3+ repeats down to 2 chars (preserves emphasis without breaking words)
        compressed = _fold_repeats(core, max_repeat=2)
        return prefix + compressed + suffix, False, True

    return token, False, False


def _collapse_spaced_letters(text: str) -> Tuple[str, bool]:
    """Collapse 4+ spaced single ASCII letters like 'i d i o t' -> 'idiot'."""
    found = False

    def _repl(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        return re.sub(r"[ \t]+", "", match.group(1))

    result = SPACED_LETTERS_RE.sub(_repl, text)
    return result, found


def clean_text_detailed(
    text: str,
    normalize_obfuscation: bool = True,
    collapse_spaced: bool = True,
    spelling_variants: Optional[Dict[str, str]] = None,
) -> NormalizationResult:
    """
    Perform minimal, meaning-preserving normalization suitable for multilingual
    transformers (XLM-RoBERTa / mBERT) and return diagnostic metadata.

    Preserves:
      - All emojis, repeated emojis, emoji combinations, and ZWJ sequences.
      - Malayalam, Tamil, Kannada script characters including chillu & ZWJ/ZWNJ.
      - Casing and expressive punctuation (!, ?).
      - Unknown masked tokens verbatim (flagged, never fabricated).
    """
    # NFC keeps Malayalam vowel signs and combining marks consistent.
    # NOTE: Do NOT strip U+200D (ZWJ) or U+200C (ZWNJ)!
    t = unicodedata.normalize("NFC", text)
    t = t.replace("\xa0", " ")
    t = URL_RE.sub("[URL]", t)
    t = MENTION_RE.sub("[USER]", t)
    t = WS_RE.sub(" ", t).strip()

    emojis = extract_emojis(t)
    script_profile = detect_script_profile(t)

    has_spaced = False
    if collapse_spaced:
        t, has_spaced = _collapse_spaced_letters(t)

    has_masked = False
    has_repeated = False
    changed_tokens: List[Tuple[str, str]] = []

    if normalize_obfuscation and t:
        out_tokens: List[str] = []
        for tok in t.split(" "):
            norm_tok, tok_masked, tok_rep = normalize_obfuscated_token(
                tok, spelling_variants=spelling_variants
            )
            if tok_masked:
                has_masked = True
            if tok_rep:
                has_repeated = True
            if norm_tok != tok:
                changed_tokens.append((tok, norm_tok))
            out_tokens.append(norm_tok)
        t = " ".join(out_tokens)

    return NormalizationResult(
        clean_text=t,
        script_profile=script_profile,
        has_emoji=bool(emojis),
        emoji_count=len(emojis),
        emojis=emojis,
        has_masked_token=has_masked,
        has_spaced_word=has_spaced,
        has_repeated_chars=has_repeated,
        normalized_tokens=changed_tokens,
    )


def clean_comment_text(text: str) -> str:
    """Convenience wrapper returning only clean_text."""
    return clean_text_detailed(text).clean_text
