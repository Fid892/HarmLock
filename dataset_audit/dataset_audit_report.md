# HarmLock Dataset Quality Audit Report

> **Scope:** Read-only pre-retraining audit of HarmLock's untouched `test.csv` (`33,745` rows),
> full corpus statistics from `preprocessing_report.json` (`224,953` clean rows), quarantined
> `conflicts_review.csv`, and mapping logic in [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py).
> **No datasets, splits, labels, or checkpoints were modified. No model training occurred.**

## 1. Executive Summary

- **Rows audited in `test.csv`:** `33,745` (plus full corpus accounting of `234,008` raw → `224,953` clean rows).
- **`needs_review` rows in `test.csv`:** **`2,213`** (`6.56%` of `test.csv`), **100%** exported to [dataset_review_required.csv](file:///c:/Users/USER/HarmLock-git/dataset_audit/dataset_review_required.csv).
- **Total rows exported for human review:** **`2,289`** (all `2,213` `needs_review` + all `49` remaining harmful `Malayalam`/`Manglish` rows + `12` flagged `Malayalam` `Neither` rows + `15` `clean_text` duplicate-check rows).
- **Confirmed issues:** Deterministic code/mapping/dedup issues (Jigsaw `toxic=0, obscene=1, insult=1` inconsistency, Dravidian `Group -> Severe` over-mapping, Hinglish zero-`Severe` rule, German missing `TIN/UNT`, v1/v2 schema drift, and `6` exact `clean_text` duplicate groups inside `test.csv`).
- **Suspected issues (NOT auto-changed):** Praise/neutral comments, movie criticism, and fan banter labeled harmful inside `dravidian_ml`; plus `12` `Malayalam` `Not_offensive` rows containing explicit slur/profanity cues.
- **Quarantine verification:** `212` rows across `63` duplicate-conflict groups quarantined (`{'English': 85, 'Malayalam': 4, 'Tamil': 37, 'Kannada': 83, 'Hinglish': 3}`). `preprocessing_report.json` confirms `0` train/val/test `dup_group_id` overlap, `4,263` language-mismatch rows quarantined, `1` placeholder row, and `4,579` same-severity duplicates removed.

## 2. Review CSV Breakdown (`dataset_review_required.csv`)

| Finding Type | Count | Meaning |
| :--- | ---: | :--- |
| `confirmed_data_issue` | **15** | Deterministic exact clean_text duplicate inside test.csv |
| `confirmed_mapping_issue` | **538** | Deterministic bug or cross-dataset mismatch in preprocessing mapping rules |
| `needs_review_policy` | **1,675** | Assigned needs_review by preprocessing pipeline awaiting finalized severity policy |
| `suspected_label_error` | **61** | Heuristic/manual content flag requiring human annotation (NOT auto-changed) |

| Review Category | Count |
| :--- | ---: |
| `jigsaw_single_flag_needs_review` | 936 |
| `hinglish_identity_or_low_policy` | 739 |
| `dravidian_ta_group_mapped_severe` | 381 |
| `hasoc_de_missing_target_tier` | 62 |
| `dravidian_kn_group_mapped_severe` | 49 |
| `jigsaw_toxic0_obscene_insult_inconsistency` | 30 |
| `ml_individual_audit` | 23 |
| `ml_untargeted_audit` | 23 |
| `ml_group_mapped_severe` | 16 |
| `clean_text_duplicate_in_test` | 15 |
| `ml_neither_with_slur_cue` | 12 |
| `ml_suspected_false_positive_label` | 3 |

## 3. Class Distribution by Language & Source (`test.csv`, N = 33,745)

### By Language

| Language | `Neither` | `Low` | `Moderate` | `Severe` | Total | `needs_review` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **English** | 22,005 | 983 | 1,178 | 598 | 24,764 | 966 |
| **German** | 512 | 13 | 32 | 17 | 574 | 62 |
| **Hinglish** | 223 | 293 | 590 | 0 | 1,106 | 739 |
| **Kannada** | 503 | 49 | 73 | 49 | 674 | 49 |
| **Malayalam** | 1,555 | 23 | 26 | 16 | 1,620 | 16 |
| **Tamil** | 3,775 | 501 | 350 | 381 | 5,007 | 381 |

### By Original Source Dataset

| Source Dataset | `Neither` | `Low` | `Moderate` | `Severe` | Total |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `dravidian_kn` | 503 | 49 | 73 | 49 | 674 |
| `dravidian_ml` | 1,555 | 23 | 26 | 16 | 1,620 |
| `dravidian_ta` | 3,775 | 501 | 350 | 381 | 5,007 |
| `hasoc2019_de` | 512 | 13 | 32 | 17 | 574 |
| `hasoc2019_en` | 535 | 17 | 166 | 154 | 872 |
| `jigsaw_en` | 21,470 | 966 | 1,012 | 444 | 23,892 |
| `mc_hinglish_1_0` | 223 | 293 | 590 | 0 | 1,106 |

### Full Clean Corpus Reference (`preprocessing_report.json`, N = 224,953)

- Splits: `train=157,463`, `val=33,745`, `test=33,745`
- Severity totals: `Neither=190,479`, `Moderate=14,988`, `Low=12,412`, `Severe=7,074`
- Malayalam full clean corpus: `10,796` total (`Neither=10,367`, `Low=154`, `Moderate=170`, `Severe=105`) — **96.0% `Neither`**.
- Hinglish full clean corpus: `7,368` total (`Neither=1,485`, `Low=1,952`, `Moderate=3,931`, **`Severe=0`**).

## 4. Deep Audit: Malayalam, Manglish & Code-Mixed Malayalam (`N = 1,620` in `test.csv`)

| Script Slice | `Neither` | `Low` | `Moderate` | `Severe` | Total | Harmful % |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `code_mixed_ml+latin` | 271 | 2 | 4 | 3 | 280 | 3.21% |
| `latin_only_manglish` | 948 | 18 | 16 | 9 | 991 | 4.34% |
| `malayalam_script_only` | 336 | 3 | 6 | 4 | 349 | 3.72% |

### Representative Examples Requiring Human Annotation

| Type | Original Label → Proposed | Script | Text Excerpt | Why Flagged |
| :--- | :--- | :--- | :--- | :--- |
| **Suspected FP (praise)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `malayalam_script_only` | മമ്മൂക്ക ഒരിക്കലും സിനിമ യിൽ അഭിനയിക്കുകയല്ല ജീവിക്കുകയാണ് | Praises actor; likely mislabeled harmful. |
| **Suspected FP (neutral)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `malayalam_script_only` | പ്രതീക്ഷിച്ച പോലെ തന്നെ | Ordinary neutral phrase; no abuse. |
| **Suspected over-label (movie review)** | `Offensive_Targeted_Insult_Group` → `Severe` | `latin_only_manglish` | Valip padam enn thonnunavar like adi | Ordinary movie criticism / "like if you agree". |
| **Suspected over-label (movie review)** | `Offensive_Targeted_Insult_Group` → `Severe` | `malayalam_script_only` | ആരും കണ്ടേക്കരുതേ | Negative movie recommendation, not severe cyberbullying. |
| **Suspected over-label (fan banter)** | `Offensive_Targeted_Insult_Group` → `Severe` | `latin_only_manglish` | aa dislike mikkathum mohan lal fans aayirikkum | Ordinary fan-club rivalry remark, no slurs/threats. |
| **Suspected over-label (opinion)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `malayalam_script_only` | പൈസ തന്നു വെറുതെ കൊണ്ട് പോയി കാണിക്കാം എന്ന് പറഞ്ഞാലും.. ഞാൻ കാണാൻ പോകില്ല... | Ordinary personal preference against a movie. |
| **True/suspected targeted abuse (missed by model)** | `Offensive_Targeted_Insult_Individual` → `Moderate` | `code_mixed_ml+latin` | ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla... | Explicit Malayalam insult in code-mixed script. |
| **True/suspected abuse (missed by model)** | `Offensive_Untargetede` → `Low` | `malayalam_script_only` | ഡിസ്‌ലൈക്ക് അടിക്കുന്ന മൈരുകളോട് നാളെ 4 മണിക്ക് പൂറ് ബ്രദർ ഉണ്ട് | Explicit profanity in native Malayalam script. |
| **Suspected FN in source label** | `Not_offensive` → `Neither` | `latin_only_manglish` | hindhukalk avan hanuman Muslimnu suleeman kristhinsnu sudappi | Communal slur cue labeled `Not_offensive`. |
| **Suspected FN in source label** | `Not_offensive` → `Neither` | `latin_only_manglish` | Dislike adikkan vendi mathram vannirikunnavanmar orupad undalloo sahikanindavula kazhuverikalk | Insult cue (`kazhuverikalk`) labeled `Not_offensive`. |

## 5. Additional Confirmed Data Quality Issue: `clean_text` Duplicates in `test.csv`

- Found **`6` exact `clean_text` duplicate groups** (`9` extra rows) inside `test.csv`.
- Cause: [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py#L72-L82) hashes `raw_text` (`normalize_key`), so distinct raw strings (e.g., differing URLs/whitespace/unicode artifacts) that collapse to identical `clean_text` evade deduplication.
- Sample duplicate `clean_text` groups:
  - `4x` | sources={'hasoc2019_de': 2, 'jigsaw_en': 2} | severities={'Neither': 4} | text=`[url]`
  - `3x` | sources={'hasoc2019_de': 3} | severities={'Neither': 3} | text=`[user] [url]`
  - `2x` | sources={'hasoc2019_en': 2} | severities={'Severe': 1, 'Neither': 1} | text=`[user] boom like your fake attack on the japanese ship you incompetent tv watchi`
  - `2x` | sources={'hasoc2019_en': 2} | severities={'Neither': 2} | text=`[user] indians do not have any connection with the logic in any way. #dhonikeeps`
  - `2x` | sources={'hasoc2019_en': 2} | severities={'Neither': 2} | text=`icc turns down #bcci's request to allow [user] to continue wearing the army insi`
  - `2x` | sources={'hasoc2019_de': 2} | severities={'Neither': 2} | text=`sicherheit im netz: protonmail führt echtzeit-überwachungen durch [url] [url]`

## 6. Recommended Pre-Retraining Action Plan

1. **Human-annotate Priority 1 first** (`P1_CRITICAL` + `P1_HIGH` in `dataset_review_required.csv`): covers **all 65** harmful Malayalam/Manglish rows, the `12` flagged `Malayalam` `Neither` rows, and the `30` inconsistent Jigsaw rows (`toxic=0, obscene=1, insult=1`).
2. **Fix deterministic mapping bugs in preprocessing v3** (without touching existing `test.csv` until v3 is versioned separately — see [label_mapping_analysis.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/label_mapping_analysis.md)).
3. **Deduplicate on normalized `clean_text` in addition to `raw_text`** to prevent train/val/test leakage from normalization collisions.
4. **Expand real Malayalam native-script & code-mixed harmful examples** (currently only `154 Low / 170 Moderate / 105 Severe` across all `10,796` clean Malayalam rows, with only `13` native-script harmful test rows).
5. **Resolve the `63` quarantined conflict groups** (`conflicts_review.csv`) with human review before locking the final benchmark.
6. **Use a fresh versioned dataset split (v3)** after human annotation; keep the current `test.csv` frozen as a historical baseline.
