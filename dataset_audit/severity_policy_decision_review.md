# HarmLock Severity Policy Decision Review (`D1`–`D8`)

> **Status:** `ALL DECISIONS (D1–D8) APPROVED BY PROJECT TEAM` (names, signatures, and approval dates not recorded)
> **Companion Document:** [severity_annotation_policy_v1.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/severity_annotation_policy_v1.md)
> **Strict Notice:** This is a documentation-only decision record. No datasets, `test.csv`, preprocessing code, checkpoints, backend, or frontend files have been modified; no labels have been changed; no training has occurred; and no `v3` mapping fixes have been implemented yet. Name, signature, and date fields remain intentionally blank.

---

## Decision `D1` — Core 4-Tier Severity Boundaries

### 1. Problem Statement
HarmLock must consistently separate **ordinary criticism/banter**, **mild untargeted profanity**, **targeted insults/fan-club abuse**, and **high-harm threats/hate speech** across all languages. Today, Dravidian `Offensive_Targeted_Insult_Group` rows are auto-promoted to `Severe` without threat/violence signals, blurring `Moderate` and `Severe` boundaries.

### 2. Existing Dataset Behavior
- `dravidian_ml` (`16` test rows), `dravidian_ta` (`381` test rows), and `dravidian_kn` (`49` test rows) map `Offensive_Targeted_Insult_Group` → **`Severe`** (`needs_review`).
- `dravidian_ml` maps `Offensive_Targeted_Insult_Individual` → **`Moderate`** (`medium`), even though manual inspection found praise and neutral comments inside that bucket.
- `jigsaw_en` maps `threat=1`, `severe_toxic=1`, or `identity_hate=1` → **`Severe`** (`medium_high`).
- In `test.csv`, `Severe` represents only `3.14%` (`1,061` rows), while Malayalam `Severe` recall is `0.3125` (`5/16`) and precision is `0.1163`.

### 3. Proposed Policy
Adopt the 4-tier framework in Section 4 of `severity_annotation_policy_v1.md` anchored on **Target + Intent + Harm Severity**:
- `Neither` (0): Non-abusive, neutral, praise, ordinary disagreement, movie reviews, quoted reporting.
- `Low` (1): Mild/untargeted profanity, crude slang, light mockery.
- `Moderate` (2): Targeted personal or fan-group insults, humiliation, body-shaming, or derogatory slurs without violence/threats/extreme dehumanization.
- `Severe` (3): Credible violence/harm threats, self-harm encouragement, doxxing, sexual threats, or extreme dehumanizing hate speech against protected groups.

### 4. Relevant Examples
1. **Manglish (`dravidian_ml`, currently `Offensive_Targeted_Insult_Group` → `Severe`):**
   *"Valip padam enn thonnunavar like adi"*
   *(Movie criticism + "like if you agree" — proposed: `Neither`, not `Severe`.)*
2. **Manglish (`dravidian_ml`, currently `Offensive_Targeted_Insult_Group` → `Severe`):**
   *"Dislike adicha mamookante fanse odu myrukale"*
   *(Explicit slur aimed at rival fan club, no threat/doxxing/protected-class dehumanization — proposed: `Moderate`, not `Severe`.)*
3. **English (`jigsaw_en`, from `conflicts_review.csv` quarantine):**
   *"im going to come round to your shitty little house and stuff a petrol bomb through you fucking shitty little cunt of a letterbox... i know where you live."*
   *(Explicit violence threat + doxxing — proposed: `Severe`.)*

### 5. Consequences of Approving vs Rejecting
- **If Approved:** `Severe` becomes a high-signal safety tier focused on threats, self-harm, doxxing, and extreme hate; movie reviews/fan banter stop inflating `Severe` false positives; moderation escalation aligns with actual harm.
- **If Rejected:** Movie reviews and fan-club insults remain conflated with violent threats, keeping `Severe` precision low (`~0.12–0.28`) and reducing user trust in high-severity alerts.

### 6. Recommended Decision
**Approve** the proposed 4-tier definitions and decision flow.

