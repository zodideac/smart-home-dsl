# Project Specification: DOMUS 2.0 — A Human-First Smart-Home Studio Built on a Functional Core & ANTLR4

> **Task C branch update.** The Studio UI now runs against the existing controller. See the [delivery checklist](docs/task-c-status.md) for current behavior and the remaining shared API work. The v2 architecture below describes the team target.

> **For teammates and other AIs:** read Section 6 (Status) first. After you change anything, update
> Section 6 and add a line to Section 9 (Changelog). Do not mark something "Verified" unless you ran it.

## 1. Project Overview & Academic Alignment
We are building **DOMUS 2.0**, a Smart-Home Automation Configurator, Simulator, and Chatbot built for a **Principles of Programming Languages (PPL)** course project (HCMIU / VNU-HCMC).

### Strategic Pivot ("The MySQL Analogy")
Following instructor feedback, we are pivoting away from forcing users to memorize strict DSL syntax (just as modern database tools replace raw `SELECT ... WHERE ...` memorization with friendly configurators that output clean SQL).

In the smart-home domain, homeowners normally face ugly, error-prone **Home Assistant YAML / IoT JSON** (or strict DSL commands). **DOMUS 2.0** flips the experience:
- **Major Phase (Human-First Studio):** Users configure and test their smart home effortlessly via a **Visual Guided Builder** (cards, sliders, rule dropdowns, What-If preview, Undo) or **Forgiving Casual Chat** (`"turn on living room fan"`, `"if kitchen temp > 80F turn on fan"`), and can **Export ready-to-use Home Assistant YAML / JSON**.
- **Minor Phases (POPL Under the Hood):** Language processing and verification stay quietly behind the scenes—and can be inspected via an optional **"Under the Hood (Inspector Mode)"** toggle during presentation Q&A.

### Architecture: 5-Stage Pipeline + Functional Core
1. **Stage 1 — Friendly Input & Normalization (`main.py`, `controller/normalizer.py`, `controller/getResponseForUser.py`):**
   - Accepts either **Visual Builder actions** or **Casual English / Canonical DSL** sentences.
   - Deterministic normalizer resolves known multi-word names (`living room` $\to$ `"living room"`), expands casual phrases into canonical DSL, and provides `"Did you mean...?"` error coaching.
2. **Stage 2 — Lexical Analysis (`DomusLexer.py` via ANTLR4):**
   - Tokenizes normalized input; supports standard `ID`, **`QUOTED_ID`** (`"living room"`), and contextual/reserved keywords.
3. **Stage 3 — Syntax Analysis (`DomusParser.py` via ANTLR4):**
   - Builds the Parse Tree from `Domus.g4`. Custom error listener triggers helpful user guidance instead of raw stack traces.
4. **Stage 4 — AST Generation (`module/ASTGeneration.py` & `module/ASTUtils.py`):**
   - Subclasses `DomusVisitor` to strip syntactic filler and construct **immutable (`@dataclass(frozen=True)`) AST `Op` nodes** (`DeclareOp`, `MutateOp`, `RuleOp`, `QueryOp`, `ShowOp`).
5. **Stage 5 — Functional Core, Semantic Verification & Imperative Shell (`module/utilFunction.py`, `module/Exporter.py`, `module/Database.py`):**
   - **Functional Core (Python 3.10+ FP Checkmarks aligned with Course Slides 7 & 14):**
     - **Immutable Data:** Frozen `HomeState` & AST nodes; every command is a pure transition `step(state, op) -> Result[(HomeState, events), DomusError]`, enabling free **Undo/History** and non-destructive **What-If Simulation**.
     - **Pure Functions & Recursion:** Pure `eval_expr(state, expr)` using structural pattern matching (`match`/`case`) and recursive `extract_refs(expr)`.
     - **First-Class & Higher-Order Functions:** Reactive `when` rules compile into closures `(predicate: State -> bool, transform: State -> State)`.
     - **Function Forms (`lambda`, `map`, `filter`, `reduce`, `compose`, `any`, `all`, `currying`):** Reactive firing via `filter` + `reduce`, house analytics via `map`/`filter`/`any`/`all`, pipeline composition (`Ok`/`Err`), and curried unit converters `convert_unit(from_u)(to_u)(val)`.
     - **Lazy Evaluation:** Generator pipeline `(r for r in rules if r.predicate(state))` and lazy history diffing.
   - **Semantic Guards & Coercion:** Static room-level scoping, dimensional type checking (`Temp + Time` rejected before state changes), hardware mutability (`sensor` vs `actuator`), implicit unit normalization (`F -> C`, `m -> s`).
   - **Imperative Shell:** Atomic JSON persistence (`Database.py`), Streamlit rendering (`main.py`), and Home Assistant YAML export (`Exporter.py`).

