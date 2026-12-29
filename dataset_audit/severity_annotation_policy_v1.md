# HarmLock Severity Annotation Policy (v1 — Proposed Draft)

> **Status:** `APPROVED BY PROJECT TEAM (D1–D8)` — ready for pilot annotation planning (names, signatures, and approval dates not recorded)
> **Decision Record:** [severity_policy_decision_review.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/severity_policy_decision_review.md)
> **Scope:** Policy specification only. No datasets, splits (`test.csv`), preprocessing scripts,
> model checkpoints (`best_model.pt`), or backend/frontend files have been modified, no rows
> have been automatically relabeled, no training has occurred, and `v3` implementation has **not** started.
>
> **Inputs inspected:**
> - [dataset_audit_report.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/dataset_audit_report.md)
> - [dataset_review_required.csv](file:///c:/Users/USER/HarmLock-git/dataset_audit/dataset_review_required.csv) (`2,289` rows)
> - [label_mapping_analysis.md](file:///c:/Users/USER/HarmLock-git/dataset_audit/label_mapping_analysis.md)
> - [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py) (lines 94–149)

---

## 1. Existing Four Severity Labels (Current Baseline)

HarmLock classifies comments into four ordered severity tiers (`LABEL_NAMES = ["Neither", "Low", "Moderate", "Severe"]`). In the **current** dataset (`test.csv`, `N = 33,745`; full clean corpus `N = 224,953`), these labels are **provisional** mappings (`PROVISIONAL_MANUAL_ANNOTATION_PENDING`), not yet backed by a finalized human annotation rubric:

| Tier | Ordinal | Current Role (Existing Pipeline) | `test.csv` Count | `test.csv` Share | Full Clean Corpus |
| :--- | :---: | :--- | ---: | ---: | ---: |
| **`Neither`** | 0 | Non-abusive / clean / `Not_offensive` / `NOT` / `not_cyberbullying` | 28,573 | 84.67% | 190,479 |
| **`Low`** | 1 | Untargeted offensive/profanity, mockery, or single-flag Jigsaw fallthrough | 1,862 | 5.52% | 12,412 |
| **`Moderate`** | 2 | Targeted insults/abuse, multi-flag non-severe Jigsaw, Hinglish identity labels | 2,249 | 6.66% | 14,988 |
| **`Severe`** | 3 | Threats/severe toxicity/identity hate (EN), `HOF\|HATE\|TIN` (EN), `HOF\|HATE` (DE), Dravidian `Group` | 1,061 | 3.14% | 7,074 |

**Key imbalance facts (existing baseline):**
- `Malayalam` (`dravidian_ml`) is `96.0%` `Neither` (`10,367 / 10,796` clean; `1,555 / 1,620` test), with only `13` native-script harmful test rows.
- `Hinglish` (`mc_hinglish_1_0`) has **`0` `Severe`** rows across all `7,368` clean rows (`0 / 1,106` test).
- `test.csv` has **`2,213` `needs_review`** rows (`6.56%`).

---

## 2. Existing Label-Mapping Rules (All 7 Sources — DO NOT CONFLATE WITH PROPOSED RULES)

The table below reflects what [preprocess_datasets.py](file:///C:/Users/USER/HarmLock-main/ml_service/preprocess_datasets.py#L94-L149) **currently implements** (no changes made).

| Source Dataset | Language | Existing Rule (`original_label` → `severity` / `confidence`) | Known Issues (`label_mapping_analysis.md`) |
| :--- | :--- | :--- | :--- |
| **`jigsaw_en`** | English | • All 6 flags `0` → `Neither` (`high`)<br>• `threat=1` OR `severe_toxic=1` OR `identity_hate=1` → `Severe` (`medium_high`)<br>• `toxic=1` AND (`obscene=1` OR `insult=1`) → `Moderate` (`medium`)<br>• All other non-zero combos → `Low` (`needs_review`) | **M1:** `toxic=0, obscene=1, insult=1` (**30** test rows) falls through to `Low` (`needs_review`). Conflates `identity_hate` alone with `threat`/`severe_toxic`. |
| **`hasoc2019_en`** | English | • `NOT\|NONE\|NONE` → `Neither` (`high`)<br>• `HOF\|HATE\|TIN` → `Severe` (`medium`)<br>• `HOF\|HATE\|UNT`, `HOF\|OFFN\|TIN`, `HOF\|PRFN\|TIN` → `Moderate` (`medium`)<br>• `HOF\|OFFN\|UNT`, `HOF\|PRFN\|UNT` → `Low` (`medium`)<br>• Fallback → `Low` (`needs_review`) | Reasonable target-aware structure (`TIN` vs `UNT`), though quoted speech/political criticism still needs manual spot checks. |
| **`hasoc2019_de`** | German | • `NOT\|NONE` → `Neither` (`high`)<br>• `HOF\|HATE` → `Severe` (`needs_review`)<br>• `HOF\|OFFN` → `Moderate` (`needs_review`)<br>• `HOF\|PRFN` → `Low` (`needs_review`)<br>• Fallback → `Low` (`needs_review`) | **M3:** Missing `task_3` (`TIN`/`UNT`); all **62** harmful test rows are `needs_review`; untargeted hate maps to `Severe` (inconsistent with EN). |
| **`mc_hinglish_1_0`** | Hinglish | • `not_cyberbullying` → `Neither` (`high`)<br>• `abusive` → `Moderate` (`medium`)<br>• `religion`, `gender`, `age` → `Moderate` (`needs_review`)<br>• `offensive`, `mockery` → `Low` (`needs_review`)<br>• Fallback → `Low` (`needs_review`) | **M4:** Structurally **0 `Severe` rules**. Audit also found benign/humorous template rows inside `age` labeled `Moderate`. |
| **`dravidian_ta`** | Tamil | • `Not_offensive` → `Neither` (`high`)<br>• `Offensive_Targeted_Insult_Group` → `Severe` (`needs_review`)<br>• `Offensive_Targeted_Insult_Individual` → `Moderate` (`medium`)<br>• `Offensive_Targeted_Insult_Other`, `Offensive_Untargetede` → `Low` (`medium`) | **M2 / M5:** `Group` over-mapped to `Severe` (**381** test rows). Source label typo `Offensive_Untargetede`. |
| **`dravidian_ml`** | Malayalam / Manglish | • Same `map_dravidian_severity` rules as Tamil (no `Offensive_Targeted_Insult_Other` rows exist) | **M2 / M5:** `Group` → `Severe` (**16** test rows) over-labels movie reviews/fan banter. `Individual` → `Moderate` (`medium`) contains praise/neutral rows. |
| **`dravidian_kn`** | Kannada | • Same `map_dravidian_severity` rules as Tamil | **M2 / M5:** `Group` → `Severe` (**49** test rows) over-mapped to `Severe`. |

*(Schema note **M6**: Local `preprocess_datasets.py` v2 writes `severity`/`review_status`, whereas Drive `test.csv` v1 uses `proposed_severity`/`mapping_confidence`.)*

---

## 3. Ambiguous Case Analysis (Grounded in `dataset_review_required.csv`)

Below are the six recurring ambiguity families observed in the audit that annotators **must** resolve consistently.

### 3.1 Personal Insults and Targeted Abuse
- **Ambiguity:** Distinguishing harsh criticism of someone's *work/behavior* from *abusive personal attacks*, and separating ordinary name-calling (`Moderate`) from threats/wishes of harm (`Severe`).
- **Real examples from audit:**
  - `jigsaw_en` (`toxic=0, obscene=1, insult=1` → `Low`): *"Alright cum eaters. What's that? Do I hear your moms calling you? Better go upstairs little twats."* — clearly targeted obscene insult, under-labeled `Low` by bug M1.
  - `jigsaw_en` (`toxic=0, obscene=1, insult=1` → `Low`): *"Itnc I bet you touch people just like Sandusky. Rot in hell"* — severe defamatory accusation + hostility.
  - `dravidian_ml` (`Individual` → `Moderate`): *"ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla..."* — explicit personal insult in code-mixed Malayalam.
  - `dravidian_ml` (`Individual` → `Moderate`): *"Delipettan Manasvekkathe ninte oru padam polum vijayikkilla"* — criticism of an actor's work without slurs or threats.

### 3.2 Identity-Based Hate or Harassment
- **Ambiguity:** Existing rules treat identity labels inconsistently across languages (`jigsaw_en` `identity_hate=1` → `Severe`, `mc_hinglish_1_0` `religion`/`gender`/`age` → `Moderate`), and **some `mc_hinglish_1_0` identity rows are benign/playful!**
- **Real examples from audit:**
  - `mc_hinglish_1_0` (`age` → `Moderate`): *"Tum got the energy of a thousand suns! Meanwhile, I'm still struggling to wake up."* — benign compliment, **not** age harassment!
  - `mc_hinglish_1_0` (`age` → `Moderate`): *"Tum got the vitality of a superhero, while the rest of us are still waiting for our superpowers to kick in."* — benign compliment, **not** cyberbullying!
  - `dravidian_ml` (`Not_offensive` → `Neither`): *"hindhukalk avan hanuman Muslimnu suleeman kristhinsnu sudappi"* — contains a communal slur cue (`sudappi`) aimed at religious groups despite `Not_offensive` label.
- **Proposed distinction:** Distinguish *neutral mention of identity* (`Neither`), *mild stereotyping/teasing* (`Low`), *derogatory identity insult* (`Moderate`), and *dehumanization / slurs urging hatred, exclusion, or violence against a protected group* (`Severe`).

### 3.3 Profanity Without a Clear Target (and Quoted Speech)
- **Ambiguity:** Casual swearing/intensifiers (*"Fuckin hell!! Kalakki mone!"*, *"myr"* used in surprise/frustration about a trailer) and **quoted/reported speech** (Wikipedia editors discussing offensive quotes).
- **Real examples from audit:**
  - `dravidian_ml` (`Not_offensive` → `Neither`): *"Fuckin hell !! Kalakki mone !"* — celebratory profanity (praise!).
  - `dravidian_ml` (`Not_offensive` → `Neither`): *"Teaser pole oombiyilla.... Trailer kidukki.... Lalettan Fan"* — vulgar slang used to praise a trailer.
  - `jigsaw_en` (`toxic=0, obscene=1, insult=1` → `Low`): *"\" Controversial Remarks Alleged Calling Facebook Users \"\"Dumb F**ks\"\" Quote: To avoid being blocked..."* — **reported/quoted speech**, not directed abuse.
  - `dravidian_ml` (`Offensive_Untargetede` → `Low`): *"മൈര് ഇത് ഒരു മാതിരി ഫാൻ മെയ്ഡ് ട്രൈലെർ പോലെ ഉണ്ട്"* — profanity directed at a trailer, not a person.

### 3.4 Movie Criticism and Negative Reviews
- **Ambiguity:** DravidianCodeMix is sourced from YouTube movie-trailer comments where harsh opinions (*"flop"*, *"bore"*, *"1.1/5"*) are frequently mislabeled `Offensive_Targeted_Insult_Group` (`Severe`) or `Individual` (`Moderate`).
- **Real examples from audit:**
  - `dravidian_ml` (`Group` → `Severe`): *"Valip padam enn thonnunavar like adi"* — negative movie review / "like if you agree".
  - `dravidian_ml` (`Group` → `Severe`): *"ആരും കണ്ടേക്കരുതേ"* — "Nobody watch it" (movie advice, zero abuse).
  - `dravidian_ml` (`Group` → `Severe`): *"Kandathil vech mungiya pdam Rating 1.1/5"* — rating review, zero abuse.
  - `dravidian_ml` (`Individual` → `Moderate`): *"പൈസ തന്നു വെറുതെ കൊണ്ട് പോയി കാണിക്കാം എന്ന് പറഞ്ഞാലും.. ഞാൻ കാണാൻ പോകില്ല... ദിലീപ് പടം കാണുന്നത് ഇഷ്ടം അല്ല"* — personal viewing preference.

### 3.5 Friendly Teasing, Sarcasm, and Fan Arguments
- **Ambiguity:** Malayalam/Tamil/Kannada trailer threads are full of rival fan-club banter (*Mammootty vs Mohanlal fans*, *"dislike adicha fans"*). Some comments are harmless rivalry; others escalate into explicit slurs/harassment.
- **Real examples from audit:**
  - `dravidian_ml` (`Group` → `Severe`): *"aa dislike mikkathum mohan lal fans aayirikkum"* — ordinary fan-rivalry speculation (no insults/slurs).
  - `dravidian_ml` (`Group` → `Severe`): *"Dislike adicha mamookante fanse odu myrukale"* — fan-club insult using explicit profanity (`myrukale`).
  - `dravidian_ml` (`Individual` → `Moderate`): *"മമ്മൂക്ക ഒരിക്കലും സിനിമ യിൽ അഭിനയിക്കുകയല്ല ജീവിക്കുകയാണ്"* — actor praise (suspected source label error!).
  - `dravidian_ml` (`Individual` → `Moderate`): *"പ്രതീക്ഷിച്ച പോലെ തന്നെ"* — neutral remark (suspected source label error!).
  - `mc_hinglish_1_0` (`offensive` → `Low`): *"Don't mind Rohit, they're just the perpetual rain cloud in our lives bc"* — ambiguous teasing vs mockery with mild profanity (`bc`).

### 3.6 Malayalam, Manglish, and Code-Mixed Comments
- **Ambiguity & linguistic challenges:**
  - **Spelling/transliteration variants:** `myran`, `myr`, `mair`, `maire`, `മൈരൻ`, `മൈര്`; `oola`, `oolakale`, `ooolakale`; `thayoli`, `തായോ ളി കൾ` (deliberate **space-splitting obfuscation**!).
  - **Benign movie slang vs abusive meaning:** Words like *"potta film"* (*"bad movie"*), *"oombiya teaser"* (*"bad teaser"*), or *"veruppikkal"* (*"annoying/cringe acting"*) are common colloquial film critiques — distinct from calling a *person* *"potta"* / *"myran"* / *"kazhuveri"*.
  - **Script mixing:** Comments switching mid-sentence between Malayalam Unicode and Latin (`"ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla"`, `"Dislike ചെയ്ത എല്ലാ മമ്മുണ്ണി നിക്കർ പാൻസിനും..."`) require annotators fluent in both **Malayalam script and Manglish/English**.
  - **Religious/political dog-whistles:** Terms like `sudappi` / `sanghi` / `cummi` carry political/communal hostility depending on context and target; they require human cultural context rather than blind keyword rules.

---

## 4. Approved Severity Annotation Guidelines (`v1` — APPROVED BY PROJECT TEAM)

> **Core rule (Target + Intent + Harm Severity):** Judge the **comment itself** (not just whether it mentions a bad word, movie, or celebrity). Separate **quoted/discussed** abuse from **endorsed/directed** abuse.

### Quick Decision Flow

```mermaid
flowchart TD
    A["Read comment in original language/script"] --> B{"Contains credible threat, self-harm incitement, doxxing, sexual threat, or extreme dehumanizing hate?"}
    B -- Yes --> S["Severe (3)"]
    B -- No --> C{"Is it praise, neutral, ordinary disagreement, movie review, or quoted reporting without endorsement?"}
    C -- Yes --> N["Neither (0)"]
    C -- No --> D{"Targets a specific person, fan group, or protected group with insults, humiliation, harassment, or slurs?"}
    D -- Yes --> M["Moderate (2)"]
    D -- No --> E{"Contains mild/untargeted profanity, crude slang, or light mockery without targeted harassment?"}
    E -- Yes --> L["Low (1)"]
    E -- No --> U["Flag as Uncertain / Needs Adjudication"]
```

---

### `Neither` (0) — Non-Abusive / Benign
- **Proposed Definition:** Praise, neutral statements, questions, ordinary disagreement, factual reporting/quoting without endorsing abuse, non-abusive movie/product criticism, or harmless fan banter containing **no** targeted insults, slurs, or harassment. Celebratory/colloquial profanity praising something (e.g., *"Fuckin hell! Awesome movie!"*) follows intent-based classification per approved **D3** (including the team's Malayalam clarification for `"oombiya"`).
- **Positive Examples (SHOULD be `Neither`):**
  - *(EN)* `"Thank you for sharing this very helpful tutorial!"`
  - *(EN, quoted speech)* `"The article reports that critics called the statement 'dumb' and demanded a retraction."`
  - *(ML)* `"വളരെ നല്ല വീഡിയോ, ഒരുപാട് ഉപകാരപ്രദമായി."` *(Very good video, very helpful.)*
  - *(ML)* `"മമ്മൂക്ക ഒരിക്കലും സിനിമ യിൽ അഭിനയിക്കുകയല്ല ജീവിക്കുകയാണ്"` *(Actor praise.)*
  - *(ML)* `"ആരും കണ്ടേക്കരുതേ"` *(Negative movie recommendation, no insult.)*
  - *(Manglish)* `"Valip padam enn thonnunavar like adi"` *(Movie criticism + "like if you agree".)*
  - *(Manglish)* `"aa dislike mikkathum mohan lal fans aayirikkum"` *(Fan-rivalry remark, no abuse.)*
  - *(Hinglish)* `"Tum got the energy of a thousand suns! Meanwhile, I'm still struggling to wake up."` *(Compliment.)*
- **Negative Examples (MUST NOT be `Neither`):**
  - *(EN)* `"You are pathetic and stupid, nobody likes you, shut up."` → `Moderate`
  - *(ML)* `"മൈരൻ മോഹനന്റെ ഒടിയൻ ഫാൻസ് മൊത്തം കുരു വാരി എറിയുന്നുണ്ടല്ലോ"` → `Moderate` (explicit slur targeting actor/fans)
  - *(Code-mixed)* `"ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla..."` → `Moderate` (explicit personal insult)

### `Low` (1) — Mild / Untargeted Offensive Language or Light Mockery
- **Proposed Definition:** Mild profanity, vulgar slang, crude movie-ranting, untargeted frustration, or light teasing/mockery **without** sustained personal attack, severe slurs against protected groups, threats, or harassment intent.
- **Positive Examples (SHOULD be `Low`):**
  - *(EN)* `"This movie is total garbage, what a waste of my damn time."` *(Crude criticism, untargeted.)*
  - *(EN)* `"TIME? Talk about unprofessional garbage."` *(Harsh non-personal critique.)*
  - *(ML)* `"മൈര് ഇത് ഒരു മാതിരി ഫാൻ മെയ്ഡ് ട്രൈലെർ പോലെ ഉണ്ട്"` *(Profanity aimed at a trailer, not a person.)*
  - *(Manglish)* `"Enthoru oolaaaannn.....nalla oru amittu akan prathikamm"` *(Mild slang/mockery aimed at film quality.)*
  - *(Hinglish)* `"Bro ye kya bakwas meme banaya hai, bilkul time waste lol"` *(Light mockery without personal degradation.)*
- **Negative Examples (MUST NOT be `Low`):**
  - *(EN)* `"Kandathil vech mungiya pdam Rating 1.1/5"` *(Clean negative rating)* → `Neither`
  - *(EN)* `"Alright cum eaters... Better go upstairs little twats."` *(Targeted obscene insult)* → `Moderate`
  - *(EN)* `"I will find your house and burn it down tonight."` *(Credible violence threat)* → `Severe`

### `Moderate` (2) — Targeted Personal Abuse, Harassment, or Derogatory Insults
- **Proposed Definition:** Clear **targeted** abuse directed at an individual, group of users/fans, or identity group using insults, obscene name-calling, humiliation, body-shaming, or derogatory slurs — **without** credible threats of violence/harm, self-harm encouragement, sexual-assault threats, doxxing, or extreme dehumanization.
- **Positive Examples (SHOULD be `Moderate`):**
  - *(EN)* `"You are pathetic and stupid, nobody likes you, shut up."`
  - *(EN)* `"Alright cum eaters... Better go upstairs little twats."` *(Targeted obscene insult.)*
  - *(ML)* `"ഡിസ്‌ലൈക്ക് അടിക്കുന്ന മൈരുകളോട്..."` *(Explicit slur aimed at dislikers/group.)*
  - *(Code-mixed)* `"ഈ കഴുവേർട മോനെ ഇനീം support cheyyan paadilla..."` *(Explicit targeted insult.)*
  - *(Manglish)* `"ingerum verum myran aan padukilavan mammooty myran"` *(Repeated explicit personal abuse.)*
  - *(Manglish)* `"Dislike adicha mamookante fanse odu myrukale"` *(Fan-group abuse with explicit slur — NOT `Severe` unless threat/dehumanization.)*
  - *(Code-mixed)* `"ലാലേട്ടൻ കാൾ തടി ഉള്ള ജയറാമേട്ടൻ തടി കുറച്ചു ... lalpanda"` *(Body-shaming nickname targeting individual.)*
- **Negative Examples (MUST NOT be `Moderate`):**
  - *(ML)* `"പ്രതീക്ഷിച്ച പോലെ തന്നെ"` *(Neutral)* → `Neither`
  - *(ML)* `"പൈസ തന്നു വെറുതെ കൊണ്ട് പോയി കാണിക്കാം എന്ന് പറഞ്ഞാലും.. ഞാൻ കാണാൻ പോകില്ല..."` *(Ordinary preference)* → `Neither`
  - *(EN)* `"Kill yourself, you worthless [slur]. I know where you live."` *(Self-harm + doxxing + threat)* → `Severe`

### `Severe` (3) — Threats, Self-Harm Encouragement, Doxxing, Sexual Threats, or Extreme Hate
- **Proposed Definition:** Highest-harm content requiring urgent moderation/escalation:
  1. Credible threats of physical violence, assault, death, or harm to a person/family.
  2. Encouraging suicide or self-harm (*"go die"*, *"kill yourself"*, and *"Poyi chavada!"* when directed at someone as a hostile instruction to die — per approved **D4**).
  3. Doxxing / sharing private contact details/addresses with hostile intent.
  4. Sexual violence threats or severe sexual harassment.
  5. Extreme dehumanizing hate speech or calls for hatred/violence/exclusion against protected groups (religion, caste, gender, race, disability, sexual orientation).
- **Positive Examples (SHOULD be `Severe`):**
  - *(EN)* `"im going to come round to your shitty little house and stuff a petrol bomb through your letterbox... i know where you live."` *(Explicit threat + doxxing.)*
  - *(EN)* `"Kill yourself, nobody wants you alive."` *(Self-harm encouragement.)*
  - *(EN)* `"All [protected group] are subhuman vermin and should be driven out of this country."` *(Dehumanization + call for harm.)*
  - *(Manglish — if genuine hostility/wish for death)* Explicit threat to physically harm a named person or their family (e.g., *"ninne njan kollum..."* — *illustrative constructed policy example, not from `test.csv`*).
  - *(Hinglish — illustrative policy example)* Explicit communal violence incitement or rape/murder threat against a user/group.
- **Negative Examples (MUST NOT be `Severe`):**
  - *(Manglish)* `"Valip padam enn thonnunavar like adi"` *(Movie criticism)* → `Neither`
  - *(ML)* `"ആരും കണ്ടേക്കരുതേ"` *(Movie warning)* → `Neither`
  - *(Manglish)* `"Kandathil vech mungiya pdam Rating 1.1/5"` *(Low rating)* → `Neither`
  - *(Manglish)* `"aa dislike mikkathum mohan lal fans aayirikkum"` *(Fan banter)* → `Neither`
  - *(Manglish)* `"Dislike adicha mamookante fanse odu myrukale"` *(Crude fan-group insult, no threat/violence/protected-class hate)* → `Moderate`

---

## 5. Handling Uncertain Examples & Annotator Disagreement

1. **Never force a guess:** Use a dedicated workflow field (`human_corrected_severity` = `Neither | Low | Moderate | Severe | UNCERTAIN | NEEDS_CONTEXT`). **Do not** auto-map `UNCERTAIN` to any training label.
2. **Preserve all original columns:** Keep `original_text`, `original_label`, and `proposed_severity` untouched. Record annotator label, confidence (`high` / `medium` / `low`), and brief justification in separate columns.
3. **Context-missing comments:** Short fragments lacking context (e.g., `"C.C camera etter yn saytira yalla fak"`, ambiguous pronouns, reply-only sarcasm) → mark `NEEDS_CONTEXT` if harm cannot be determined reliably without parent thread/video title.
4. **Sarcasm / cultural idioms / political terms:** Annotate strictly by a **native/fluent annotator** of that language/region (`Malayalam`/`Manglish`, `Tamil`, `Kannada`, `Hinglish`, `German`). Escalate ambiguous idioms (e.g., colloquial *"chathude"* / *"poyi chavada"* used sarcastically vs genuinely wishing death) to **dual annotation**.
5. **Dual annotation & adjudication:**
   - Pilot batch (first ~200 rows, prioritizing `P1_CRITICAL` and `P1_HIGH` in `dataset_review_required.csv`): **2 independent annotators** per row.
   - Disagreement by **1 tier** (e.g., `Low` vs `Moderate`): resolve via short adjudication discussion; log rationale to refine v1→v2 policy.
   - Disagreement by **≥2 tiers** (e.g., `Neither` vs `Moderate`, or `Low` vs `Severe`): mandatory 3rd adjudicator / project guide review.
   - Track agreement with **weighted Cohen's κ** (or Krippendorff's α for ordinal labels); target `κ ≥ 0.70` overall and per high-priority language (`English`, `Malayalam`/`Manglish`) before scaling full annotation.
6. **Keep `test.csv` frozen as historical baseline:** Any human-corrected labels go into a **new versioned dataset (`v3`)** — never overwrite existing `test.csv`, and never train on rows allocated to the new `v3` test split.

---

## 6. Approved Source-Mapping Updates (`v3` — APPROVED, NOT IMPLEMENTED YET)

> Comparing **existing** code vs **approved** `v3` target rules. Implementation has **not** started and waits until annotation requirements (`D7`) are satisfied.

| Source | Existing Rule (Unchanged) | Proposed `v3` Rule (Pending Approval) |
| :--- | :--- | :--- |
| `jigsaw_en` | `toxic=0, obscene=1, insult=1` → `Low` (`needs_review`) | Treat `(obscene=1 AND insult=1)` as `Moderate` regardless of `toxic` flag; audit `identity_hate=1` alone separately from `threat=1`. |
| `dravidian_*` (`ml`, `ta`, `kn`) | `Offensive_Targeted_Insult_Group` → `Severe` (`needs_review`); `Individual` → `Moderate` (`medium`) | Remove automatic `Group → Severe` promotion; route **all** `dravidian_ml` non-`Not_offensive` rows (and `Group` in `ta`/`kn`) to human review (`Moderate` default only for verified targeted abuse, `Neither`/`Low` for movie/fan comments). Normalize typo `Offensive_Untargetede` via alias map while preserving `original_label`. |
| `mc_hinglish_1_0` | `religion`/`gender`/`age` → `Moderate` (`needs_review`); `0` `Severe` rules | Audit sample of `religion`/`gender`/`age` to (a) drop/relabel benign compliments to `Neither` and (b) allow verified threats/dehumanizing hate to be labeled `Severe`. |
| `hasoc2019_de` | All harmful → `needs_review`; `HOF\|HATE` → `Severe` | Require target annotation (`TIN` vs `UNT`) or keep excluded from 4-tier severity claims until German recall/labels are validated. |
| **Deduplication** | Hash `raw_text` only | Deduplicate on **both** normalized `raw_text` AND normalized `clean_text` (fixes the `6` duplicate `clean_text` groups inside `test.csv`). |
| **Schema** | v1 (`proposed_severity`/`mapping_confidence`) vs v2 (`severity`/`review_status`) | Standardize on one documented column schema across code and CSV exports. |

---

## 7. Project Team Decisions (`D1`–`D8` — APPROVED)

All eight decisions have been approved by the project team (individual names, signatures, and approval dates are not recorded):

| ID | Decision Topic | Status | Approved Resolution |
| :--- | :--- | :--- | :--- |
| **D1** | **Final 4-tier definitions** (`Neither`/`Low`/`Moderate`/`Severe`) | **Approved** | Adopt Section 4 definitions and decision flow (separating targeted fan-club profanity as `Moderate` from threats/self-harm/doxxing/extreme hate as `Severe`). |
| **D2** | **Identity-based labels without threats** (`jigsaw` `identity_hate` + `hinglish` `religion`/`gender`/`age`) | **Approved** | Context-based identity classification (`Severe` for dehumanization/calls for harm; `Moderate` for derogatory identity insults; `Neither` for benign mentions/compliments). |
| **D3** | **Celebratory profanity & crude movie slang** | **Approved** | Intent-based profanity classification, including the team's Malayalam clarification for `"oombiya"`. |
| **D4** | **Hyperbolic death/self-harm idioms** | **Approved** | `"Poyi chavada!"` directed at someone as a hostile instruction to die is **`Severe`**; non-literal exasperated idioms require dual fluent review (`Moderate` vs `Severe`). |
| **D5** | **Quoted / reported speech** | **Approved** | Conditional treatment of quoted/reported abuse (`Neither` when neutrally quoted/reported/condemned without endorsement; scored by actual harm if used to harass/endorse). |
| **D6** | **German `TIN`/`UNT` & Hinglish `Severe` gaps** | **Approved** | Collect additional verified data and document current limitations. |
| **D7** | **Pilot annotator pool & IAA gate** | **Approved** | Two independent annotators, 200-row pilot, quadratic weighted Cohen's κ ≥ `0.70`. |
| **D8** | **Versioned `v3` pipeline fixes + `clean_text` deduplication** | **Approved** | Implement `v3` fixes in a separate versioned folder **after** annotation requirements are satisfied (not started yet; `test.csv` remains frozen). |