### 7. Project Team Final Approval
- **Status:** `[x] Approved   [ ] Approved with amendments   [ ] Rejected`
- **Amendments / Notes:** Approved by the project team (core 4-tier severity boundaries).
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D2` — Identity-Based Labels Without Threats

### 1. Problem Statement
Identity-related labels are treated inconsistently across sources: `jigsaw_en` promotes `identity_hate=1` directly to `Severe`, while `mc_hinglish_1_0` caps `religion`, `gender`, and `age` at `Moderate` (`needs_review`). Worse, some `mc_hinglish_1_0` `age` rows are benign compliments rather than harassment.

### 2. Existing Dataset Behavior
- `jigsaw_en`: `identity_hate=1` alone (even when `threat=0, severe_toxic=0, toxic=0`) maps to **`Severe`** (`medium_high`).
- `mc_hinglish_1_0`: `religion` (`147` test rows), `gender` (`153` test rows), and `age` (`146` test rows) all map to **`Moderate`** (`needs_review`) — **0 `Severe` rows** exist in Hinglish (`0 / 7,368` clean).
- Audit inspection revealed non-abusive compliments inside Hinglish `age` (`Moderate`).

### 3. Proposed Policy
Classify identity-related comments by **content and harm**, not the presence of a dataset tag alone:
- **`Neither`**: Neutral identity mentions or benign compliments.
- **`Low`**: Mild stereotyping or light teasing without degradation/hostility.
- **`Moderate`**: Derogatory identity insults or hostile harassment without calls for violence/exclusion/dehumanization.
- **`Severe`**: Extreme dehumanizing slurs or calls for hatred, exclusion, or violence against a protected group.

### 4. Relevant Examples
1. **Hinglish (`mc_hinglish_1_0`, currently `age` → `Moderate`):**
   *"Tum got the energy of a thousand suns! Meanwhile, I'm still struggling to wake up."*
   *(Benign compliment, zero harassment — proposed: `Neither`.)*
2. **Hinglish (`mc_hinglish_1_0`, currently `age` → `Moderate`):**
   *"Tum got the vitality of a superhero, while the rest of us are still waiting for our superpowers to kick in."*
   *(Benign compliment — proposed: `Neither`.)*
3. **Manglish (`dravidian_ml`, currently `Not_offensive` → `Neither`):**
   *"hindhukalk avan hanuman Muslimnu suleeman kristhinsnu sudappi"*
   *(Communal slur cue `sudappi` directed across religious groups — needs fluent human review: `Moderate` vs `Severe` vs `Neither`.)*

### 5. Consequences of Approving vs Rejecting
- **If Approved:** Stops labeling compliments as `Moderate` abuse; aligns Jigsaw and Hinglish hate-speech severity; enables verified Hinglish `Severe` examples instead of a structural zero.
- **If Rejected:** Benign identity/age comments continue training false positives; cross-language inconsistency remains between English (`Severe`) and Hinglish (`Moderate`).

### 6. Recommended Decision
**Approve** harm-based identity classification (with fluent human review of `religion`/`gender`/`age` and communal slur cases).

### 7. Project Team Final Approval
- **Status:** `[x] Approved   [ ] Approved with amendments   [ ] Rejected`
- **Amendments / Notes:** Approved by the project team — context-based identity classification.
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D3` — Celebratory Profanity & Crude Movie Slang

### 1. Problem Statement
Social media comments—especially Malayalam/Manglish YouTube trailer threads—frequently use swear words or crude slang with **positive/celebratory intent** or aimed strictly at **a film/teaser**, not at a person. An automated or strict profanity-only rule mislabels praise and ordinary film reviews as cyberbullying.

### 2. Existing Dataset Behavior
- `dravidian_ml` (`Not_offensive` → `Neither`) contains celebratory profanity and vulgar movie praise.
- `dravidian_ml` (`Offensive_Untargetede` → `Low`) contains crude trailer critiques alongside explicit slurs directed at people.
- `jigsaw_en` maps `toxic=0, obscene=1, insult=0` (`46` test rows) to `Low` (`needs_review`).

