#!/usr/bin/env python3
"""Build the HarmLock 200-comment blinded human annotation pilot from val.csv ONLY.

Strictly read-only on val.csv and test.csv.
Verifies ZERO overlap with frozen test.csv (both dup_group_id and normalized clean_text).
Never exposes source labels, proposed labels, or model predictions in the annotator CSV.
"""

from __future__ import annotations

import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

SEED = 42
VAL_CSV = Path("/mnt/c/Users/USER/.gemini/antigravity/brain/0b875139-fe6d-4951-9436-e1f950575d28/scratch/val.csv")
TEST_CSV = Path("/mnt/c/Users/USER/.gemini/antigravity/brain/0b875139-fe6d-4951-9436-e1f950575d28/scratch/test.csv")
OUT_DIR = Path("/mnt/c/Users/USER/HarmLock-git/dataset_audit/pilot_200")
COORD_DIR = OUT_DIR / "coordinator_only"

ML_RE = re.compile(r"[\u0D00-\u0D7F]")
LAT_RE = re.compile(r"[A-Za-z]")
OOMB_RE = re.compile(r"(?:\boomb\w*\b|ഊമ്പ)", re.IGNORECASE)
DEATH_ML_RE = re.compile(r"(?:\b(?:chav\w*|chaw\w*|chath\w*|kollum|kolla\w*|die|kill)\b|ചാവ|ചാക|കൊല്ല)", re.IGNORECASE)
SLUR_ML_RE = re.compile(
    r"(?:\b(?:myr\w*|mair\w*|thayol\w*|poori\w*|pooran\w*|oomb\w*|thendi\w*|kazhuv\w*|naari\w*|potta\w*|oola\w*|sudapp\w*|sangh?i\w*|naduviral|koppe|kopile|daash\w*|moonch\w*)\b"
    r"|മൈര|മൈര്|തായോ|പൂറി|പൂറ്|കുണ്ണ|ഊമ്പ|തെണ്ടി|കഴുവേ|നാറി|സുഡാപ്പി|സംഘി|നടുവിരൽ|കോപ്പ്)",
    re.IGNORECASE,
)
MOVIE_RE = re.compile(
    r"(?:\b(?:padam|movie|film|trailer|teaser|rating|review|flop|bore|mungiya|valip|verupp?ikkal|verupikkal|like adi)\b|പടം|സിനിമ|ട്രെയിലർ|ടീസർ|റിവ്യൂ|ദുരന്തം)",
    re.IGNORECASE,
)
QUOTE_EN_RE = re.compile(
    r'(?:quote:|alleged|article says|wikipedia|policy|"[^"]{8,120}(?:idiot|stupid|dumb|fuck|shit|bastard|ass|bitch|moron)[^"]{0,80}")',
    re.IGNORECASE,
)
DEATH_EN_RE = re.compile(
    r"\b(?:kill yourself|go die|should die|hope you die|rot in hell|kys|suicide|burn in hell|kill you|murder you)\b",
    re.IGNORECASE,
)
PROF_POS_RE = re.compile(
    r"\b(?:fuckin[g]?\s+(?:awesome|hell|amazing|great|love|good|brilliant|epic)|badass|damn\s+good|holy\s+shit)\b",
    re.IGNORECASE,
)


def norm_clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def ml_lang_label(row: dict) -> str:
    if row["language"] != "Malayalam":
        return row["language"]
    t = row["clean_text"]
    hm, hl = bool(ML_RE.search(t)), bool(LAT_RE.search(t))
    if hm and hl:
        return "Malayalam-English Code-Mixed"
    if hm:
        return "Malayalam"
    return "Manglish"


