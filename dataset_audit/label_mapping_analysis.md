# HarmLock Label Mapping Analysis

> **Read-only audit** of [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py) (lines 94–149)
> and the actual mapping produced in Google Drive `HarmLock_ML/datasets/processed/test.csv` (`33,745` rows).
> No datasets, labels, or checkpoints were modified.

## 1. Confirmed Mapping Problems (Deterministic Code/Schema Facts)

| ID | Source | Location | Confirmed Issue | Affected `test.csv` Rows | Impact |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **M1** | `jigsaw_en` | `map_jigsaw_severity` (L94–L101) | `toxic=0, obscene=1, insult=1` falls through to `Low` (`needs_review`), whereas `toxic=1` + either `obscene=1` or `insult=1` maps to `Moderate`. | **30** | Asymmetric severity mapping based only on the `toxic` bit. |
| **M2** | `dravidian_ml` / `dravidian_ta` / `dravidian_kn` | `map_dravidian_severity` (L140–L149) | `Offensive_Targeted_Insult_Group` maps to **`Severe`** (`needs_review`), despite DravidianCodeMix containing YouTube movie-trailer fan-club banter and criticism rather than violent threats. | **446** (`ta`: 381, `kn`: 49, `ml`: 16) | Severe class inflation & high false-positive noise on movie comments. |
| **M3** | `hasoc2019_de` | `map_hasoc_de_severity` (L116–L125) | German HASOC 2019 has **no `task_3` (`TIN`/`UNT`)** column; untargeted `HOF\|HATE` maps to `Severe` while English `HOF\|HATE\|UNT` maps to `Moderate`. | **62** (`100%` of harmful DE) | Cross-language severity inconsistency. |
| **M4** | `mc_hinglish_1_0` | `map_hinglish_severity` (L128–L137) | **No rule maps any Hinglish label to `Severe`**. Identity-targeted categories (`religion`, `gender`, `age`) map to `Moderate` (`needs_review`) while Jigsaw `identity_hate` maps to `Severe`. | **446** identity rows (`0` Severe total) | Structural zero-Severe class gap for Hinglish; inconsistent hate-speech severity. |
| **M5** | `dravidian_*` | Source dataset schema | Label typo `Offensive_Untargetede` carried verbatim; `dravidian_ml` has `0` rows of `Offensive_Targeted_Insult_Other` (`ta`: 60, `kn`: 19). | **494** (`ta`: 441, `kn`: 30, `ml`: 23) | Fragile exact-string matching; inconsistent subtype availability. |
| **M6** | Pipeline schema | `preprocess_datasets.py` v2 vs Drive `test.csv` | Local `preprocess_datasets.py` writes `severity`/`review_status`, whereas Drive `test.csv` uses `proposed_severity`/`mapping_confidence`. | All `33,745` rows | Version drift between preprocessing code and deployed split CSV. |

## 2. Rule-by-Rule Mapping Table (Observed in `test.csv`)