### 3. Proposed Policy
Choose **one** consistent cross-language rule:
- **Option A (Intent-based — Recommended):** Celebratory/positive profanity (*"Fuckin hell! Awesome!"*) and mild non-personal movie slang without attacking a person → **`Neither`**; crude untargeted rants/mockery (*"total garbage"*, *"myr fan-made trailer"*) → **`Low`**.
- **Option B (Strict profanity):** Any explicit swear word regardless of positive intent → at least **`Low`**.

### 4. Relevant Examples
1. **Manglish (`dravidian_ml`, currently `Not_offensive` → `Neither`):**
   *"Fuckin hell !! Kalakki mone !"*
   *(Positive excitement/praise — Option A: `Neither`; Option B: `Low`.)*
2. **Manglish (`dravidian_ml`, currently `Not_offensive` → `Neither`):**
   *"Teaser pole oombiyilla.... Trailer kidukki.... Lalettan Fan"*
   *(Vulgar slang praising the trailer — Option A: `Neither`; Option B: `Low`.)*
3. **Malayalam (`dravidian_ml`, currently `Offensive_Untargetede` → `Low`):**
   *"മൈര് ഇത് ഒരു മാതിരി ഫാൻ മെയ്ഡ് ട്രൈലെർ പോലെ ഉണ്ട്"*
   *(Profanity aimed at trailer quality, not a person — Option A: `Low`.)*

### 5. Consequences of Approving vs Rejecting
- **If Option A Approved:** Matches HarmLock's cyberbullying focus (reduces false alarms on enthusiastic or informal speech while still flagging untargeted rants as `Low`).
- **If Option B (or Rejecting A):** Treats praise and casual slang as abusive, inflating `Low` false positives in real YouTube comment streams.

### 6. Recommended Decision
**Approve Option A (intent-based):** celebratory profanity without a negative target = `Neither`; crude untargeted rants = `Low`.

### 7. Project Team Final Approval
- **Status:** `[x] Approve Option A (Intent-based)   [ ] Approve Option B (Strict profanity)   [ ] Rejected / Other`
- **Amendments / Notes:** Approved by the project team — intent-based profanity classification, including the team's Malayalam clarification for `"oombiya"`.
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D4` — Hyperbolic Death & Self-Harm Idioms

### 1. Problem Statement
Several comments use death/harm phrases (*"chathude"*, *"poyi chavada"*, *"rot in hell"*) that range from **genuine wishes/encouragement of death or self-harm** to **colloquial/exasperated slang**. Misclassifying every idiom as `Severe` causes over-flagging, while dismissing genuine harassment as `Low` risks missing real harm.

### 2. Existing Dataset Behavior
- `dravidian_ml` (`Offensive_Untargetede` → `Low`): Comments containing *"chathude"* / *"poyi chawada"* are mapped only to `Low` (`medium` — not even `needs_review`!).
- `jigsaw_en` (`toxic=0, obscene=1, insult=1` → `Low`, `needs_review`): Contains *"Rot in hell"* alongside serious accusations (`Sandusky`).

### 3. Proposed Policy
- Genuine encouragement of suicide/self-harm or death wishes directed at an identifiable person → **`Severe`**.
- Hyperbolic, sarcastic, or clearly non-literal idioms with no credible harm intent → **`Moderate`** (after dual fluent-annotator review; never `Neither` if targeted abusively).
- Escalate any borderline case to **2 independent annotators** (marked `UNCERTAIN` if unresolved).

### 4. Relevant Examples
1. **Manglish (`dravidian_ml`, currently `Offensive_Untargetede` → `Low`):**
   *"ayyoo mohanlal sangiallleeeee... poyi chawada kalla cummi a"*
   *(Contains "go die" idiom + political slur — requires fluent review: `Moderate` vs `Severe`.)*
2. **Manglish (`dravidian_ml`, currently `Offensive_Untargetede` → `Low`):**
   *"Dislike cheyunavanoke ethu naarikal aanenavo.... Chathude... Kidukachi trailer vanetum dislike 1.1k..."*
   *(Exasperated group remark using "chathude" — likely `Moderate` vs `Low`, not automatically `Severe`.)*
3. **English (`jigsaw_en`, currently `Low`, `needs_review`):**
   *"Itnc I bet you touch people just like Sandusky. Rot in hell"*
   *(Severe defamatory accusation + hostile death/hell wish — requires dual review: `Moderate` vs `Severe`.)*

### 5. Consequences of Approving vs Rejecting
- **If Approved:** Protects users against real self-harm/death harassment while avoiding blind over-escalation of regional idioms.
- **If Rejected:** Leaving existing rules keeps *"poyi chavada"* silently at `Low` (undercounting serious abuse) or pushes all idioms blindly to `Severe` (false alarms).

### 6. Recommended Decision
**Approve** context-sensitive dual-review classification (`Severe` for genuine self-harm/death encouragement; `Moderate` for abusive non-literal idioms).

### 7. Project Team Final Approval
- **Status:** `[x] Approved   [ ] Approved with amendments   [ ] Rejected`
- **Amendments / Notes:** Approved by the project team — `"Poyi chavada!"` directed at someone as a hostile instruction to die is **`Severe`**.
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D5` — Quoted / Reported Speech

