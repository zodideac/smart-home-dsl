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
PPL_project/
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

## 6. Status *(last updated 2026-12-20, after v2 pivot & team task plan)*

### Implemented and verified (v1 baseline — pre-pivot)
| Item | Evidence |
|---|---|
| `module/ASTUtils.py` (v1), `module/utilFunction.py` (v1), `module/Database.py` (v1) | 46 v1 semantic tests passed (before planned v2 FP refactor) |

### Written (v1) but NOT yet run (needs ANTLR 4.9.2 + Java locally)
| Item | What to do |
|---|---|
| `parserAnalyzer/Domus.g4`, `parserAnalyzer/run.py` | **Milestone 0:** Run `python parserAnalyzer/run.py gen` and verify zero ANTLR warnings |
| `module/ASTGeneration.py`, `controller/getResponseForUser.py`, `main.py`, `parserAnalyzer/tests/test_pipeline.py` | Run `python parserAnalyzer/run.py test` after `gen` to verify the 15 baseline pipeline tests before v2 edits |

### Planned v2 Improvisations & 3-Member Task Table *(NOT yet implemented)*

| Member | Role | Planned Deliverables | Owned Files |
|---|---|---|---|
| **Nguyễn Hưng (Task B)** | **Language UX, Normalizer, Grammar & "Names - Forms" Lead** | • Run Milestone 0 (`gen` + `test`) baseline check.<br>• Build deterministic `controller/normalizer.py` (casual phrases $\to$ canonical DSL, `HomeState`-aware multi-word auto-quoting, `"Did you mean...?"` error coaching).<br>• Update `Domus.g4` & `ASTGeneration.py` for `QUOTED_ID` (`"living room"`) & contextual keywords.<br>• Expand `test_pipeline.py` for casual English & multi-word names.<br>• Own the **"Names - Forms"** defense in presentation. | `controller/normalizer.py`<br>`controller/getResponseForUser.py`<br>`parserAnalyzer/Domus.g4`<br>`module/ASTGeneration.py`<br>`parserAnalyzer/tests/test_pipeline.py` |
| **Member 2 (Task A)** | **Functional Core, Engine & YAML Exporter Lead** | • Refactor `ASTUtils.py` & `utilFunction.py` to `@dataclass(frozen=True)` immutable AST/`HomeState` + `Ok`/`Err` Result pipeline (Python 3.10+ `match`/`case`).<br>• Implement all Lecture Slide 7 & 14 FP checkmarks (curried converters, rule closures, `filter`/`reduce`/`map`/`compose`/`any`/`all`, lazy generators).<br>• Add **Undo history stack** and non-destructive **What-If preview**.<br>• Build `module/Exporter.py` (Home Assistant YAML & JSON export).<br>• Update/expand `test_semantics.py` for FP, Undo, What-If & YAML. | `module/ASTUtils.py`<br>`module/utilFunction.py`<br>`module/Database.py`<br>`module/Exporter.py`<br>`parserAnalyzer/tests/test_semantics.py` |
| **Member 3 (Task C)** | **Smart Home Studio UI, Guided Builder & Demo Lead** | • Redesign `main.py` into a **No-Syntax Smart Home Studio**:<br>  1. Visual Configurator (Room/Device cards, Guided Rule Builder dropdowns, **What-If Slider**, **Undo** button).<br>  2. Casual Chat with clickable prompt chips.<br>  3. **Export YAML / JSON** tab.<br>• Add sidebar **"Inspector Mode (Under the Hood)"** toggle (Off by default) showing canonical DSL, AST, Scope bindings & FP diffs.<br>• Author 5-min demo script & presentation slides. | `main.py`<br>`README.md`<br>`PROJECT_SPEC.md`<br>*(Slides & Demo Script)* |

### Shared Interface Contract (to avoid merge conflicts)
- **Task B $\to$ Task A:** Normalizer produces canonical DSL (so all inputs pass through ANTLR $\to$ frozen `Op` AST), and `getResponseForUser` reads `HomeState` cleanly for multi-word auto-quoting and typo coaching.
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
- **2026-12-20** — Strategic pivot to **DOMUS 2.0** ("MySQL analogy" zero-memorization configurator + Home Assistant YAML export), added Python 3.10+ FP Checkmarks (Course Slides 7 & 14), formalized "Names - Forms" policy (Slides 5–9), and finalized 3-member Task A/B/C split (User = Task B).
- **2026-11-26** — Added `README.md`.
- **2026-11-26** — Initial v1 implementation: grammar, semantic layer (tested), visitor, controller, Streamlit GUI, tests, Sections 3–9.