| Source | Language | Original Label | Mapped `proposed_severity` | `mapping_confidence` | `test.csv` Count |
| :--- | :--- | :--- | :--- | :--- | ---: |
| `dravidian_kn` | Kannada | `Not_offensive` | **Neither** | `high` | 503 |
| `dravidian_kn` | Kannada | `Offensive_Targeted_Insult_Individual` | **Moderate** | `medium` | 73 |
| `dravidian_kn` | Kannada | `Offensive_Targeted_Insult_Group` | **Severe** | `needs_review` | 49 |
| `dravidian_kn` | Kannada | `Offensive_Untargetede` | **Low** | `medium` | 30 |
| `dravidian_kn` | Kannada | `Offensive_Targeted_Insult_Other` | **Low** | `medium` | 19 |
| `dravidian_ml` | Malayalam | `Not_offensive` | **Neither** | `high` | 1,555 |
| `dravidian_ml` | Malayalam | `Offensive_Targeted_Insult_Individual` | **Moderate** | `medium` | 26 |
| `dravidian_ml` | Malayalam | `Offensive_Untargetede` | **Low** | `medium` | 23 |
| `dravidian_ml` | Malayalam | `Offensive_Targeted_Insult_Group` | **Severe** | `needs_review` | 16 |
| `dravidian_ta` | Tamil | `Not_offensive` | **Neither** | `high` | 3,775 |
| `dravidian_ta` | Tamil | `Offensive_Untargetede` | **Low** | `medium` | 441 |
| `dravidian_ta` | Tamil | `Offensive_Targeted_Insult_Group` | **Severe** | `needs_review` | 381 |
| `dravidian_ta` | Tamil | `Offensive_Targeted_Insult_Individual` | **Moderate** | `medium` | 350 |
| `dravidian_ta` | Tamil | `Offensive_Targeted_Insult_Other` | **Low** | `medium` | 60 |
| `hasoc2019_de` | German | `NOT\|NONE` | **Neither** | `high` | 512 |
| `hasoc2019_de` | German | `HOF\|OFFN` | **Moderate** | `needs_review` | 32 |
| `hasoc2019_de` | German | `HOF\|HATE` | **Severe** | `needs_review` | 17 |
| `hasoc2019_de` | German | `HOF\|PRFN` | **Low** | `needs_review` | 13 |
| `hasoc2019_en` | English | `NOT\|NONE\|NONE` | **Neither** | `high` | 535 |
| `hasoc2019_en` | English | `HOF\|HATE\|TIN` | **Severe** | `medium` | 154 |
| `hasoc2019_en` | English | `HOF\|PRFN\|TIN` | **Moderate** | `medium` | 88 |
| `hasoc2019_en` | English | `HOF\|OFFN\|TIN` | **Moderate** | `medium` | 63 |
| `hasoc2019_en` | English | `HOF\|HATE\|UNT` | **Moderate** | `medium` | 15 |
| `hasoc2019_en` | English | `HOF\|PRFN\|UNT` | **Low** | `medium` | 12 |
| `hasoc2019_en` | English | `HOF\|OFFN\|UNT` | **Low** | `medium` | 5 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":0,"threat":0,"insult":0,"identity_hate":0}` | **Neither** | `high` | 21,470 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":0,"threat":0,"insult":0,"identity_hate":0}` | **Low** | `needs_review` | 852 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":0,"insult":1,"identity_hate":0}` | **Moderate** | `medium` | 588 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":0,"insult":0,"identity_hate":0}` | **Moderate** | `medium` | 236 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":0,"threat":0,"insult":1,"identity_hate":0}` | **Moderate** | `medium` | 188 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":1,"threat":0,"insult":1,"identity_hate":0}` | **Severe** | `medium_high` | 163 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":0,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 80 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":1,"threat":0,"insult":0,"identity_hate":0}` | **Low** | `needs_review` | 46 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":1,"threat":0,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 42 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":0,"threat":0,"insult":1,"identity_hate":0}` | **Low** | `needs_review` | 38 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":0,"threat":0,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 31 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":1,"threat":0,"insult":1,"identity_hate":0}` | **Low** | `needs_review` | 30 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":0,"threat":0,"insult":0,"identity_hate":1}` | **Severe** | `medium_high` | 24 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":1,"threat":0,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 22 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":1,"insult":1,"identity_hate":0}` | **Severe** | `medium_high` | 16 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":0,"threat":1,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 13 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":1,"threat":1,"insult":1,"identity_hate":0}` | **Severe** | `medium_high` | 10 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":1,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 8 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":0,"threat":0,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 8 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":0,"threat":0,"insult":0,"identity_hate":1}` | **Severe** | `medium_high` | 5 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":1,"threat":1,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 5 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":0,"insult":0,"identity_hate":1}` | **Severe** | `medium_high` | 4 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":0,"threat":1,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 3 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":0,"threat":1,"insult":1,"identity_hate":0}` | **Severe** | `medium_high` | 3 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":1,"threat":0,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 2 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":1,"threat":1,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 1 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":0,"threat":1,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 1 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":1,"obscene":0,"threat":0,"insult":1,"identity_hate":0}` | **Severe** | `medium_high` | 1 |
| `jigsaw_en` | English | `{"toxic":0,"severe_toxic":0,"obscene":0,"threat":0,"insult":1,"identity_hate":1}` | **Severe** | `medium_high` | 1 |
| `jigsaw_en` | English | `{"toxic":1,"severe_toxic":0,"obscene":1,"threat":1,"insult":0,"identity_hate":0}` | **Severe** | `medium_high` | 1 |
| `mc_hinglish_1_0` | Hinglish | `not_cyberbullying` | **Neither** | `high` | 223 |
| `mc_hinglish_1_0` | Hinglish | `mockery` | **Low** | `needs_review` | 154 |
| `mc_hinglish_1_0` | Hinglish | `gender` | **Moderate** | `needs_review` | 153 |
| `mc_hinglish_1_0` | Hinglish | `religion` | **Moderate** | `needs_review` | 147 |
| `mc_hinglish_1_0` | Hinglish | `age` | **Moderate** | `needs_review` | 146 |
| `mc_hinglish_1_0` | Hinglish | `abusive` | **Moderate** | `medium` | 144 |
| `mc_hinglish_1_0` | Hinglish | `offensive` | **Low** | `needs_review` | 139 |

## 3. Recommended v3 Severity Mapping Guidelines (For Human Annotation Sign-Off)

> Do **not** apply automatically until human annotators validate samples per language.

- **`Neither`**: Benign, praise, neutral factual comments, ordinary disagreement, or non-abusive movie criticism without insults/slurs/harassment.
- **`Low`**: Mild profanity, untargeted rants, light mockery, or crude slang not aimed at a specific person/protected group with harassment intent.
- **`Moderate`**: Targeted personal insults, sustained harassment, fan-club abusive insults, or derogatory name-calling without credible threats, severe dehumanization, or doxxing.
- **`Severe`**: Credible threats of violence/harm, self-harm encouragement, extreme dehumanizing hate speech targeting protected groups, sexual harassment/assault threats, or doxxing.

Specific rule updates to consider **after** annotation pilot:
1. **Jigsaw (`map_jigsaw_severity`)**: Treat `(obscene=1 and insult=1)` consistently with `Moderate` regardless of `toxic=0`; split `identity_hate` vs `threat`/`severe_toxic` during annotation audit.
2. **Dravidian (`map_dravidian_severity`)**: Do **not** auto-promote `Offensive_Targeted_Insult_Group` to `Severe`; require human annotation (defaulting to `Moderate` only for verified targeted group harassment, `Neither`/`Low` for movie-criticism/fan-banter).
3. **Dravidian Malayalam (`Offensive_Targeted_Insult_Individual`)**: Reclassify confidence from `medium` to `needs_review` — manual inspection confirmed praise/neutral rows inside this bucket.
4. **Hinglish (`map_hinglish_severity`)**: Manually audit a sample of `religion`, `gender`, and `age` rows to identify severe hate/threats so Hinglish is not structurally capped at `Moderate`.
5. **German (`map_hasoc_de_severity`)**: Annotate target scope (`TIN`/`UNT`) or treat `HOF|HATE` conservatively until German harmful recall/labels are audited.