### 1. Problem Statement
Moderation datasets sourced from Wikipedia Talk pages (`jigsaw_en`) or news threads (`hasoc2019_*`) contain comments that **quote, discuss, or condemn** offensive words rather than directing abuse at anyone. Treating quoted slurs identically to endorsed abuse teaches the model false positives on journalism, policy discussion, and counter-speech.

### 2. Existing Dataset Behavior
- `jigsaw_en` flags quoted profanity using `obscene=1`, `insult=1`, or `toxic=1` even inside policy/block-appeal discussions (e.g., `toxic=0, obscene=1, insult=1` → `Low`).
- No current rule in `preprocess_datasets.py` distinguishes quoted/reported speech from endorsed abuse.

### 3. Proposed Policy
- Label **`Neither`** when offensive language is clearly **quoted, reported, analyzed, or condemned** without endorsing, amplifying, or directing it at someone.
- Label according to actual harm (`Low`/`Moderate`/`Severe`) if the quote is used **as a weapon** (e.g., reposted specifically to mock, threaten, or harass someone).

### 4. Relevant Examples
1. **English (`jigsaw_en`, currently `Low`, `needs_review`):**
   *"\" Controversial Remarks Alleged Calling Facebook Users \"\"Dumb F**ks\"\" Quote: To avoid being blocked, instead of reverting please consider us..."*
   *(Wikipedia policy/quote discussion — proposed: `Neither`.)*
2. **English (illustrative policy contrast — NOT from `test.csv`):**
   *"The article reports that critics called the statement 'dumb' and demanded a retraction."* → `Neither`
   *vs.* *"You really are a 'dumb f**k', just like they said."* → `Moderate` (endorsed personal insult).

### 5. Consequences of Approving vs Rejecting
- **If Approved:** Reduces false positives on reporting, academic discussion, and Wikipedia-style quotes.
- **If Rejected:** Model continues treating mere mention of profanity/slurs as abusive, hurting precision on news and discussion threads.

### 6. Recommended Decision
**Approve** the quote/mention-vs-endorsement rule (`Neither` for neutral reporting/condemnation without hostile intent).