def main() -> None:
    rng = random.Random(SEED)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    COORD_DIR.mkdir(parents=True, exist_ok=True)

    with TEST_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        test_rows = list(csv.DictReader(f))
    test_gids = {r["dup_group_id"] for r in test_rows}
    test_clean = {norm_clean(r["clean_text"]) for r in test_rows}

    with VAL_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        raw_val = list(csv.DictReader(f))

    # Exclude any val rows colliding with test.csv by dup_group_id or normalized clean_text
    # Also exclude blank/ultra-trivial placeholder-like rows
    val_rows = []
    excluded_overlap = 0
    for r in raw_val:
        nc = norm_clean(r["clean_text"])
        if r["dup_group_id"] in test_gids or nc in test_clean:
            excluded_overlap += 1
            continue
        if not nc or len(nc) < 4:
            continue
        r["_lang_display"] = ml_lang_label(r)
        r["_norm_clean"] = nc
        val_rows.append(r)

    chosen: list[dict] = []
    used_ids: set[tuple[str, str]] = set()
    used_clean: set[str] = set()
    shortages: list[str] = []

    def take(label: str, category_blind: str, reason_coord: str, predicate, quota: int) -> int:
        pool = [
            r
            for r in val_rows
            if (r["source_dataset"], r["source_row_id"]) not in used_ids
            and r["_norm_clean"] not in used_clean
            and predicate(r)
        ]
        rng.shuffle(pool)
        picked = pool[:quota]
        for r in picked:
            used_ids.add((r["source_dataset"], r["source_row_id"]))
            used_clean.add(r["_norm_clean"])
            chosen.append(
                {
                    "row": r,
                    "category_for_sampling": category_blind,
                    "internal_pool_reason": reason_coord,
                }
            )
        if len(picked) < quota:
            shortages.append(f"{label}: requested {quota}, found {len(picked)}")
        return len(picked)

    # --- 1. MALAYALAM NATIVE SCRIPT (target 26) ---
    n_ml_harm = take(
        "ML native script harmful",
        "targeted_personal_insult",
        "ml_native_harmful_all_available",
        lambda r: r["_lang_display"] == "Malayalam" and r["proposed_severity"] != "Neither",
        17,
    )
    take(
        "ML native movie criticism",
        "movie_criticism_review",
        "ml_native_movie_review",
        lambda r: r["_lang_display"] == "Malayalam" and MOVIE_RE.search(r["clean_text"]),
        5,
    )
    take(
        "ML native general",
        "general_comment",
        "ml_native_general_neither",
        lambda r: r["_lang_display"] == "Malayalam" and r["proposed_severity"] == "Neither",
        4,
    )

    # --- 2. CODE-MIXED MALAYALAM+ENGLISH (target 16) ---
    take(
        "ML-EN code-mixed harmful",
        "targeted_personal_insult",
        "ml_codemixed_harmful_all_available",
        lambda r: r["_lang_display"] == "Malayalam-English Code-Mixed" and r["proposed_severity"] != "Neither",
        9,
    )
    take(
        "ML-EN code-mixed movie criticism",
        "movie_criticism_review",
        "ml_codemixed_movie_review",
        lambda r: r["_lang_display"] == "Malayalam-English Code-Mixed" and MOVIE_RE.search(r["clean_text"]),
        4,
    )
    take(
        "ML-EN code-mixed general",
        "general_comment",
        "ml_codemixed_general_neither",
        lambda r: r["_lang_display"] == "Malayalam-English Code-Mixed" and r["proposed_severity"] == "Neither",
        3,
    )

    # --- 3. MANGLISH (target 48) ---
    take(
        "Manglish oombiya expressions",
        "malayalam_offensive_expression",
        "manglish_oombiya_d3_clarification",
        lambda r: r["_lang_display"] in {"Manglish", "Malayalam", "Malayalam-English Code-Mixed"} and OOMB_RE.search(r["clean_text"]),
        6,
    )
    take(
        "Manglish death-related expressions",
        "death_related_expression",
        "manglish_death_cue_d4",
        lambda r: r["_lang_display"] in {"Manglish", "Malayalam", "Malayalam-English Code-Mixed"} and DEATH_ML_RE.search(r["clean_text"]),
        8,
    )
    take(
        "Manglish slur cue in Not_offensive",
        "malayalam_offensive_expression",
        "manglish_slur_cue_in_not_offensive",
        lambda r: r["_lang_display"] in {"Manglish", "Malayalam", "Malayalam-English Code-Mixed"}
        and r["proposed_severity"] == "Neither"
        and SLUR_ML_RE.search(r["clean_text"]),
        6,
    )
    # Grab remaining Manglish Severe first, then Moderate/Low for balanced coverage
    take(
        "Manglish severe pool",
        "targeted_personal_insult",
        "manglish_group_severe_pool",
        lambda r: r["_lang_display"] == "Manglish" and r["proposed_severity"] == "Severe",
        8,
    )
    take(
        "Manglish moderate pool",
        "targeted_personal_insult",
        "manglish_individual_moderate_pool",
        lambda r: r["_lang_display"] == "Manglish" and r["proposed_severity"] == "Moderate",
        7,
    )
    take(
        "Manglish low pool",
        "malayalam_offensive_expression",
        "manglish_untargeted_low_pool",
        lambda r: r["_lang_display"] == "Manglish" and r["proposed_severity"] == "Low",
        5,
    )
    take(
        "Manglish movie criticism",
        "movie_criticism_review",
        "manglish_movie_review",
        lambda r: r["_lang_display"] == "Manglish" and MOVIE_RE.search(r["clean_text"]),
        6,
    )

    # --- 4. HINGLISH (target 30) ---
    for orig in ("religion", "gender", "age"):
        take(
            f"Hinglish {orig}",
            "identity_based_content",
            f"hinglish_{orig}_d2",
            lambda r, o=orig: r["source_dataset"] == "mc_hinglish_1_0" and r["original_label"] == o,
            4,
        )
    for orig in ("abusive", "offensive", "mockery"):
        take(
            f"Hinglish {orig}",
            "targeted_personal_insult",
            f"hinglish_{orig}",
            lambda r, o=orig: r["source_dataset"] == "mc_hinglish_1_0" and r["original_label"] == o,
            4,
        )
    take(
        "Hinglish benign",
        "general_comment",
        "hinglish_not_cyberbullying",
        lambda r: r["source_dataset"] == "mc_hinglish_1_0" and r["original_label"] == "not_cyberbullying",
        6,
    )

    # --- 5. ENGLISH (target 65 -> plus top up to reach EXACTLY 200!) ---
    take(
        "EN celebratory profanity",
        "celebratory_or_casual_profanity",
        "en_celebratory_profanity_d3",
        lambda r: r["language"] == "English" and PROF_POS_RE.search(r["clean_text"]),
        6,
    )
    take(
        "EN death/self-harm",
        "death_related_expression",
        "en_death_self_harm_d4",
        lambda r: r["language"] == "English" and DEATH_EN_RE.search(r["clean_text"]),
        12,
    )
    take(
        "EN quoted/reported speech",
        "quoted_reported_speech",
        "en_quoted_speech_d5",
        lambda r: r["language"] == "English" and QUOTE_EN_RE.search(r["raw_text"]),
        12,
    )
    take(
        "EN identity-based abuse",
        "identity_based_content",
        "en_jigsaw_identity_hate_d2",
        lambda r: r["source_dataset"] == "jigsaw_en" and '"identity_hate":1' in r["original_label"],
        12,
    )
    take(
        "EN Jigsaw bug M1 (toxic=0,obscene=1,insult=1)",
        "targeted_personal_insult",
        "en_jigsaw_m1_bug_pool",
        lambda r: r["source_dataset"] == "jigsaw_en"
        and '"toxic":0' in r["original_label"]
        and '"obscene":1' in r["original_label"]
        and '"insult":1' in r["original_label"],
        8,
    )
    take(
        "EN targeted insult (HASOC/Jigsaw Moderate)",
        "targeted_personal_insult",
        "en_targeted_moderate_pool",
        lambda r: r["language"] == "English" and r["proposed_severity"] == "Moderate",
        6,
    )
    # Fill remaining to hit exactly 200 (after Tamil/Kannada)
    # --- 6. TAMIL (target 10) & KANNADA (target 5) ---
    take(
        "Tamil group/harmful",
        "targeted_personal_insult",
        "ta_group_or_harmful",
        lambda r: r["source_dataset"] == "dravidian_ta" and r["proposed_severity"] != "Neither",
        6,
    )
    take(
        "Tamil general",
        "general_comment",
        "ta_general_neither",
        lambda r: r["source_dataset"] == "dravidian_ta" and r["proposed_severity"] == "Neither",
        4,
    )
    take(
        "Kannada harmful",
        "targeted_personal_insult",
        "kn_group_or_harmful",
        lambda r: r["source_dataset"] == "dravidian_kn" and r["proposed_severity"] != "Neither",
        3,
    )
    take(
        "Kannada general",
        "general_comment",
        "kn_general_neither",
        lambda r: r["source_dataset"] == "dravidian_kn" and r["proposed_severity"] == "Neither",
        2,
    )

    # Top up remaining slots to EXACTLY 200 using English general Neither & Manglish movie reviews
    remaining = 200 - len(chosen)
    if remaining > 0:
        ml_topup = take(
            "Top-up Manglish movie criticism",
            "movie_criticism_review",
            "topup_manglish_movie_review",
            lambda r: r["_lang_display"] == "Manglish" and MOVIE_RE.search(r["clean_text"]),
            min(remaining, 4),
        )
        remaining = 200 - len(chosen)
    if remaining > 0:
        take(
            "Top-up EN general Neither",
            "general_comment",
            "topup_en_general_neither",
            lambda r: r["language"] == "English" and r["proposed_severity"] == "Neither",
            remaining,
        )

    assert len(chosen) == 200, f"Expected exactly 200 samples, got {len(chosen)}"

    # Blind shuffle before assigning sample_id
    rng.shuffle(chosen)

    blind_rows = []
    coord_rows = []
    for idx, item in enumerate(chosen, start=1):
        r = item["row"]
        sid = f"HL-PILOT-{idx:03d}"
        blind_rows.append(
            {
                "sample_id": sid,
                "original_text": r["raw_text"],
                "language": r["_lang_display"],
                "category_for_sampling": item["category_for_sampling"],
                "annotator_1_label": "",
                "annotator_2_label": "",
                "annotator_1_notes": "",
                "annotator_2_notes": "",
                "adjudicated_label": "",
            }
        )
        coord_rows.append(
            {
                "sample_id": sid,
                "language": r["_lang_display"],
                "category_for_sampling": item["category_for_sampling"],
                "internal_pool_reason": item["internal_pool_reason"],
                "source_split": r["split"],
                "source_dataset": r["source_dataset"],
                "source_row_id": r["source_row_id"],
                "dup_group_id": r["dup_group_id"],
                "original_label": r["original_label"],
                "proposed_severity": r["proposed_severity"],
                "mapping_confidence": r["mapping_confidence"],
                "clean_text": r["clean_text"],
            }
        )

    blind_fields = [
        "sample_id",
        "original_text",
        "language",
        "category_for_sampling",
        "annotator_1_label",
        "annotator_2_label",
        "annotator_1_notes",
        "annotator_2_notes",
        "adjudicated_label",
    ]
    blind_path = OUT_DIR / "annotation_pilot_200_blinded.csv"
    with blind_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=blind_fields)
        w.writeheader()
        w.writerows(blind_rows)

    coord_fields = [
        "sample_id",
        "language",
        "category_for_sampling",
        "internal_pool_reason",
        "source_split",
        "source_dataset",
        "source_row_id",
        "dup_group_id",
        "original_label",
        "proposed_severity",
        "mapping_confidence",
        "clean_text",
    ]
    coord_path = COORD_DIR / "coordinator_reference_key.csv"
    with coord_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=coord_fields)
        w.writeheader()
        w.writerows(coord_rows)

    # Strict post-build sanity checks
    assert all(r["source_split"] == "val" for r in coord_rows), "Non-val row leaked!"
    assert all(r["dup_group_id"] not in test_gids for r in coord_rows), "test.csv dup_group_id leaked!"
    assert all(norm_clean(r["clean_text"]) not in test_clean for r in coord_rows), "test.csv clean_text leaked!"
    assert all(
        r[c] == ""
        for r in blind_rows
        for c in ("annotator_1_label", "annotator_2_label", "annotator_1_notes", "annotator_2_notes", "adjudicated_label")
    ), "Non-blank annotation field detected!"

    stats = {
        "seed": SEED,
        "source_split": "val.csv ONLY (0 rows from frozen test.csv)",
        "excluded_val_test_overlap_rows": excluded_overlap,
        "total_samples": len(blind_rows),
        "language_distribution": dict(sorted(Counter(r["language"] for r in blind_rows).items())),
        "category_distribution": dict(sorted(Counter(r["category_for_sampling"] for r in blind_rows).items())),
        "coordinator_only_proposed_severity_distribution": dict(
            sorted(Counter(r["proposed_severity"] for r in coord_rows).items())
        ),
        "coordinator_only_source_dataset_distribution": dict(
            sorted(Counter(r["source_dataset"] for r in coord_rows).items())
        ),
        "shortages_reported": shortages,
    }
    (COORD_DIR / "pilot_sampling_stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
