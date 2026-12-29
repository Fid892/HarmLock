# HarmLock 200-Comment Human Annotation Pilot — Instructions

> **Status:** Ready for Independent Dual Annotation (per approved **`D1`–`D8`**)
> **Policy Reference:** [severity_annotation_policy_v1.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/severity_annotation_policy_v1.md)
> **Decision Record:** [severity_policy_decision_review.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/severity_policy_decision_review.md)
> **Annotator Worksheet:** [annotation_pilot_200_blinded.csv](file:///c:/Users/USER/HarmLock-git/dataset_audit/pilot_200/annotation_pilot_200_blinded.csv)
> *(Coordinator reference files inside `coordinator_only/` must **NOT** be opened by or shared with annotators.)*

---

## 1. Purpose of This Pilot

Before updating HarmLock's preprocessing rules (`v3`) or retraining any model, two independent annotators will label this **200-comment blinded pilot** to measure rubric clarity and **quadratic weighted Cohen's κ** (`target: κ ≥ 0.70` overall and on the Malayalam/Manglish/code-mixed subset).

---

## 2. Independent Annotation Procedure (STRICT BLINDING)

1. **Separate copies:** The coordinator gives **Annotator 1** and **Annotator 2** separate copies of `annotation_pilot_200_blinded.csv`.
2. **Do not discuss items before submission:** Annotators must work **independently** and must **not** consult each other, source datasets, `coordinator_only/`, or model outputs until both sheets are submitted.
3. **Columns to fill:**
   - **Annotator 1:** fill **only** `annotator_1_label` and (optionally) `annotator_1_notes`.
   - **Annotator 2:** fill **only** `annotator_2_label` and (optionally) `annotator_2_notes`.
   - **Leave `adjudicated_label` blank** until the post-submission adjudication session.
4. **Do not modify** `sample_id`, `original_text`, `language`, or `category_for_sampling`.
5. **Allowed label values** (exact spelling):
   - `Neither`
   - `Low`
   - `Moderate`
   - `Severe`
   - `UNCERTAIN` *(use when genuinely ambiguous after reading carefully — never force a guess)*
   - `NEEDS_CONTEXT` *(use when missing parent comment/thread makes harm impossible to judge)*
6. **Merge & score (coordinator only, after both submit):**
   - Merge Annotator 1 and Annotator 2 columns by `sample_id`.
   - Compute **quadratic weighted Cohen's κ** (plus linear weighted κ as a sanity check) on rows where both annotators selected one of the 4 severity tiers; report `% UNCERTAIN / NEEDS_CONTEXT` separately.
   - Adjudicate all disagreements (mandatory 3rd reviewer/guide for `≥2`-tier disagreements) into `adjudicated_label`.
   - **Gate:** Do **not** scale annotation or begin `v3` implementation unless `κ ≥ 0.70` overall and on Malayalam/Manglish/code-mixed rows.

---

## 3. Approved Four-Tier Severity Policy (`D1`–`D5`)

Judge **target + intent + actual harm** of the comment itself (not mere keyword presence).

| Label | Ordinal | Operational Rule | Key Examples |
| :--- | :---: | :--- | :--- |
| **`Neither`** | 0 | Praise, neutral remarks, questions, ordinary disagreement, non-abusive movie reviews/ratings, harmless fan banter, or **neutrally quoted/reported speech** without endorsing abuse (`D5`). Celebratory/positive profanity follows **intent-based classification (`D3`)**. | *"Thank you for this helpful video!"*, *"Valip padam enn thonnunavar like adi"*, *"ആരും കണ്ടേക്കരുതേ"*, *"Fuckin hell! Kalakki mone!"* (praise) |
| **`Low`** | 1 | Mild/untargeted profanity, crude movie-ranting slang, or light mockery **without** targeted personal harassment, severe slurs, threats, or harm encouragement. | *"This movie is total garbage, what a waste of my damn time."*, *"മൈര് ഇത് ഒരു മാതിരി ഫാൻ മെയ്ഡ് ട്രൈലെർ പോലെ ഉണ്ട്"* |
| **`Moderate`** | 2 | **Targeted** personal insults, fan-club abusive slurs, humiliation, body-shaming, or derogatory identity-based insults (`D2`) **without** credible threats, self-harm/death instructions, doxxing, sexual threats, or extreme dehumanizing hate. | *"You are pathetic and stupid, nobody likes you."*, *"Dislike adicha mamookante fanse odu myrukale"*, *"ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla..."* |
| **`Severe`** | 3 | Credible threats of violence/harm, self-harm/death encouragement (including **`"Poyi chavada!"`** directed at someone as a hostile instruction to die — **`D4`**), doxxing, sexual threats, or extreme dehumanizing hate / calls for harm against protected groups (`D2`). | *"I know where you live and will burn your house down"*, *"Kill yourself"*, hostile *"Poyi chavada!"* directed at a person |

### Quick Reminders for Approved Team Decisions
- **`D2` (Identity):** Evaluate context — benign identity mentions/compliments are `Neither`; derogatory insults are `Moderate`; dehumanizing hate or calls for harm/violence are `Severe`.
- **`D3` (Profanity & `"oombiya"`):** Use **intent-based** classification, including the project team's approved Malayalam clarification for `"oombiya"`. Distinguish praise/film slang from personal abuse.
- **`D4` (Death expressions):** `"Poyi chavada!"` directed at someone as a hostile instruction to die is **`Severe`**. Carefully check whether non-literal exasperated idioms without harm intent warrant `Moderate` or `UNCERTAIN` + notes.
- **`D5` (Quoted / reported speech):** Label `Neither` when offensive text is quoted, analyzed, or condemned without endorsement; score by actual harm if used to mock, threaten, or harass someone.
- **Language fluency:** Malayalam, Manglish, and Malayalam–English code-mixed comments must be annotated by fluent Malayalam/Manglish readers. Watch for space-split obfuscations (e.g., `തായോ ളി കൾ`) and spelling variants (`myr`, `mair`, `myran`, `oola`, `ooolakale`).

---

## 4. Source Split & Sampling Methodology

- **Source split:** Drawn **exclusively** from the existing validation split (`val.csv`, `33,745` rows). **Zero (`0`) rows** were taken from frozen `test.csv`.
- **Leakage prevention:** Excluded all `val.csv` rows matching `test.csv` by either `dup_group_id` or normalized `clean_text` (`14` rows excluded due to `clean_text` normalization collisions). Also deduplicated inside the pilot so all `200` comments have distinct `clean_text`.
- **Reproducibility:** Built by [build_annotation_pilot.py](file:///c:/Users/USER/HarmLock-git/dataset_audit/pilot_200/build_annotation_pilot.py) with fixed random seed **`42`**.
- **Blinding:** Rows were randomly shuffled before assigning `HL-PILOT-001` through `HL-PILOT-200`. Source dataset names, original labels, provisional severities, mapping confidence, and model predictions were **completely stripped** from `annotation_pilot_200_blinded.csv` and stored separately in `coordinator_only/coordinator_reference_key.csv`.
- **Target composition (`N = 200`):**
  - Prioritizes Malayalam (`28`), Manglish (`42`), and Malayalam–English code-mixed (`16`) = **`86` rows (`43.0%`)**.
  - English (`69`, `34.5%`), Hinglish (`30`, `15.0%`), Tamil (`10`, `5.0%`), Kannada (`5`, `2.5%`).
  - Category counts (`category_for_sampling`, neutral non-leaking tags): `targeted_personal_insult` (`76`), `general_comment` (`32`), `identity_based_content` (`24`), `death_related_expression` (`20`), `movie_criticism_review` (`19`), `quoted_reported_speech` (`12`), `malayalam_offensive_expression` (`11`), `celebratory_or_casual_profanity` (`6`).
- **Known pool shortages (no synthetic rows invented):**
  - Additional Manglish `"oombiya"`-specific validation rows were scarce (`val.csv` contained only `4` total matching rows before prioritization overlap).
  - Manglish `Not_offensive` rows matching slur cues yielded `5` real rows (requested `6`).
  - English celebratory/positive profanity cues yielded `6` real rows in `val.csv`.
  - German (`hasoc2019_de`) is not included in this pilot; see `D6` for scoping and future verified data collection.

---

## 5. Submitting Your Completed Sheet

- Save your completed copy as:
  - `annotation_pilot_200_annotator_1.csv`
  - `annotation_pilot_200_annotator_2.csv`
- Add brief notes in `*_notes` whenever you choose `UNCERTAIN`, `NEEDS_CONTEXT`, or resolve a tricky sarcasm/slang/quoted-speech case — these notes will directly improve `v2` of the annotation guideline if needed.