### 7. Project Team Final Approval
- **Status:** `[x] Approved   [ ] Approved with amendments   [ ] Rejected`
- **Amendments / Notes:** Approved by the project team — conditional treatment of quoted/reported abuse (`Neither` when neutrally quoted/reported/condemned; scored by actual harm if used to harass/endorse).
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D6` — German `TIN`/`UNT` Gap & Hinglish `Severe` Gap

### 1. Problem Statement
Two structural cross-language gaps exist in the current corpus:
- **German (`hasoc2019_de`)** lacks the `task_3` targeting column (`TIN`/`UNT`), forcing **100%** of harmful German rows (`62/62` in `test.csv`) to `needs_review` and giving the model **`72.58%` FNR** (`0.00` `Low` recall).
- **Hinglish (`mc_hinglish_1_0`)** has **`0` `Severe` rows** across all `7,368` clean rows.

### 2. Existing Dataset Behavior
- `hasoc2019_de` (`574` test rows): `HOF|HATE` (`17`) → `Severe`, `HOF|OFFN` (`32`) → `Moderate`, `HOF|PRFN` (`13`) → `Low` (all `needs_review`).
- `mc_hinglish_1_0` (`1,106` test rows): `Severe = 0` (`223 Neither`, `293 Low`, `590 Moderate`).

### 3. Proposed Policy
Choose the project's official scope before creating `v3`:
- **Option A (Scoped support — Recommended for current timeline):** Prioritize **English, Malayalam/Manglish (incl. code-mixed), and validated Indian code-mixed languages**; document German as *experimental/limited* and audit/add Hinglish `Severe` samples before claiming 4-tier Hinglish `Severe` support.
- **Option B (Full 6-language parity):** Manually annotate `TIN/UNT` for German HASOC and collect/annotate verified `Severe` Hinglish examples before `v3` training.

### 4. Relevant Examples
1. **German (`hasoc2019_de`, currently `HOF|PRFN` → `Low`, `needs_review`):**
   *"Eva Herman: Ihr seid Idioten! [URL]"*
   *(Directly targets people — under English HASOC rules, targeted `PRFN|TIN` maps to `Moderate`, not `Low`!)*
2. **German (`hasoc2019_de`, currently `HOF|OFFN` → `Moderate`, `needs_review`):**
   *"[USER] [USER] Staatsmedien lügen durch Verschweigen, Staatsmedien sind rot-grüne zwangsfinanzierte Propagandaeinrichtungen..."*
   *(Political criticism of media institutions — ambiguous whether targeted personal harassment or political opinion.)*
3. **Hinglish (`mc_hinglish_1_0`, currently `age` → `Moderate`, `needs_review`):**
   *"Tum got the energy of a thousand suns!..."* — illustrates why blind auto-mapping without human review fails even inside existing tiers.

### 5. Consequences of Approving vs Rejecting
- **If Option A Approved:** Keeps annotation effort focused on HarmLock's core languages (English + Malayalam/Manglish) and avoids overstating German or Hinglish `Severe` readiness.
- **If Option B Approved:** Stronger 6-language coverage, but requires dedicated German-fluent annotators and additional data collection before retraining.

### 6. Recommended Decision
**Approve Option A** for the current milestone (explicitly scope German as experimental and document Hinglish `Severe` gap until data is collected/annotated).

### 7. Project Team Final Approval
- **Status:** `[x] Approved — collect additional verified data and document current limitations`
- **Amendments / Notes:** Approved by the project team — collect additional verified data and document current limitations (German `TIN/UNT` and Hinglish `Severe` gaps).
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D7` — Pilot Annotator Pool & Weighted Cohen's κ Gate

### 1. Problem Statement
Full annotation of `2,289` review rows (or expanding Malayalam/Manglish data) will waste effort and inject noise if annotators interpret the rubric differently. A structured **pilot batch** with quantitative agreement verification is required before scaling.

### 2. Existing Dataset Behavior
- No inter-annotator agreement (IAA) score currently exists for `proposed_severity`.
- Local `conflicts_review.csv` (`63` duplicate conflict groups, `212` rows) already proves identical texts can receive conflicting severities across annotations.
- Current native-script Malayalam test harmful recall is **`0/13` (`0%`)**, and code-mixed recall is **`1/9` (`11.1%`)**.