### Course Alignment: "Names - Forms" (Lecture Slides 5–9, 14–27)
- **Name Forms:** Standard `[a-zA-Z_][a-zA-Z0-9_]*` **plus** `QUOTED_ID` (`"living room"`); internal canonicalization collapses whitespace and underscores (`"living room"` $\equiv$ `living_room`).
- **Length & Case Sensitivity:** Unlimited significant length (descriptive names encouraged); **case-insensitive** for non-programmer usability.
- **Special Words (Reserved Words vs. Keywords):** Command verbs/connectors (`define`, `set`, `simulate`, `when`, `then`, `in`, `as`, `to`, `on`, `off`, `true`, `false`) are reserved to avoid ANTLR ambiguity; contextual words or quoted names (`"status light"`, `"table"`) allow natural device naming.
- **Binding & Scope:** Static room-level lexical namespace (`kitchen.temp` vs `bedroom.temp` do not collide). Hardware kind (`sensor`/`actuator`) and unit dimension (`Temp`/`Time`/`Bool`) bind at declaration time; device values rebind functionally via new immutable `HomeState` snapshots at execution time.

---

## 2. Project Directory Layout
```text
smart-home-dsl/
├── main.py                          # Smart Home Studio GUI (Visual Builder, Casual Chat, What-If, Undo, YAML Export, hidden Inspector)
├── controller/
│   ├── __init__.py
│   ├── normalizer.py                # [PLANNED v2 - Task B] Casual-to-Canonical DSL normalizer & fuzzy error coach
│   └── getResponseForUser.py        # Connects input -> Normalizer -> ANTLR Lexer/Parser -> ASTGeneration -> Pure step()
├── module/
│   ├── __init__.py
│   ├── ASTGeneration.py             # Visitor class inheriting from DomusVisitor; converts Parse Tree -> frozen Op AST nodes
│   ├── ASTUtils.py                  # Immutable AST nodes (DeclareOp, MutateOp, RuleOp, QueryOp, ShowOp, BinExpr, UnitLit, BoolLit, DeviceRef)
│   ├── utilFunction.py              # [UPGRADING TO FP v2 - Task A] Immutable HomeState, Ok/Err pipeline, match/case eval, rule closures, filter/reduce
│   ├── Exporter.py                  # [PLANNED v2 - Task A] Pure AST/HomeState -> Home Assistant YAML & JSON exporter
│   └── Database.py                  # Persistent storage (loads/saves state & undo history to local JSON)
├── parserAnalyzer/
│   ├── Domus.g4                     # ANTLR4 grammar file (Parser & Lexer rules; upgrading for QUOTED_ID & contextual names)
│   ├── run.py                       # `python parserAnalyzer/run.py gen` generates ANTLR files; `... test` runs all tests
│   ├── antlr4-4.9.2-complete.jar    # (provide locally; or use the `antlr4` CLI from antlr4-tools)
│   ├── CompiledFiles/               # Generated by ANTLR: DomusLexer.py, DomusParser.py, DomusVisitor.py
│   └── tests/
│       ├── _paths.py                # Puts project root on sys.path; detects whether ANTLR files exist
│       ├── test_semantics.py        # Stage 4/5 & FP core tests, no ANTLR needed (46 v1 tests; expanding for FP/Undo/YAML)
│       └── test_pipeline.py         # End-to-end tests through all 5 stages (15 v1 tests; expanding for casual input & quoted names)
├── requirements.txt                 # antlr4-python3-runtime==4.9.2, streamlit
├── .gitignore                       # Ignores domus_state.json and __pycache__
├── PROJECT_SPEC.md                  # This file
└── README.md                        # Public-facing overview, demo transcript, quick start
```
Runtime state is written to `domus_state.json` in the project root.

---

## 3. Language Reference (Surface & Canonical Forms)
Input is **case-insensitive**. Users may interact via **Visual Controls**, **Casual English** (normalized automatically), or **Canonical DSL**.

| Intent | Casual Input Examples *(Task B Normalizer)* | Canonical DSL *(ANTLR4 Grammar)* | Builds |
|---|---|---|---|
| **Declare** | `add sensor temp in living room at 20C` · `add fan, alarm in kitchen` | `define (sensor\|actuator) <idList> in <name> as <expr>` | `DeclareOp` |
| **Mutate** | `turn on living room fan` · `change kitchen temp to 30C` · `make kitchen temp 25C + 5C` | `(set\|simulate) <name> <name> (to\|as) <expr>` | `MutateOp` |
| **Rule** | `if kitchen temp > 80F turn on kitchen fan` · `whenever living room temp >= 28C set living room ac to on` | `when <expr> then set <name> <name> (to\|as) <expr>` | `RuleOp` |
| **Query** | `check kitchen` · `how hot is kitchen temp in fahrenheit?` | `what is status of <name>[?]` · `what is <name> <name> [in <unit>][?]` | `QueryOp` |
| **Show** | `list devices` · `view rules` · `show house` | `show (devices\|rules\|symbol table)` | `ShowOp` |

