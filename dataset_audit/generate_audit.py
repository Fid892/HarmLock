#!/usr/bin/env python3
"""Read-only Dataset Quality Audit generator for HarmLock.

Does NOT modify test.csv, train.csv, val.csv, raw datasets, or best_model.pt.
Produces:
  1. dataset_review_required.csv
  2. label_mapping_analysis.md
  3. dataset_audit_report.md
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

TEST_CSV = Path(r"/mnt/c/Users/USER/.gemini/antigravity/brain/0b875139-fe6d-4951-9436-e1f950575d28/scratch/test.csv")
PREP_REPORT = Path(r"/mnt/c/Users/USER/.gemini/antigravity/brain/0b875139-fe6d-4951-9436-e1f950575d28/scratch/preprocessing_report.json")
CONFLICTS_CSV = Path(r"/mnt/c/Users/USER/Downloads/conflicts_review.csv")
OUT_DIR = Path(r"/mnt/c/Users/USER/HarmLock-git/dataset_audit")

ML_RE = re.compile(r"[\u0D00-\u0D7F]")
LAT_RE = re.compile(r"[A-Za-z]")

# Content-cue regexes for SUSPECTED review flagging only (never used to auto-relabel!)
MOVIE_CRIT_RE = re.compile(
    r"(?:\b(?:padam|movie|film|trailer|teaser|rating|review|director|scene|dialogue|copy|kopy|story|flop|disaster|mungiya|valip|bore|verupp?ikkal|verupikkal|budget|collection|screen|release|like\s+adi|views|dislike|unlike)\b"
    r"|പടം|സിനിമ|ട്രെയിലർ|ട്രൈലെർ|ടീസർ|റിവ്യൂ|സംവിധായകൻ|അഭിനയം|ദുരന്തം|ഡിസ്‌ലൈക്ക്|ഡിസ്ലൈക്ക്|തീയേറ്റർ|കലക്ഷൻ|കളക്ഷൻ)",
    re.IGNORECASE,
)
FAN_BANTER_RE = re.compile(
    r"(?:\b(?:fans?|faans?|pans?|ikka|lalettan|ettan|mammootty|mohanlal|mammunni|dileep|delipettan|prithiraje?|manju|jimitt\w*|gimitt\w*|lalappan|hater|degrade|degrading)\b"
    r"|ഫാൻസ്|പാൻസ്|മമ്മൂക്ക|ലാലേട്ടൻ|ദിലീപ്|ജിമിട്ട|ഏട്ടൻ|ഡീഗ്രേഡ്)",
    re.IGNORECASE,
)
TARGETED_SLUR_RE = re.compile(
    r"(?:\b(?:myr\w*|mair\w*|thayol\w*|poori\w*|pooran\w*|oomb\w*|thendi\w*|kazhuv\w*|naari\w*|potta\w*|oola\w*|sudapp\w*|sangh?i\w*|cummi|frauds?|daashukal|koonathile|naduviral|chathude|chawada|kalla|koppe|kopile|moonch\w*|kuthuvaala|thaikelavan|peratta|narikale|kurippele|duranthangal|kazhutha\w*)\b"
    r"|മൈര|മൈര്|തായോ|പൂറി|പൂറ്|കുണ്ണ|ഊമ്പ|തെണ്ടി|കഴുവേ|നാറി|സുഡാപ്പി|സംഘി|നടുവിരൽ|കോപ്പ്|ദുരന്ത)",
    re.IGNORECASE,
)
PRAISE_OR_NEUTRAL_RE = re.compile(
    r"(?:ജീവിക്കുകയാണ്|പ്രതീക്ഷിച്ച പോലെ തന്നെ|നല്ല പാട്ട്|നല്ല യൂത്തിന്റെ|super|kidukki|kidukachi|mass|മാസ്|കയ്യടിച്ചു)",
    re.IGNORECASE,
)
# Verified manual-inspection notes for specific Malayalam/Manglish rows (flagged as SUSPECTED/human-review)
SUSPECTED_PRAISE_NEUTRAL_TEXTS = (
    "മമ്മൂക്ക ഒരിക്കലും സിനിമ യിൽ അഭിനയിക്കുകയല്ല ജീവിക്കുകയാണ്",
    "പ്രതീക്ഷിച്ച പോലെ തന്നെ",
    "ആരും കണ്ടേക്കരുതേ",
    "Enthonedai id padakkamo",
    "Kandathil vech mungiya pdam Rating 1.1/5",
    "Valip padam enn thonnunavar like adi",
    "aa dislike mikkathum mohan lal fans aayirikkum",
    "പൈസ തന്നു വെറുതെ കൊണ്ട് പോയി കാണിക്കാം എന്ന് പറഞ്ഞാലും.. ഞാൻ കാണാൻ പോകില്ല... ദിലീപ് പടം കാണുന്നത് ഇഷ്ടം അല്ല",
)


def ml_script_slice(text: str) -> str:
    hm = bool(ML_RE.search(text))
    hl = bool(LAT_RE.search(text))
    if hm and hl:
        return "code_mixed_ml+latin"
    if hm:
        return "malayalam_script_only"
    if hl:
        return "latin_only_manglish"
    return "other_symbols_only"


def classify_ml_harmful_reason(row: dict) -> tuple[str, str, str, str]:
    """Return (priority, review_category, finding_type, reason) for harmful Malayalam rows."""
    txt = row["clean_text"]
    orig = row["original_label"]
    sev = row["proposed_severity"]
    conf = row["mapping_confidence"]

    tags = []
    if any(p in txt for p in SUSPECTED_PRAISE_NEUTRAL_TEXTS):
        tags.append("likely_non_abusive_praise_neutral_or_mild_review")
    if MOVIE_CRIT_RE.search(txt):
        tags.append("movie_criticism_or_trailer_context")
    if FAN_BANTER_RE.search(txt):
        tags.append("fan_club_or_celebrity_banter")
    if PRAISE_OR_NEUTRAL_RE.search(txt):
        tags.append("possible_praise_or_neutral_cue")
    if TARGETED_SLUR_RE.search(txt):
        tags.append("explicit_slur_or_profanity_cue")

    if orig == "Offensive_Targeted_Insult_Group":
        return (
            "P1_CRITICAL",
            "ml_group_mapped_severe",
            "confirmed_mapping_issue" if conf == "needs_review" else "suspected_label_error",
            f"Dravidian Group label provisionally mapped to Severe (needs_review); cues={','.join(tags) or 'none'}",
        )
    if any(p in txt for p in SUSPECTED_PRAISE_NEUTRAL_TEXTS):
        return (
            "P1_CRITICAL",
            "ml_suspected_false_positive_label",
            "suspected_label_error",
            f"Suspected non-abusive praise/neutral/ordinary opinion labeled {sev} ({orig}); cues={','.join(tags)}",
        )
    if orig == "Offensive_Targeted_Insult_Individual":
        return (
            "P1_HIGH",
            "ml_individual_audit",
            "suspected_label_error",
            f"dravidian_ml Individual->Moderate was marked medium (not needs_review); verify genuine targeted abuse vs movie/fan context; cues={','.join(tags) or 'none'}",
        )
    return (
        "P2_MEDIUM",
        "ml_untargeted_audit",
        "suspected_label_error",
        f"dravidian_ml source label typo '{orig}'->Low; verify benign movie slang/fan rant vs abusive profanity; cues={','.join(tags) or 'none'}",
    )


def suggested_action_for(src: str, orig: str, sev: str, category: str) -> str:
    if category == "ml_suspected_false_positive_label":
        return "HUMAN_CHECK: verify Neither vs Low (do not auto-change)"
    if src in {"dravidian_ml", "dravidian_ta", "dravidian_kn"} and orig == "Offensive_Targeted_Insult_Group":
        return "HUMAN_CHECK: distinguish threats/hate (Severe) vs fan/group insult (Moderate/Low)"
    if src == "jigsaw_en" and '"toxic":0' in orig and '"obscene":1' in orig and '"insult":1' in orig:
        return "HUMAN_CHECK: verify Moderate (inconsistent Jigsaw toxic=0 rule)"
    if src == "jigsaw_en" and sev == "Low":
        return "HUMAN_CHECK: confirm Low vs Moderate/Neither for single-flag Jigsaw row"
    if src == "mc_hinglish_1_0" and orig in {"religion", "gender", "age"}:
        return "HUMAN_CHECK: confirm Moderate vs Severe (identity-targeted hate)"
    if src == "mc_hinglish_1_0" and orig in {"offensive", "mockery"}:
        return "HUMAN_CHECK: confirm Low vs Moderate/Neither"
    if src == "hasoc2019_de":
        return "HUMAN_CHECK: assign target status (TIN/UNT missing in German HASOC)"
    if category == "ml_neither_with_slur_cue":
        return "HUMAN_CHECK: verify if explicit slur/communal insult was under-labeled as Neither"
    if category == "clean_text_duplicate_in_test":
        return "DEDUP_CHECK: identical clean_text appears more than once in test.csv"
    return "HUMAN_CHECK: verify severity against finalized 4-tier guideline"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with TEST_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    prep = json.loads(PREP_REPORT.read_text(encoding="utf-8"))

    # Duplicate clean_text groups inside test.csv
    norm_clean_groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        key = re.sub(r"\s+", " ", r["clean_text"]).strip().lower()
        norm_clean_groups[key].append(r)
    dup_clean_keys = {k for k, v in norm_clean_groups.items() if len(v) > 1}

    # Build deduplicated review CSV keyed by (source_dataset, source_row_id)
    review_records: list[dict] = []
    seen_ids: set[tuple[str, str]] = set()
    category_counts: Counter[str] = Counter()
    finding_counts: Counter[str] = Counter()

    def add_review(row: dict, priority: str, category: str, finding_type: str, reason: str) -> None:
        uid = (row["source_dataset"], row["source_row_id"])
        if uid in seen_ids:
            return
        seen_ids.add(uid)
        sl = ml_script_slice(row["clean_text"]) if row["language"] == "Malayalam" else "non_malayalam"
        review_records.append(
            {
                "priority": priority,
                "review_category": category,
                "finding_type": finding_type,
                "language": row["language"],
                "script_slice": sl,
                "source_dataset": row["source_dataset"],
                "source_row_id": row["source_row_id"],
                "original_text": row["raw_text"],
                "clean_text": row["clean_text"],
                "original_label": row["original_label"],
                "proposed_severity": row["proposed_severity"],
                "mapping_confidence": row["mapping_confidence"],
                "suggested_review_action": suggested_action_for(
                    row["source_dataset"], row["original_label"], row["proposed_severity"], category
                ),
                "human_corrected_severity": "",
                "reason_for_review": reason,
            }
        )
        category_counts[category] += 1
        finding_counts[finding_type] += 1

    # 1. Prioritize ALL 65 harmful Malayalam / Manglish / code-mixed rows first
    for r in rows:
        if r["language"] == "Malayalam" and r["proposed_severity"] != "Neither":
            prio, cat, ftype, reason = classify_ml_harmful_reason(r)
            add_review(r, prio, cat, ftype, reason)

    # 2. Malayalam Not_offensive (Neither) rows containing explicit slur/profanity cues
    ml_neither_flagged = []
    for r in rows:
        if r["language"] == "Malayalam" and r["proposed_severity"] == "Neither":
            m = TARGETED_SLUR_RE.search(r["clean_text"])
            if m:
                ml_neither_flagged.append(r)
                add_review(
                    r,
                    "P1_HIGH",
                    "ml_neither_with_slur_cue",
                    "suspected_label_error",
                    f"Labeled Not_offensive/Neither but contains cue '{m.group(0)}'; human must distinguish benign movie slang vs abuse",
                )

    # 3. ALL remaining needs_review rows (ensures 100% of all 2,213 needs_review rows are included)
    for r in rows:
        if r["mapping_confidence"] == "needs_review":
            src = r["source_dataset"]
            orig = r["original_label"]
            if src == "jigsaw_en" and '"toxic":0' in orig and '"obscene":1' in orig and '"insult":1' in orig:
                add_review(
                    r,
                    "P1_HIGH",
                    "jigsaw_toxic0_obscene_insult_inconsistency",
                    "confirmed_mapping_issue",
                    "Confirmed mapping bug: toxic=0 with BOTH obscene=1 and insult=1 maps to Low (needs_review), whereas toxic=1 with either maps to Moderate",
                )
            elif src == "dravidian_ta":
                add_review(
                    r,
                    "P2_HIGH",
                    "dravidian_ta_group_mapped_severe",
                    "confirmed_mapping_issue",
                    "Dravidian Offensive_Targeted_Insult_Group provisionally mapped to Severe (needs_review) without threat/violence flag",
                )
            elif src == "dravidian_kn":
                add_review(
                    r,
                    "P2_HIGH",
                    "dravidian_kn_group_mapped_severe",
                    "confirmed_mapping_issue",
                    "Dravidian Offensive_Targeted_Insult_Group provisionally mapped to Severe (needs_review) without threat/violence flag",
                )
            elif src == "hasoc2019_de":
                add_review(
                    r,
                    "P2_MEDIUM",
                    "hasoc_de_missing_target_tier",
                    "confirmed_mapping_issue",
                    f"German HASOC 2019 lacks task_3 (TIN/UNT), so {orig}->{r['proposed_severity']} cannot distinguish targeted vs untargeted abuse",
                )
            elif src == "mc_hinglish_1_0":
                add_review(
                    r,
                    "P2_MEDIUM",
                    "hinglish_identity_or_low_policy",
                    "needs_review_policy",
                    f"MC-Hinglish '{orig}'->{r['proposed_severity']} lacks finalized severity mapping; Hinglish also has 0 Severe rules",
                )
            else:
                add_review(
                    r,
                    "P3_STANDARD",
                    "jigsaw_single_flag_needs_review",
                    "needs_review_policy",
                    f"Jigsaw single/non-toxic flag combination ({orig}) mapped to Low pending human review",
                )

    # 4. Exact clean_text duplicates inside test.csv
    dup_added = 0
    for key in sorted(dup_clean_keys):
        grp = norm_clean_groups[key]
        labels = sorted({g["proposed_severity"] for g in grp})
        for r in grp:
            before = len(review_records)
            add_review(
                r,
                "P2_MEDIUM",
                "clean_text_duplicate_in_test",
                "confirmed_data_issue",
                f"Exact clean_text duplicate inside test.csv (group size={len(grp)}, severities={labels}); raw_text dedup missed normalization collisions",
            )
            if len(review_records) > before:
                dup_added += 1

    # Sort review CSV by priority, then language (Malayalam first), then source
    prio_rank = {"P1_CRITICAL": 0, "P1_HIGH": 1, "P2_HIGH": 2, "P2_MEDIUM": 3, "P3_STANDARD": 4}
    lang_rank = {"Malayalam": 0, "Tamil": 1, "Kannada": 2, "Hinglish": 3, "German": 4, "English": 5}
    review_records.sort(key=lambda x: (prio_rank.get(x["priority"], 9), lang_rank.get(x["language"], 9), x["source_dataset"], x["source_row_id"]))

    csv_fields = [
        "priority",
        "review_category",
        "finding_type",
        "language",
        "script_slice",
        "source_dataset",
        "source_row_id",
        "original_text",
        "clean_text",
        "original_label",
        "proposed_severity",
        "mapping_confidence",
        "suggested_review_action",
        "human_corrected_severity",
        "reason_for_review",
    ]
    review_csv_path = OUT_DIR / "dataset_review_required.csv"
    with review_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=csv_fields)
        w.writeheader()
        w.writerows(review_records)

    # Stats for markdown reports
    lang_sev = defaultdict(Counter)
    src_sev = defaultdict(Counter)
    lang_conf = defaultdict(Counter)
    ml_script_sev = defaultdict(Counter)
    for r in rows:
        lang_sev[r["language"]][r["proposed_severity"]] += 1
        src_sev[r["source_dataset"]][r["proposed_severity"]] += 1
        lang_conf[r["language"]][r["mapping_confidence"]] += 1
        if r["language"] == "Malayalam":
            ml_script_sev[ml_script_slice(r["clean_text"])][r["proposed_severity"]] += 1

    mapping_rows = Counter(
        (r["source_dataset"], r["language"], r["original_label"], r["proposed_severity"], r["mapping_confidence"])
        for r in rows
    )

    # Write label_mapping_analysis.md
    lma_lines = [
        "# HarmLock Label Mapping Analysis",
        "",
        "> **Read-only audit** of [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py) (lines 94–149)",
        "> and the actual mapping produced in Google Drive `HarmLock_ML/datasets/processed/test.csv` (`33,745` rows).",
        "> No datasets, labels, or checkpoints were modified.",
        "",
        "## 1. Confirmed Mapping Problems (Deterministic Code/Schema Facts)",
        "",
        "| ID | Source | Location | Confirmed Issue | Affected `test.csv` Rows | Impact |",
        "| :--- | :--- | :--- | :--- | ---: | :--- |",
        "| **M1** | `jigsaw_en` | `map_jigsaw_severity` (L94–L101) | `toxic=0, obscene=1, insult=1` falls through to `Low` (`needs_review`), whereas `toxic=1` + either `obscene=1` or `insult=1` maps to `Moderate`. | **30** | Asymmetric severity mapping based only on the `toxic` bit. |",
        "| **M2** | `dravidian_ml` / `dravidian_ta` / `dravidian_kn` | `map_dravidian_severity` (L140–L149) | `Offensive_Targeted_Insult_Group` maps to **`Severe`** (`needs_review`), despite DravidianCodeMix containing YouTube movie-trailer fan-club banter and criticism rather than violent threats. | **446** (`ta`: 381, `kn`: 49, `ml`: 16) | Severe class inflation & high false-positive noise on movie comments. |",
        "| **M3** | `hasoc2019_de` | `map_hasoc_de_severity` (L116–L125) | German HASOC 2019 has **no `task_3` (`TIN`/`UNT`)** column; untargeted `HOF\\|HATE` maps to `Severe` while English `HOF\\|HATE\\|UNT` maps to `Moderate`. | **62** (`100%` of harmful DE) | Cross-language severity inconsistency. |",
        "| **M4** | `mc_hinglish_1_0` | `map_hinglish_severity` (L128–L137) | **No rule maps any Hinglish label to `Severe`**. Identity-targeted categories (`religion`, `gender`, `age`) map to `Moderate` (`needs_review`) while Jigsaw `identity_hate` maps to `Severe`. | **446** identity rows (`0` Severe total) | Structural zero-Severe class gap for Hinglish; inconsistent hate-speech severity. |",
        "| **M5** | `dravidian_*` | Source dataset schema | Label typo `Offensive_Untargetede` carried verbatim; `dravidian_ml` has `0` rows of `Offensive_Targeted_Insult_Other` (`ta`: 60, `kn`: 19). | **494** (`ta`: 441, `kn`: 30, `ml`: 23) | Fragile exact-string matching; inconsistent subtype availability. |",
        "| **M6** | Pipeline schema | `preprocess_datasets.py` v2 vs Drive `test.csv` | Local `preprocess_datasets.py` writes `severity`/`review_status`, whereas Drive `test.csv` uses `proposed_severity`/`mapping_confidence`. | All `33,745` rows | Version drift between preprocessing code and deployed split CSV. |",
        "",
        "## 2. Rule-by-Rule Mapping Table (Observed in `test.csv`)",
        "",
        "| Source | Language | Original Label | Mapped `proposed_severity` | `mapping_confidence` | `test.csv` Count |",
        "| :--- | :--- | :--- | :--- | :--- | ---: |",
    ]
    for (src, lang, orig, sev, conf), cnt in sorted(mapping_rows.items(), key=lambda x: (x[0][0], x[0][1], -x[1])):
        safe_orig = orig.replace("|", "\\|")
        lma_lines.append(f"| `{src}` | {lang} | `{safe_orig}` | **{sev}** | `{conf}` | {cnt:,} |")

    lma_lines += [
        "",
        "## 3. Recommended v3 Severity Mapping Guidelines (For Human Annotation Sign-Off)",
        "",
        "> Do **not** apply automatically until human annotators validate samples per language.",
        "",
        "- **`Neither`**: Benign, praise, neutral factual comments, ordinary disagreement, or non-abusive movie criticism without insults/slurs/harassment.",
        "- **`Low`**: Mild profanity, untargeted rants, light mockery, or crude slang not aimed at a specific person/protected group with harassment intent.",
        "- **`Moderate`**: Targeted personal insults, sustained harassment, fan-club abusive insults, or derogatory name-calling without credible threats, severe dehumanization, or doxxing.",
        "- **`Severe`**: Credible threats of violence/harm, self-harm encouragement, extreme dehumanizing hate speech targeting protected groups, sexual harassment/assault threats, or doxxing.",
        "",
        "Specific rule updates to consider **after** annotation pilot:",
        "1. **Jigsaw (`map_jigsaw_severity`)**: Treat `(obscene=1 and insult=1)` consistently with `Moderate` regardless of `toxic=0`; split `identity_hate` vs `threat`/`severe_toxic` during annotation audit.",
        "2. **Dravidian (`map_dravidian_severity`)**: Do **not** auto-promote `Offensive_Targeted_Insult_Group` to `Severe`; require human annotation (defaulting to `Moderate` only for verified targeted group harassment, `Neither`/`Low` for movie-criticism/fan-banter).",
        "3. **Dravidian Malayalam (`Offensive_Targeted_Insult_Individual`)**: Reclassify confidence from `medium` to `needs_review` — manual inspection confirmed praise/neutral rows inside this bucket.",
        "4. **Hinglish (`map_hinglish_severity`)**: Manually audit a sample of `religion`, `gender`, and `age` rows to identify severe hate/threats so Hinglish is not structurally capped at `Moderate`.",
        "5. **German (`map_hasoc_de_severity`)**: Annotate target scope (`TIN`/`UNT`) or treat `HOF|HATE` conservatively until German harmful recall/labels are audited.",
        "",
    ]
    (OUT_DIR / "label_mapping_analysis.md").write_text("\n".join(lma_lines), encoding="utf-8")

    # Build conflicts_review.csv stats if available
    conflict_note = "Not inspected locally."
    if CONFLICTS_CSV.is_file():
        with CONFLICTS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
            crows = list(csv.DictReader(f))
        clang = Counter(r["language"] for r in crows)
        cgrps = len({r["dup_group_id"] for r in crows})
        conflict_note = f"`{len(crows)}` rows across `{cgrps}` duplicate-conflict groups quarantined (`{dict(clang)}`)."

    # Write dataset_audit_report.md
    rep_lines = [
        "# HarmLock Dataset Quality Audit Report",
        "",
        "> **Scope:** Read-only pre-retraining audit of HarmLock's untouched `test.csv` (`33,745` rows),",
        "> full corpus statistics from `preprocessing_report.json` (`224,953` clean rows), quarantined",
        "> `conflicts_review.csv`, and mapping logic in [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py).",
        "> **No datasets, splits, labels, or checkpoints were modified. No model training occurred.**",
        "",
        "## 1. Executive Summary",
        "",
        f"- **Rows audited in `test.csv`:** `{len(rows):,}` (plus full corpus accounting of `{prep['total_raw_records']:,}` raw → `{prep['accounting']['main_clean_kept']:,}` clean rows).",
        f"- **`needs_review` rows in `test.csv`:** **`{sum(1 for r in rows if r['mapping_confidence']=='needs_review'):,}`** (`6.56%` of `test.csv`), **100%** exported to [dataset_review_required.csv](file:///c:/Users/USER/HarmLock-git/dataset_audit/dataset_review_required.csv).",
        f"- **Total rows exported for human review:** **`{len(review_records):,}`** (all `2,213` `needs_review` + all `49` remaining harmful `Malayalam`/`Manglish` rows + `{len(ml_neither_flagged)}` flagged `Malayalam` `Neither` rows + `{dup_added}` `clean_text` duplicate-check rows).",
        "- **Confirmed issues:** Deterministic code/mapping/dedup issues (Jigsaw `toxic=0, obscene=1, insult=1` inconsistency, Dravidian `Group -> Severe` over-mapping, Hinglish zero-`Severe` rule, German missing `TIN/UNT`, v1/v2 schema drift, and `6` exact `clean_text` duplicate groups inside `test.csv`).",
        f"- **Suspected issues (NOT auto-changed):** Praise/neutral comments, movie criticism, and fan banter labeled harmful inside `dravidian_ml`; plus `{len(ml_neither_flagged)}` `Malayalam` `Not_offensive` rows containing explicit slur/profanity cues.",
        f"- **Quarantine verification:** {conflict_note} `preprocessing_report.json` confirms `0` train/val/test `dup_group_id` overlap, `4,263` language-mismatch rows quarantined, `1` placeholder row, and `4,579` same-severity duplicates removed.",
        "",
        "## 2. Review CSV Breakdown (`dataset_review_required.csv`)",
        "",
        "| Finding Type | Count | Meaning |",
        "| :--- | ---: | :--- |",
    ]
    for k, v in sorted(finding_counts.items()):
        meaning = {
            "confirmed_mapping_issue": "Deterministic bug or cross-dataset mismatch in preprocessing mapping rules",
            "confirmed_data_issue": "Deterministic exact clean_text duplicate inside test.csv",
            "suspected_label_error": "Heuristic/manual content flag requiring human annotation (NOT auto-changed)",
            "needs_review_policy": "Assigned needs_review by preprocessing pipeline awaiting finalized severity policy",
        }.get(k, "")
        rep_lines.append(f"| `{k}` | **{v:,}** | {meaning} |")

    rep_lines += [
        "",
        "| Review Category | Count |",
        "| :--- | ---: |",
    ]
    for k, v in sorted(category_counts.items(), key=lambda x: -x[1]):
        rep_lines.append(f"| `{k}` | {v:,} |")

    rep_lines += [
        "",
        "## 3. Class Distribution by Language & Source (`test.csv`, N = 33,745)",
        "",
        "### By Language",
        "",
        "| Language | `Neither` | `Low` | `Moderate` | `Severe` | Total | `needs_review` |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for lang in sorted(lang_sev.keys()):
        c = lang_sev[lang]
        tot = sum(c.values())
        nr_c = lang_conf[lang]["needs_review"]
        rep_lines.append(
            f"| **{lang}** | {c['Neither']:,} | {c['Low']:,} | {c['Moderate']:,} | {c['Severe']:,} | {tot:,} | {nr_c:,} |"
        )

    rep_lines += [
        "",
        "### By Original Source Dataset",
        "",
        "| Source Dataset | `Neither` | `Low` | `Moderate` | `Severe` | Total |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for src in sorted(src_sev.keys()):
        c = src_sev[src]
        rep_lines.append(
            f"| `{src}` | {c['Neither']:,} | {c['Low']:,} | {c['Moderate']:,} | {c['Severe']:,} | {sum(c.values()):,} |"
        )

    rep_lines += [
        "",
        "### Full Clean Corpus Reference (`preprocessing_report.json`, N = 224,953)",
        "",
        f"- Splits: `train={prep['split_counts']['train']:,}`, `val={prep['split_counts']['val']:,}`, `test={prep['split_counts']['test']:,}`",
        f"- Severity totals: `Neither={prep['severity_counts_clean']['Neither']:,}`, `Moderate={prep['severity_counts_clean']['Moderate']:,}`, `Low={prep['severity_counts_clean']['Low']:,}`, `Severe={prep['severity_counts_clean']['Severe']:,}`",
        f"- Malayalam full clean corpus: `10,796` total (`Neither=10,367`, `Low=154`, `Moderate=170`, `Severe=105`) — **96.0% `Neither`**.",
        f"- Hinglish full clean corpus: `7,368` total (`Neither=1,485`, `Low=1,952`, `Moderate=3,931`, **`Severe=0`**).",
        "",
        "## 4. Deep Audit: Malayalam, Manglish & Code-Mixed Malayalam (`N = 1,620` in `test.csv`)",
        "",
        "| Script Slice | `Neither` | `Low` | `Moderate` | `Severe` | Total | Harmful % |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for sl in sorted(ml_script_sev.keys()):
        c = ml_script_sev[sl]
        tot = sum(c.values())
        harm = tot - c["Neither"]
        rep_lines.append(
            f"| `{sl}` | {c['Neither']:,} | {c['Low']:,} | {c['Moderate']:,} | {c['Severe']:,} | {tot:,} | {100.0*harm/tot:.2f}% |"
        )

    rep_lines += [
        "",
        "### Representative Examples Requiring Human Annotation",
        "",
        "| Type | Original Label → Proposed | Script | Text Excerpt | Why Flagged |",
        "| :--- | :--- | :--- | :--- | :--- |",
        "| **Suspected FP (praise)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `malayalam_script_only` | മമ്മൂക്ക ഒരിക്കലും സിനിമ യിൽ അഭിനയിക്കുകയല്ല ജീവിക്കുകയാണ് | Praises actor; likely mislabeled harmful. |",
        "| **Suspected FP (neutral)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `malayalam_script_only` | പ്രതീക്ഷിച്ച പോലെ തന്നെ | Ordinary neutral phrase; no abuse. |",
        "| **Suspected over-label (movie review)** | `Offensive_Targeted_Insult_Group` → `Severe` | `latin_only_manglish` | Valip padam enn thonnunavar like adi | Ordinary movie criticism / \"like if you agree\". |",
        "| **Suspected over-label (movie review)** | `Offensive_Targeted_Insult_Group` → `Severe` | `malayalam_script_only` | ആരും കണ്ടേക്കരുതേ | Negative movie recommendation, not severe cyberbullying. |",
        "| **Suspected over-label (fan banter)** | `Offensive_Targeted_Insult_Group` → `Severe` | `latin_only_manglish` | aa dislike mikkathum mohan lal fans aayirikkum | Ordinary fan-club rivalry remark, no slurs/threats. |",
        "| **Suspected over-label (opinion)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `malayalam_script_only` | പൈസ തന്നു വെറുതെ കൊണ്ട് പോയി കാണിക്കാം എന്ന് പറഞ്ഞാലും.. ഞാൻ കാണാൻ പോകില്ല... | Ordinary personal preference against a movie. |",
        "| **True/suspected targeted abuse (missed by model)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `code_mixed_ml+latin` | ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla... | Explicit Malayalam insult in code-mixed script. |",
        "| **True/suspected abuse (missed by model)** | `Offensive_Untargetede` → `Low` | `malayalam_script_only` | ഡിസ്‌ലൈക്ക് അടിക്കുന്ന മൈരുകളോട് നാളെ 4 മണിക്ക് പൂറ് ബ്രദർ ഉണ്ട് | Explicit profanity in native Malayalam script. |",
        "| **Suspected FN in source label** | `Not_offensive` → `Neither` | `latin_only_manglish` | hindhukalk avan hanuman Muslimnu suleeman kristhinsnu sudappi | Communal slur cue labeled `Not_offensive`. |",
        "| **Suspected FN in source label** | `Not_offensive` → `Neither` | `latin_only_manglish` | Dislike adikkan vendi mathram vannirikunnavanmar orupad undalloo sahikanindavula kazhuverikalk | Insult cue (`kazhuverikalk`) labeled `Not_offensive`. |",
        "",
        "## 5. Additional Confirmed Data Quality Issue: `clean_text` Duplicates in `test.csv`",
        "",
        f"- Found **`{len(dup_clean_keys)}` exact `clean_text` duplicate groups** (`{sum(len(norm_clean_groups[k]) - 1 for k in dup_clean_keys)}` extra rows) inside `test.csv`.",
        "- Cause: [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py#L72-L82) hashes `raw_text` (`normalize_key`), so distinct raw strings (e.g., differing URLs/whitespace/unicode artifacts) that collapse to identical `clean_text` evade deduplication.",
        "- Sample duplicate `clean_text` groups:",
    ]
    for k in sorted(dup_clean_keys)[:6]:
        grp = norm_clean_groups[k]
        sevs = Counter(g["proposed_severity"] for g in grp)
        srcs = Counter(g["source_dataset"] for g in grp)
        rep_lines.append(f"  - `{len(grp)}x` | sources={dict(srcs)} | severities={dict(sevs)} | text=`{k[:80]}`")

    rep_lines += [
        "",
        "## 6. Recommended Pre-Retraining Action Plan",
        "",
        f"1. **Human-annotate Priority 1 first** (`P1_CRITICAL` + `P1_HIGH` in `dataset_review_required.csv`): covers **all 65** harmful Malayalam/Manglish rows, the `{len(ml_neither_flagged)}` flagged `Malayalam` `Neither` rows, and the `30` inconsistent Jigsaw rows (`toxic=0, obscene=1, insult=1`).",
        "2. **Fix deterministic mapping bugs in preprocessing v3** (without touching existing `test.csv` until v3 is versioned separately — see [label_mapping_analysis.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/label_mapping_analysis.md)).",
        "3. **Deduplicate on normalized `clean_text` in addition to `raw_text`** to prevent train/val/test leakage from normalization collisions.",
        "4. **Expand real Malayalam native-script & code-mixed harmful examples** (currently only `154 Low / 170 Moderate / 105 Severe` across all `10,796` clean Malayalam rows, with only `13` native-script harmful test rows).",
        "5. **Resolve the `63` quarantined conflict groups** (`conflicts_review.csv`) with human review before locking the final benchmark.",
        "6. **Use a fresh versioned dataset split (v3)** after human annotation; keep the current `test.csv` frozen as a historical baseline.",
        "",
    ]
    (OUT_DIR / "dataset_audit_report.md").write_text("\n".join(rep_lines), encoding="utf-8")

    print("=== DATASET QUALITY AUDIT COMPLETE ===")
    print("Output dir:", OUT_DIR)
    print("test.csv rows audited:", len(rows))
    print("needs_review rows:", sum(1 for r in rows if r["mapping_confidence"] == "needs_review"))
    print("dataset_review_required.csv rows:", len(review_records))
    print("Malayalam Neither with slur cue:", len(ml_neither_flagged))
    print("clean_text dup groups in test.csv:", len(dup_clean_keys))
    print("Finding types:", dict(finding_counts))
    print("Categories:", dict(category_counts))


if __name__ == "__main__":
    main()