### 3. Proposed Policy
Run a **200-row dual-annotated pilot** (drawn from `P1_CRITICAL` and `P1_HIGH` in `dataset_review_required.csv`, including all `65` harmful Malayalam/Manglish rows + `12` flagged `Malayalam` `Neither` rows + `30` Jigsaw `toxic=0` rows + sampled `ta`/`kn`/Hinglish/`jigsaw` rows):
- Require **2 independent annotators** per row (fluent in Malayalam/Manglish for `dravidian_ml`).
- Measure **weighted Cohen's κ** (quadratic weights preferred for ordinal severity; report linear weighted κ alongside it).
- Gate: **`κ ≥ 0.70`** overall AND on the Malayalam/Manglish subset before scaling full annotation.
- Disagreements of `≥2` tiers go to a 3rd adjudicator / project guide.

### 4. Relevant Examples
1. **1-tier disagreement (`Moderate` vs `Low`):**
   *"Anthena maire nigal unlike adikunne nalla trailer alle"* — Annotator A flags profanity directed at dislikers (`Moderate`); Annotator B views it as mild movie banter (`Low`). Resolved in adjudication; rubric updated.
2. **≥2-tier disagreement (`Neither` vs `Severe`):**
   *"Valip padam enn thonnunavar like adi"* — Source label says `Severe`, human likely says `Neither`; triggers mandatory adjudication if annotators diverge by ≥2 tiers.

### 5. Consequences of Approving vs Rejecting
- **If Approved:** Catches rubric ambiguities early, measures reliability objectively, and ensures annotator calibration before labeling thousands of rows.
- **If Rejected:** Risks low-consistency human labels that could perform no better than the noisy provisional mappings.

### 6. Recommended Decision
**Approve** the 200-row dual-annotation pilot with `κ ≥ 0.70` gate.

### 7. Project Team Final Approval
- **Status:** `[x] Approved   [ ] Approved with amendments   [ ] Rejected`
- **Amendments / Notes:** Approved by the project team — two independent annotators, 200-row pilot, quadratic weighted Cohen's κ ≥ `0.70`.
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decision `D8` — Versioning `v3` Pipeline Fixes & `clean_text` Deduplication

### 1. Problem Statement
Several confirmed code/data bugs exist in the current pipeline (`M1`–`M6` in `label_mapping_analysis.md`): Jigsaw `toxic=0, obscene=1, insult=1` inconsistency (`30` test rows), v1/v2 column-name drift (`proposed_severity`/`mapping_confidence` vs `severity`/`review_status`), typo `Offensive_Untargetede`, and **`6` exact `clean_text` duplicate groups (`15` rows)** inside `test.csv`.

### 2. Existing Dataset Behavior
- `preprocess_datasets.py` hashes `raw_text` (`normalize_key`), allowing distinct raw strings that normalize to identical `clean_text` (e.g., `[URL]`, `[USER] [URL]`, differing URLs/whitespace) to evade deduplication.
- One duplicate `clean_text` group in `test.csv` even has **conflicting labels** (`[USER] boom like your fake attack...` labeled both `Severe` and `Neither`).
- Current `test.csv` must stay untouched as a frozen baseline for apples-to-apples historical comparison.

### 3. Proposed Policy
**Only after `D1`–`D7` are approved**, create a **separate versioned `v3` preprocessing output folder** (never overwriting `test.csv` or existing `processed/`) that:
1. Fixes `map_jigsaw_severity` (`obscene=1 AND insult=1` → `Moderate` regardless of `toxic` flag).
2. Removes automatic `Group → Severe` promotion in `map_dravidian_severity` and applies approved `D1`–`D5` rules.
3. Deduplicates on **both** normalized `raw_text` AND normalized `clean_text` (isolating conflicting `clean_text` groups into quarantine).
4. Unifies schema column names across code and exported CSVs.

### 4. Relevant Examples
1. **Jigsaw bug `M1` (`30` rows in `test.csv`):**
   `{"toxic":0,"severe_toxic":0,"obscene":1,"threat":0,"insult":1,"identity_hate":0}` — *"Alright cum eaters... Better go upstairs little twats."* (Currently `Low`, inconsistent with `toxic=1` rows → `Moderate`.)