- **Names (`<name>`):** `ID` (`[a-zA-Z_][a-zA-Z0-9_]*`), `QUOTED_ID` (`"living room"`), or allowed contextual words. Normalized internally (`"living room"` $\to$ `living_room`).
- **Literals:** `20C`/`80F` (Temp), `10m`/`30s` (Time; `m` = minutes), `on`/`off`/`true`/`false` (Bool).
- **Operators:** `+ -` and `> < >= <= == !=`.
- **Semantics:** `set` only on actuators; `simulate` only on sensors (triggers `when` closures). Casual commands auto-route valid targets based on declared kind while preserving safety guards on mismatched values/types.

**Must-demo rejected inputs (Friendly Coaching + Minor-Phase Error)**

| Input | Caught at | User-Facing Reply (Major Phase) | Inspector Detail (Minor Phase) |
|---|---|---|---|
| `hello domus bake me a pizza` | Stage 3 (parser) | Friendly fallback + clickable examples / suggestions | Syntax Error |
| `if kitchen temp > 20C + 5m turn on fan` | Stage 5 (type checker) | "Temperature (`20C`) and time (`5m`) can't be added together—rule not saved." | Type Error (`Temp + Time`) |
| `simulate kitchen temp as on` | Stage 5 (type checker) | "A temperature sensor expects a temperature (like `30C`), not `on`." | Type Error (`Bool` into `Temp`) |
| `set kitchen temp to 100C` *(canonical)* / `turn on kitchen temp` | Stage 5 (mutability/type) | "`kitchen.temp` is a read-only sensor—use simulation (or the What-If slider) to test temperature changes." | Mutability / Type Error |
| `turn on bedrom ac` | Stage 5 (scope + coach) | "I don't see room `bedrom` yet—did you mean `bedroom`? Or add it in the Builder!" | Scope Error (undeclared) |

---

## 4. Design Decisions
**Settled decisions (from v1):** Pure-Python AST/`Op` interpreter (no LLVM); keyword-before-`ID` lexer ordering; ANTLR 4.9.2; Streamlit GUI; JSON storage only; rule action is `set` only; registering a rule does not evaluate it immediately; Fahrenheit operands convert to Celsius before `+`/`-`; internal canonical units Celsius/seconds; all semantic checks run before state transitions; stdlib `unittest`.

**New v2 Decisions (2026-12-20 — Pivot & FP Upgrade):**
11. **Python 3.10+ Required:** Enables structural pattern matching (`match`/`case`) and clean union typing (`Ok | Err`) in the FP core.
12. **Option B ("MySQL Analogy" + YAML Export):** DOMUS 2.0 positions itself as a zero-memorization configurator + simulator that exports validated **Home Assistant YAML / JSON** (`module/Exporter.py`).
13. **Functional Core, Imperative Shell:** `ASTUtils.py` and `utilFunction.py` use frozen immutable state (`@dataclass(frozen=True)`), `Ok`/`Err` Result pipelines, pure recursion, rule closures, `filter`/`reduce`/`map`/`compose`/`currying`/`any`/`all`, and lazy evaluation. Side effects stay strictly in `Database.py` and `main.py`.
14. **Undo & What-If Preview:** Powered directly by immutable `HomeState` history stacks—What-If runs `step()` without persisting or appending to committed history.
15. **POPL in Minor Phases (Hidden Inspector Mode):** Main UI avoids compiler jargon (`show symbol table` becomes **"House Overview"** on surface; raw canonical DSL, AST, scope bindings, and FP state diffs sit behind an off-by-default sidebar toggle **"Inspector Mode"**).
16. **Names - Forms Policy:** Support `QUOTED_ID` (`"living room"`) + contextual non-ambiguous keywords in `Domus.g4`, combined with `HomeState`-aware auto-quoting in `controller/normalizer.py` so homeowners can type spaces naturally without lexer/parser ambiguity.

---

## 5. How to Run
```bash
# Requires Python 3.10+, Java (for ANTLR generation), and antlr4-4.9.2-complete.jar in parserAnalyzer/
pip install -r requirements.txt
python parserAnalyzer/run.py gen     # generates CompiledFiles/ (needs Java)
python parserAnalyzer/run.py test    # runs all unit & pipeline tests
streamlit run main.py                # launches Smart Home Studio GUI
```

---

## 6. Status *(last updated 2026-12-20, after v2 pivot & team task plan; Task B update appended)*

### Implemented and verified (v1 baseline — pre-pivot)
| Item | Evidence |
|---|---|
| `module/ASTUtils.py` (v1), `module/utilFunction.py` (v1), `module/Database.py` (v1) | 46 v1 semantic tests passed (before planned v2 FP refactor) |