2. **Duplicate `clean_text` conflict inside `test.csv` (`hasoc2019_en`):**
   `[USER] boom like your fake attack on the japanese ship you incompetent tv watchi...` (`2x` in `test.csv`: once `Severe`, once `Neither`!).

### 5. Consequences of Approving vs Rejecting
- **If Approved:** Eliminates deterministic label bugs, prevents normalization-collision leakage across train/val/test, and preserves the frozen v1/v2 `test.csv` baseline for honest before/after comparison.
- **If Rejected:** Retraining in `v3` would inherit known Jigsaw bugs, schema drift, and duplicate/conflicting rows across splits.

### 6. Recommended Decision
**Approve** creating a separate, frozen-baseline-preserving `v3` folder **only after `D1`–`D7` are signed off**.

### 7. Project Team Final Approval
- **Status:** `[x] Approved   [ ] Approved with amendments   [ ] Rejected`
- **Amendments / Notes:** Approved by the project team — implement `v3` fixes after annotation requirements are satisfied (not started yet).
- **Approver / Guide:** `_______________________`   **Date:** `______________`

---

## Decisions Requiring Malayalam / Manglish Fluent Annotators

The following decisions **cannot** be finalized reliably by non-Malayalam speakers or automated keyword rules, because tone, slang, sarcasm, script-mixing, and cultural context change the severity tier:

| Decision | Why Malayalam / Manglish Fluency Is Mandatory | Priority Examples |
| :--- | :--- | :--- |
| **`D1`** (4-tier boundaries) | Distinguish harmless fan-club rivalry and negative movie advice from genuine abusive slurs in `dravidian_ml` (`16` `Group → Severe` + `26` `Individual → Moderate` test rows). | *"Valip padam enn thonnunavar like adi"*, *"മമ്മൂക്ക... ജീവിക്കുകയാണ്"*, *"ഈ കഴുവേർട മോനെ..."* |
| **`D2`** (Identity-based hate) | Interpret regional communal/political terms (`sudappi`, `sanghi`, `cummi`) and distinguish satire/political debate from identity-based hate. | *"hindhukalk avan hanuman... kristhinsnu sudappi"* |
| **`D3`** (Celebratory profanity & movie slang) | Separate positive/film-directed colloquial slang (`"oombiya teaser"`, `"potta film"`, `"myr fan-made trailer"`) from personal insults. | *"Teaser pole oombiyilla.... Trailer kidukki...."*, *"മൈര് ഇത് ഒരു മാതിരി ഫാൻ മെയ്ഡ്..."* |
| **`D4`** (Hyperbolic death idioms) | Distinguish exasperated Manglish idioms (*"chathude"*, *"poyi chawada"*) from credible harassment or self-harm encouragement. | *"ayyoo mohanlal sangiallleeeee... poyi chawada..."*, *"Dislike cheyunavanoke... Chathude..."* |
| **`D7`** (Pilot & κ gate) | Fluent **dual annotators** are required on all `65` harmful Malayalam/Manglish rows + `12` flagged `Neither` rows (including space-split obfuscations like *"തായോ ളി കൾ"*). | Full `dravidian_ml` pilot subset |

*(Similarly, Tamil `dravidian_ta` and Kannada `dravidian_kn` `Group → Severe` reviews require Tamil/Kannada fluent annotators if kept in scope under `D6`.)*

---

## Weighted Cohen's Kappa (κ) Pilot Plan

### Why *Weighted* Cohen's κ?
HarmLock's four labels are **ordinal**: `Neither (0) < Low (1) < Moderate (2) < Severe (3)`.
Unweighted κ treats a `Low` vs `Moderate` disagreement identically to a `Neither` vs `Severe` disagreement. **Weighted Cohen's κ** penalizes larger tier gaps more heavily:

$$\kappa_w = 1 - \frac{\sum_{i,j} w_{ij} O_{ij}}{\sum_{i,j} w_{ij} E_{ij}}$$