### Written (v1) but NOT yet run (needs ANTLR 4.9.2 + Java locally)
| Item | What to do |
|---|---|
| `parserAnalyzer/Domus.g4`, `parserAnalyzer/run.py` | **Milestone 0 — DONE by Task B on 2026-12-20** (see "Task B Status"): v1 `gen` printed no errors/warnings; v1 baseline = 61 tests (46 semantic + 15 pipeline) all passed |
| `module/ASTGeneration.py`, `controller/getResponseForUser.py`, `main.py`, `parserAnalyzer/tests/test_pipeline.py` | **DONE for the v1 files above**; `main.py` additionally driven headlessly (Streamlit `AppTest`) against the v2 controller, see "Task B Status". Task C has not run it in a real browser yet |

### Planned v2 Improvisations & 3-Member Task Table *(Task A and Task C: NOT yet implemented. Task B: implemented, see "Task B Status" below)*

| Member | Role | Planned Deliverables | Owned Files |
|---|---|---|---|
| **Nguyễn Hưng (Task B)** | **Language UX, Normalizer, Grammar & "Names - Forms" Lead** | • Run Milestone 0 (`gen` + `test`) baseline check.<br>• Build deterministic `controller/normalizer.py` (casual phrases $\to$ canonical DSL, `HomeState`-aware multi-word auto-quoting, `"Did you mean...?"` error coaching).<br>• Update `Domus.g4` & `ASTGeneration.py` for `QUOTED_ID` (`"living room"`) & contextual keywords.<br>• Expand `test_pipeline.py` for casual English & multi-word names.<br>• Own the **"Names - Forms"** defense in presentation. | `controller/normalizer.py`<br>`controller/getResponseForUser.py`<br>`parserAnalyzer/Domus.g4`<br>`module/ASTGeneration.py`<br>`parserAnalyzer/tests/test_pipeline.py` |
| **Member 2 (Task A)** | **Functional Core, Engine & YAML Exporter Lead** | • Refactor `ASTUtils.py` & `utilFunction.py` to `@dataclass(frozen=True)` immutable AST/`HomeState` + `Ok`/`Err` Result pipeline (Python 3.10+ `match`/`case`).<br>• Implement all Lecture Slide 7 & 14 FP checkmarks (curried converters, rule closures, `filter`/`reduce`/`map`/`compose`/`any`/`all`, lazy generators).<br>• Add **Undo history stack** and non-destructive **What-If preview**.<br>• Build `module/Exporter.py` (Home Assistant YAML & JSON export).<br>• Update/expand `test_semantics.py` for FP, Undo, What-If & YAML. | `module/ASTUtils.py`<br>`module/utilFunction.py`<br>`module/Database.py`<br>`module/Exporter.py`<br>`parserAnalyzer/tests/test_semantics.py` |
| **Member 3 (Task C)** | **Smart Home Studio UI, Guided Builder & Demo Lead** | • Redesign `main.py` into a **No-Syntax Smart Home Studio**:<br>  1. Visual Configurator (Room/Device cards, Guided Rule Builder dropdowns, **What-If Slider**, **Undo** button).<br>  2. Casual Chat with clickable prompt chips.<br>  3. **Export YAML / JSON** tab.<br>• Add sidebar **"Inspector Mode (Under the Hood)"** toggle (Off by default) showing canonical DSL, AST, Scope bindings & FP diffs.<br>• Author 5-min demo script & presentation slides. | `main.py`<br>`README.md`<br>`PROJECT_SPEC.md`<br>*(Slides & Demo Script)* |

### Task B Status — Nguyễn Hưng *(updated 2026-12-21; polish rounds 2 and 3 appended)*

**How this was verified:** AI sandbox with Java 21 + the real `antlr-4.9.2-complete.jar` (saved as `parserAnalyzer/antlr4-4.9.2-complete.jar`) + `antlr4-python3-runtime==4.9.2`. Everything marked **Verified** was run *after the final edit* of the files concerned: `python parserAnalyzer/run.py gen` (from an emptied `CompiledFiles/`) then `python parserAnalyzer/run.py test`.

| Deliverable | File(s) | State |
|---|---|---|
| Milestone 0 on the **v1 baseline** | — | **Verified:** `gen` exit 0, no errors/warnings; 61 tests OK (46 semantic + 15 pipeline) |
| `QUOTED_ID` + contextual keywords | `parserAnalyzer/Domus.g4` | **Verified:** `gen` exit 0, no errors/warnings. Ad-hoc check (script not committed) with ANTLR `LL_EXACT_AMBIG_DETECTION` over 26 hostile sentences (`what is status of status`, `define actuator "on", "in", "as" in "to" as off`, contextual words in every slot…): **0 ambiguities**. Lexer: `status`→STATUS, `"status"`→QUOTED_ID, `statuses`→ID, `"on"`→QUOTED_ID |
| Visitor for names | `module/ASTGeneration.py` (`visitEntityName`) | **Verified** by the pipeline tests |
| Casual → canonical normalizer, `Vocabulary`, "Did you mean…?" coaching, Names-Forms helpers (`canonical_name`, `to_dsl_name`, `display_name`, `is_valid_name`). **Round 2:** `status of <room>` after `check` / `what's` / `whats` / `tell me`; then-less rules no longer split at a device named like an action verb (`kitchen switch`). **Round 3:** `show|view|display [me] status of <room>`; a room-less verb-named device right after a comparison operator (`fan == switch`) no longer splits the rule | `controller/normalizer.py` | **Verified** |
| Controller: canonical-first parse → normalizer fallback; friendly error coaching; reply/debug contract below | `controller/getResponseForUser.py` | **Verified** |
| Tests | `parserAnalyzer/tests/test_pipeline.py` | **Verified:** the 15 v1 baseline tests are kept **byte-identical** at the top of the file; Task B tests are appended |

**Test run (exact, after final edit, 2026-12-21):** `python parserAnalyzer/run.py gen` → exit 0, no ANTLR errors/warnings; `python parserAnalyzer/run.py test` → `Ran 216 tests in 0.127s … OK (skipped=1)` (215 OK, 0 FAIL, 0 ERROR). The 1 skip is `MissingAntlrTests`, which only applies *before* `gen`; it was re-run separately with `CompiledFiles/` emptied, after the final edit, and passed. Breakdown: 46 `test_semantics` OK · 15 baseline pipeline OK (9 `ValidSentenceTests` + 6 `RejectedInputTests`) · 154 Task B tests OK (+ the 1 skipped), of which 23 are round 2 (`StatusLeadTests` 6, `ActionVerbNamedDeviceTests` 10, `StatusAndSwitchEndToEndTests` 7) and 17 are round 3 (`ShowStatusLeadTests` 6, `RightHandVerbNamedDeviceTests` 7, `ShowStatusAndRhsEndToEndTests` 4). Re-check of the regenerated parser with ANTLR `LL_EXACT_AMBIG_DETECTION` (same 26 hostile sentences): 0 ambiguities.

**Mutation checks:** round 1: 13/13 realistic mutants killed (name canonicalization, scope/technical-message/`error_source`/`stage` fields, canonical-first path, fallback wording). Round 2: 12/12 killed on the four new leads, lead ordering and both skip rules of the rule splitter (one survivor, "splits at the last verb instead of the first", exposed a missing test; added and killed). Round 3: 18/18 killed: the four `show/view/display … status of` leads, lead ordering, every clause of the new operator-preceded skip (removed, `>= 1` instead of `== 1`, no device check, no operator check, wrong token offset) and 7 round-2 mutants re-run because the splitter changed.

**Round 2 no-regression check (run):** the normalizer before and after the change was compared on 257 distinct sentences (every sentence-like literal in `test_pipeline.py` plus probes) across 3 vocabularies = 771 comparisons; 733 identical, 38 differ, **all 38 inside the two intended families** (`status of <room>` leads and `<device named like a verb>` rules). `check kitchen status`, `check status` (unique device named `status`) and `what is status of status` are unchanged.

**Round 3 no-regression check (run):** same method, 306 distinct sentences × 5 vocabularies = 1530 comparisons of the normalizer before/after: 1447 identical, 83 differ, **0 outside the two intended families** (69 `show|view|display … status of` phrases, 14 rules with a verb-named device after an operator). `show kitchen status`, `show status`, `show devices`, `show house` and the rest of the show/query forms are unchanged.

**File boundary check (run):** only `Domus.g4`, `ASTGeneration.py`, `normalizer.py`, `getResponseForUser.py`, `test_pipeline.py` (and this spec) changed; rounds 2 and 3 touched only `normalizer.py`, `test_pipeline.py` and this spec. `module/utilFunction.py`, `module/ASTUtils.py`, `module/Database.py`, `main.py`, `run.py`, `requirements.txt`, `_paths.py`, `test_semantics.py` are byte-identical to the v1 baseline (md5-compared). Names helpers live in `controller/normalizer.py`; friendly-error coaching lives in `controller/getResponseForUser.py`. (An earlier hand-off briefly contained `module/names.py`, `controller/coach.py`, `test_names.py`, `test_normalizer.py`, `test_coach.py`. **Delete them if you copied them**; they are folded into the files above.)