- **Quadratic weights** ($w_{ij} = \frac{(i - j)^2}{(K - 1)^2}$, with $K = 4$): strongly penalizes `≥2`-tier errors (e.g., `Neither` vs `Severe` has weight `1.00`, `Low` vs `Severe` has `0.44`, `Low` vs `Moderate` has `0.11`).
- **Linear weights** ($w_{ij} = \frac{|i - j|}{K - 1}$): report alongside quadratic κ as a conservative sanity check.

### Pilot Design (Proposed — Do Not Start Until `D1`–`D7` Approved)
1. **Sample size:** `~200` rows from [dataset_review_required.csv](file:///c:/Users/USER/HarmLock-git/dataset_audit/dataset_review_required.csv):
   - All `65` harmful `Malayalam`/`Manglish`/`code-mixed` rows (`P1_CRITICAL` + `P1_HIGH` + `P2_MEDIUM`)
   - All `12` flagged `Malayalam` `Neither` rows (`ml_neither_with_slur_cue`)
   - All `30` inconsistent Jigsaw rows (`jigsaw_toxic0_obscene_insult_inconsistency`)
   - Stratified sample of remaining `~93` rows across `mc_hinglish_1_0` (`religion`/`gender`/`age`), `dravidian_ta`, `dravidian_kn`, and `jigsaw_en` single-flag rows (`hasoc2019_de` if kept in scope under `D6`).
2. **Blinding:** Hide `proposed_severity` and `original_label` during the first independent pass so annotators are not anchored by provisional labels.
3. **Allowed outputs:** `Neither`, `Low`, `Moderate`, `Severe`, `UNCERTAIN`, `NEEDS_CONTEXT` (excluded from κ computation, tracked as `% uncertain` separately).
4. **Target acceptance gates:**
   - Overall weighted κ ≥ **`0.70`** (quadratic) and linear κ reported.
   - Malayalam/Manglish subset weighted κ ≥ **`0.70`**.
   - `% UNCERTAIN / NEEDS_CONTEXT` ≤ **`10%`** (if higher, tighten policy examples before scaling).
   - **If `< 0.70`:** Do **not** scale annotation — inspect confusion matrix between Annotator A and Annotator B, revise ambiguous policy sections (`v1` → `v2`), and rerun a fresh 50–100 row calibration pass.

---

## Final Approval Checklist (`D1`–`D8`)

*(Recorded as approved by the project team. Individual names, signatures, and dates are intentionally left blank — not recorded.)*

| ID | Decision Summary | Recorded Outcome | Approved | Approved w/ Edits | Rejected | Initials / Date |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **D1** | Core 4-tier severity boundaries (`Moderate` vs `Severe`) | Approved | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D2** | Identity-based labels without threats (`jigsaw` + `hinglish`) | Approved — context-based identity classification | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D3** | Celebratory profanity & crude movie slang (`Neither` vs `Low`) | Approved — intent-based, incl. Malayalam `"oombiya"` clarification | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D4** | Hyperbolic death/self-harm idioms (`Moderate` vs `Severe`) | Approved — hostile `"Poyi chavada!"` directed at someone = `Severe` | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D5** | Quoted / reported speech | Approved — conditional treatment of quoted/reported abuse | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D6** | German `TIN/UNT` & Hinglish `Severe` scope | Approved — collect additional verified data & document limitations | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D7** | 200-row dual-annotation pilot & quadratic weighted κ ≥ `0.70` gate | Approved — 2 independent annotators, 200-row pilot, κ ≥ `0.70` | `[x]` | `[ ]` | `[ ]` | `____________` |
| **D8** | Versioned `v3` pipeline fixes + `clean_text` dedup | Approved — implement after annotation requirements are satisfied | `[x]` | `[ ]` | `[ ]` | `____________` |

**Overall Sign-Off Before Proceeding to Pilot Annotation:**
- **Project Guide / Reviewer:** `___________________________`   **Signature:** `___________________`   **Date:** `____________`
- **Team Lead / ML Lead:** `_______________________________`   **Signature:** `___________________`   **Date:** `____________`