**NOT verified / known limits**
- `streamlit run main.py` in a real browser. Only Streamlit's headless `AppTest` was used: 10 casual/canonical/failing turns rendered with no exception and the right error/warning widgets.
- Interop with Task A's v2 engine (frozen AST, `Ok`/`Err`, `HomeState`): it does not exist yet. Compatibility is with the **current** `ASTUtils.py`/`utilFunction.py` only.
- The normalizer is a fixed phrase table, not NLP: unusual phrasings get the "didn't understand" reply with runnable suggestions.
- A then-less rule treats a verb-named word (e.g. a device called `switch`) as part of the **condition** when it is followed by a comparison operator, completes an exact declared room/device pair (`kitchen switch`), or directly follows an operator and names a device that exists in exactly one room (`fan == switch`). A room-less name that exists in **several** rooms is deliberately not guessed: the user gets coaching, and writing the room or using `then` resolves it.

**Behaviour notes (v1 compatibility)**
- Canonical DSL is always parsed first, so v1 syntax cannot regress.
- Casual extras: `please/the/a/an/my` ignored, trailing `? . !` ignored, `20 C` / `80 °F` / `10 minutes` accepted, `turn on|off`, `make|change <dev> …` (auto `simulate` for sensors / `set` for actuators), `if|whenever … turn on …`, `check <room>`, `how hot is …`, `list devices`, `show house`.
- Bare `add fan in kitchen` creates an **actuator that starts off**; a **sensor must be given a value** (`at 20C`) or the user is coached.
- In an **empty house**, any sentence that needs a room/device returns a `syntax`-stage coaching reply ("add a room first…"); this keeps the v1 rejection tests valid.
- Reserved words (cannot be names unless quoted): `define set simulate when then in as to what is of show on off true false`. Contextual words are legal names: `sensor actuator status devices rules symbol table celsius fahrenheit seconds minutes`. Quoted names: letter/underscore first, then letters/digits/space/`_`/`-`. `"Living Room"`, `living room`, `living_room`, `living__room`, `living-room` all become the single internal key `living_room`.

#### Reply dict returned by `get_response_for_user(text, env) -> dict` (contract for Task C)
Never raises. Keys are **additive over v1** (all v1 keys keep their meaning).

```text
success : {"ok": True, "op": "<OpClass>", "message": str, ...op-specific keys
           (declared | changed, value, triggered | rule | room, devices | device, value | rules | symbols),
           "debug": DEBUG}
failure : {"ok": False,
           "stage": "syntax" | "semantic" | "internal",
           "error_type": "Syntax Error" | "Scope Error" | "Type Error" | "Mutability Error" | "Internal Error",
           "message": str,          # plain language, safe to show a homeowner
           "suggestions": [str],    # runnable sentences -> render as clickable chips (may be [])
           "detail": str,           # technical text (v1 UI prints it for syntax errors)
           "debug": DEBUG}
```
`DEBUG` always contains **exactly** these keys (value `None` when not applicable) — for the hidden Inspector toggle:

| key | meaning |
|---|---|
| `raw_input` | what the user typed, untouched |
| `canonical_dsl` | canonical sentence that was parsed (`None` if nothing parsed) |
| `normalized` | `True` if casual English had to be rewritten |
| `pattern` | `add` \| `mutate` \| `rule` \| `query` \| `show` (normalizer pattern) or `None` |
| `ast_repr` | readable dump of the `Op` tree, e.g. `MutateOp(verb='set', room='kitchen', device='fan', expr=BoolLit(value=True))` (`None` if no AST) |
| `stage` | `executed` \| `syntax` \| `semantic` \| `internal` |
| `error_type` | same label as the reply (`None` on success) |
| `error_source` | `engine` (Stage 5 raised) \| `normalizer` (stopped before the engine; `technical_message` is engine-style wording) \| `internal` |
| `technical_message` | original engine/parser wording, e.g. `kitchen.temp is a read-only sensor. Use 'simulate' to change it.` |
| `parser_message` | ANTLR's message for the text *as typed* when it did not parse (explains why normalization ran) |
| `coaching` | coaching kind: `not_understood, typo_verb, incomplete, bad_name, missing_unit, rule_action, unknown_room, unknown_device, ambiguous, empty_house, mutability, type, scope, error` |

Real examples (captured from the running pipeline, house = `kitchen.temp` sensor, `kitchen.fan` actuator, `bedroom.ac`):

*Success* — input `"  Turn ON Kitchen Fan!  "`
```json
{
  "ok": true,
  "op": "MutateOp",
  "changed": "kitchen.fan",
  "value": "on",
  "triggered": [],
  "message": "kitchen.fan is now on.",
  "debug": {
    "raw_input": "  Turn ON Kitchen Fan!  ",
    "canonical_dsl": "set kitchen fan to on",
    "normalized": true,
    "pattern": "mutate",
    "ast_repr": "MutateOp(verb='set', room='kitchen', device='fan', expr=BoolLit(value=True))",
    "stage": "executed",
    "error_type": null,
    "error_source": null,
    "technical_message": null,
    "parser_message": "line 1, column 1: mismatched input 'turn' expecting {'define', 'set', 'simulate', 'when', 'what', 'show'}",
    "coaching": null
  }
}
```
*Engine error, not swallowed* — input `turn on kitchen temp`
```json
{
  "ok": false,
  "stage": "semantic",
  "error_type": "Mutability Error",
  "message": "Kitchen Temp is a read-only sensor, so it can't be set directly. Use the What-If slider, or try: make kitchen temp 30C",
  "suggestions": [
    "make kitchen temp 30C"
  ],
  "detail": "kitchen.temp is a read-only sensor. Use 'simulate' to change it.",
  "debug": {
    "raw_input": "turn on kitchen temp",
    "canonical_dsl": "set kitchen temp to on",
    "normalized": true,
    "pattern": "mutate",
    "ast_repr": "MutateOp(verb='set', room='kitchen', device='temp', expr=BoolLit(value=True))",
    "stage": "semantic",
    "error_type": "Mutability Error",
    "error_source": "engine",
    "technical_message": "kitchen.temp is a read-only sensor. Use 'simulate' to change it.",
    "parser_message": "line 1, column 1: mismatched input 'turn' expecting {'define', 'set', 'simulate', 'when', 'what', 'show'}",
    "coaching": "mutability"
  }
}
```
*Caught by the normalizer* — input `turn on bedrom ac`
```json
{
  "ok": false,
  "stage": "semantic",
  "error_type": "Scope Error",
  "message": "I don't see a room called \"bedrom\". Did you mean \"bedroom\"?",
  "suggestions": [
    "turn on bedroom ac"
  ],
  "detail": "Room 'bedrom' is not declared.",
  "debug": {
    "raw_input": "turn on bedrom ac",
    "canonical_dsl": null,
    "normalized": false,
    "pattern": null,
    "ast_repr": null,
    "stage": "semantic",
    "error_type": "Scope Error",
    "error_source": "normalizer",
    "technical_message": "Room 'bedrom' is not declared.",
    "parser_message": "line 1, column 1: mismatched input 'turn' expecting {'define', 'set', 'simulate', 'when', 'what', 'show'}",
    "coaching": "unknown_room"
  }
}
```
*Syntax fallback* — input `hello domus bake me a pizza`
```json
{
  "ok": false,
  "stage": "syntax",
  "error_type": "Syntax Error",
  "message": "Sorry, I didn't understand that. Here are a few things you can say:",
  "suggestions": [
    "turn on kitchen fan",
    "check kitchen",
    "if kitchen temp > 80F turn on kitchen fan"
  ],
  "detail": "line 1, column 1: mismatched input 'hello' expecting {'define', 'set', 'simulate', 'when', 'what', 'show'}",
  "debug": {
    "raw_input": "hello domus bake me a pizza",
    "canonical_dsl": null,
    "normalized": false,
    "pattern": null,
    "ast_repr": null,
    "stage": "syntax",
    "error_type": "Syntax Error",
    "error_source": "normalizer",
    "technical_message": "line 1, column 1: mismatched input 'hello' expecting {'define', 'set', 'simulate', 'when', 'what', 'show'}",
    "parser_message": "line 1, column 1: mismatched input 'hello' expecting {'define', 'set', 'simulate', 'when', 'what', 'show'}",
    "coaching": "not_understood"
  }
}
```

#### Open items for teammates (Task B → A / C) — please confirm
1. **`run_command(history, raw_text)` ownership.** It must run the normalizer + ANTLR, so Task B proposes to expose it from `controller/getResponseForUser.py`, wrapping Task A's pure `step(state, op)`. Already available and state-free: `compile_command(text, vocab) -> (op, debug) | (None, reply)`. Until `step` exists, `get_response_for_user(text, env)` works on the v1 engine.
2. **Task A — keep stable** (the coach reads them): error classes `ScopeError`, `MutabilityError`, `DomusTypeError` with `.label`/`.message`; Op attributes `verb, kind, names, room, device, cond, expr`; `str(expr)` printing literals like `20C`. Please add structured fields to errors (operand types/texts, offending name) so the two regexes in `getResponseForUser._type` can be deleted.
3. **Task A — `HomeState` adapter:** only `vocabulary_from_env(env)` in `getResponseForUser.py` must change; it needs rooms → devices with `kind` and `dtype`.
4. **Task C:** render `reply["suggestions"]` as chips and `reply["debug"]` in Inspector Mode; use `display_name()` (from `controller.normalizer`) for labels (the v1 sidebar shows the raw key `living_room`). README example `turn on bedrom fan` → "living room" is not what the code does: it suggests the closest declared room (e.g. `bedroom`) or says it can't find the room.

### Shared Interface Contract (to avoid merge conflicts)
- **Task B $\to$ Task A:** Normalizer produces canonical DSL (so all inputs pass through ANTLR $\to$ frozen `Op` AST), and `getResponseForUser` reads `HomeState` cleanly for multi-word auto-quoting and typo coaching.
- **Task B $\to$ Task C:** `get_response_for_user(text, env) -> reply_dict` — exact shape and `debug` schema in "Task B Status" above.
- **Task A $\to$ Task C:** Pure facade functions:
  - `run_command(history, raw_text) -> (new_history, reply_dict)`
  - `preview_what_if(state, room, sensor, value) -> (preview_state, fired_events)`
  - `export_home_assistant_yaml(state) -> yaml_str`

---

## 7. Test Inventory
- `test_semantics.py` (46 v1 tests; expanding for v2): unit coercion, declarations, mutability, dimensional types, scope, reactive rules, persistence; v2 will add FP purity/immutability, Undo stack, What-If non-mutation, and YAML export tests.
- `test_pipeline.py` (15 v1 tests, skipped until `gen`; expanding for v2): formal DSL, case-insensitivity, arithmetic, rejections; v2 will add casual English normalizer, `QUOTED_ID` multi-word names, contextual words, and error coaching tests.

## 8. Notes for AI Collaborators (Claude / Teammates)
- Python version is **3.10+**. Use `@dataclass(frozen=True)`, `match`/`case`, and explicit type unions (`Ok | Err`).
- Keep POPL concepts **out of default user-facing copy** (`"House Overview"` instead of `"symbol table"`, helpful suggestions instead of raw `"Scope Error"`), while populating `reply["debug"]` cleanly for Inspector Mode.
- Do not break existing v1 canonical syntax in `Domus.g4`—treat it as the verified canonical target behind the normalizer and UI builder.
- Never mark ANTLR or v2 features "Verified" until `run.py gen`, `run.py test`, and `streamlit run main.py` have actually been executed.

## 9. Changelog
- **2026-12-21 (Task B, polish round 3)** — `controller/normalizer.py`: added the leads `show|view|display [me] status of` (QUERY_LEADS stays longest-first) and a third skip rule in the then-less rule splitter (a verb-named word directly after a comparison operator that names a device in exactly one room is part of the condition). Both known limits listed after round 2 are closed. `parserAnalyzer/tests/test_pipeline.py`: +17 tests (`ShowStatusLeadTests`, `RightHandVerbNamedDeviceTests`, `ShowStatusAndRhsEndToEndTests`). Verified after the final edit: `gen` exit 0 with no warnings; `run.py test` → 216 tests, 215 OK, 1 skipped (`MissingAntlrTests`, run separately: OK); 46 semantic + 15 baseline pipeline unchanged and passing. No changes to Task A/C files, `Domus.g4`, `ASTGeneration.py` or `getResponseForUser.py`.
- **2026-12-21 (Task B, polish round 2)** — `controller/normalizer.py`: added the leads `check|what's|whats|tell me … status of` (QUERY_LEADS stays longest-first) and made the then-less rule splitter skip verb-named devices (`kitchen switch`, `switch == on`) while still splitting at the first real action verb; `parserAnalyzer/tests/test_pipeline.py`: +23 tests (`StatusLeadTests`, `ActionVerbNamedDeviceTests`, `StatusAndSwitchEndToEndTests`). Verified after the final edit: `gen` exit 0 with no warnings; `run.py test` → 199 tests, 198 OK, 1 skipped (`MissingAntlrTests`, run separately: OK); 46 semantic + 15 baseline pipeline unchanged and passing. No changes to Task A/C files, `Domus.g4`, `ASTGeneration.py` or `getResponseForUser.py`.
- **2026-12-20 (Task B)** — Ran Milestone 0 for real (v1: `gen` clean, 61/61 tests). Implemented `controller/normalizer.py`, rewrote `controller/getResponseForUser.py` (canonical-first, normalizer fallback, friendly coaching, `suggestions` + `debug` contract), upgraded `Domus.g4` (`QUOTED_ID`, `entityName`, contextual keywords) and `ASTGeneration.py` (`visitEntityName`), extended `test_pipeline.py` (v1 baseline kept byte-identical). Final run: 176 tests OK, 1 skipped (`MissingAntlrTests`, run separately: OK). Removed out-of-boundary files from an earlier hand-off (`module/names.py`, `controller/coach.py`, `test_names.py`, `test_normalizer.py`, `test_coach.py`).
- **2026-12-20** — Strategic pivot to **DOMUS 2.0** ("MySQL analogy" zero-memorization configurator + Home Assistant YAML export), added Python 3.10+ FP Checkmarks (Course Slides 7 & 14), formalized "Names - Forms" policy (Slides 5–9), and finalized 3-member Task A/B/C split (User = Task B).
- **2026-11-26** — Added `README.md`.
- **2026-11-26** — Initial v1 implementation: grammar, semantic layer (tested), visitor, controller, Streamlit GUI, tests, Sections 3–9.