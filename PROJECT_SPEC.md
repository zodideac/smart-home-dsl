# Project Specification: DOMUS 2.0 — A Human-First Smart-Home Studio Built on a Functional Core & ANTLR4

> **Integrated build** — `5348d84` combines the language controller, immutable engine and Studio UI. See the [Task C checklist](docs/task-c-status.md) and [test inventory](#7-test-inventory).

> **For teammates and other AIs:** read Section 6 (Status) first. After you change anything, update
> Section 6 and add a line to Section 9 (Changelog). Do not mark something "Verified" unless you ran it.

## 1. Project Overview & Academic Alignment
We are building **DOMUS 2.0**, a Smart-Home Automation Configurator, Simulator, and Chatbot built for a **Principles of Programming Languages (PPL)** course project (HCMIU / VNU-HCMC).

### Visual configuration and Chat

A homeowner can select a sensor, threshold and action or type `if kitchen temp > 80F turn on kitchen fan`. Both paths use the same language checks. What-If previews the result before saving. Inspector Mode exposes the language pipeline on demand. Export produces Home Assistant configuration drafts for supported rules.

### Architecture: 5-Stage Pipeline + Functional Core
1. **Stage 1 — Friendly Input & Normalization (`main.py`, `controller/normalizer.py`, `controller/getResponseForUser.py`):**
   - Accepts either **Visual Builder actions** or **Casual English / Canonical DSL** sentences.
   - `compile_command` tries the trimmed, lowercased DSL first. On a syntax failure, `normalize` uses the current vocabulary to resolve names and rewrite a supported phrase for a second parse, or returns coaching.
2. **Stage 2 — Lexical Analysis (`DomusLexer.py` via ANTLR4):**
   - Tokenizes normalized input; supports standard `ID`, **`QUOTED_ID`** (`"living room"`), and contextual/reserved keywords.
3. **Stage 3 — Syntax Analysis (`DomusParser.py` via ANTLR4):**
   - Builds the Parse Tree from `Domus.g4`. Custom error listener triggers helpful user guidance instead of raw stack traces.
4. **Stage 4 — AST Generation (`module/ASTGeneration.py` & `module/ASTUtils.py`):**
   - Subclasses `DomusVisitor` to strip syntactic filler and construct **immutable (`@dataclass(frozen=True)`) AST `Op` nodes** (`DeclareOp`, `MutateOp`, `RuleOp`, `QueryOp`, `ShowOp`).
5. **Stage 5 — Functional Core, Semantic Verification & Imperative Shell (`module/utilFunction.py`, `module/Exporter.py`, `module/Database.py`):**
   - **Functional Core (Python 3.10+ FP Checkmarks aligned with Course Slides 7 & 14):**
     - **Immutable data.** `step(state, op)` returns `Ok((next_state, reply))` or `Err(error)`. The reply for a mutation includes `triggered` events.
     - **Pure Functions & Recursion:** Pure `eval_expr(state, expr)` using structural pattern matching (`match`/`case`) and recursive `extract_refs(expr)`.
     - **First-Class & Higher-Order Functions:** Reactive `when` rules compile into closures `(predicate: State -> bool, transform: State -> State)`.
     - **Function forms.** `check_scope` finds the first lookup error with `filter`. Checks compose with `.then()`. `fire_rules` uses `reduce` in registration order, carrying forward the state, latches and events. `convert_unit(from_u)(to_u)(value)` converts units.
     - **Lazy evaluation.** Scope checks consume lookups on demand. Studio computes the visible state diff when a command finishes.

   - **Semantic Guards & Coercion:** Static room-level scoping, dimensional type checking (`Temp + Time` rejected before state changes), hardware mutability (`sensor` vs `actuator`), implicit unit normalization (`F -> C`, `m -> s`).
   - **Imperative shell.** Studio selects the state to commit. `Environment.commit` saves it via `Database.save` before replacing the current history. Streamlit renders results and offers downloads from the pure exporter.

### Course Alignment: "Names - Forms" (Lecture Slides 5–9, 14–27)
- **Name Forms:** Standard `[a-zA-Z_][a-zA-Z0-9_]*` **plus** `QUOTED_ID` (`"living room"`); internal canonicalization collapses whitespace and underscores (`"living room"` $\equiv$ `living_room`).
- **Length & Case Sensitivity:** Unlimited significant length (descriptive names encouraged); **case-insensitive** for non-programmer usability.
- **Special Words (Reserved Words vs. Keywords):** Command verbs/connectors (`define`, `set`, `simulate`, `when`, `then`, `in`, `as`, `to`, `on`, `off`, `true`, `false`) are reserved to avoid ANTLR ambiguity; contextual words or quoted names (`"status light"`, `"table"`) allow natural device naming.
- **Binding & Scope:** Static room-level lexical namespace (`kitchen.temp` vs `bedroom.temp` do not collide). Hardware kind (`sensor`/`actuator`) and unit dimension (`Temp`/`Time`/`Bool`) bind at declaration time; device values rebind functionally via new immutable `HomeState` snapshots at execution time.

---

## 2. Project Directory Layout

| Path | Responsibility |
|---|---|
| `main.py`, `ui/studio.py` | Streamlit navigation, per-session log, preview, commit, reset and Undo |
| `ui/home.py`, `ui/rules.py` | Device forms, switches, automation builder, rule removal and What-If |
| `ui/chat.py`, `ui/language.py`, `ui/export.py` | Suggestions, Inspector, name helpers and downloads |
| `controller/getResponseForUser.py`, `controller/normalizer.py` | Command pipeline, vocabulary, casual phrases and coaching |
| `parserAnalyzer/Domus.g4`, `parserAnalyzer/CompiledFiles/` | Grammar and generated ANTLR 4.9.2 lexer, parser and visitor |
| `module/ASTGeneration.py`, `module/ASTUtils.py` | Parse tree visitor, frozen expressions and operations |
| `module/utilFunction.py` | Type and scope checks, evaluation, rule firing, HomeState, History and Environment |
| `module/Database.py`, `module/Exporter.py` | Local JSON persistence and Home Assistant YAML/JSON drafts |
| `parserAnalyzer/run.py`, `parserAnalyzer/tests/`, `tests/ui/` | Parser generation, engine and controller tests, separate UI suite |
| `requirements.txt`, `README.md`, `docs/` | Dependencies, setup, demo, slides and implementation notes |

`domus_state.json` stores rooms, devices and rules. Loading recomputes the rule latches from current readings. Session logs and Undo points live in memory.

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

### Rejected inputs for the demonstration

Start with a temperature sensor `kitchen.temp`, a fan `kitchen.fan` and an actuator `bedroom.ac`.

| Input | Inspector source | Expected result |
|---|---|---|
| `hello domus bake me a pizza` | normalizer | Syntax Error with example commands |
| `if kitchen temp > 20C + 5m turn on fan` | engine | Type Error for adding temperature and time |
| `simulate kitchen temp as on` | engine | Type Error for a Boolean reading on a temperature sensor |
| `turn on kitchen temp` | engine | Mutability Error with a suggested simulation |
| `turn on bedrom ac` | normalizer | Scope Error with the suggestion `turn on bedroom ac` |

## 4. Design Decisions

- Python 3.10+ supports structural pattern matching. The ANTLR 4.9.2 lexer puts keywords before `ID`. The grammar requires `EOF` after one sentence.
- Expressions use Celsius and seconds internally. The engine converts Fahrenheit before arithmetic and rejects mixed dimensions.
- Registration evaluates the condition to set its initial latch. A simulation fires a rule only on a false-to-true transition. Later rules see the effects of earlier rules in the same pass. A direct `set` skips this pass.
- Preview computes a candidate state. Applying the reading evaluates the command again and commits the result. Undo restores the previous immutable state, including each rule’s latch.
- Home Assistant export supports strict numeric sensor thresholds and constant Boolean actions. One unsupported rule blocks both formats.

## 5. How to Run

From the repository root in PowerShell, use Python 3.10 or later. The generated parser is included. Regeneration uses Java and the bundled JAR.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe parserAnalyzer/run.py gen
.\.venv\Scripts\python.exe parserAnalyzer/run.py test
.\.venv\Scripts\python.exe -m unittest discover -s tests/ui -v
.\.venv\Scripts\python.exe -m streamlit run main.py --server.address localhost
```

## 6. Status

### Team responsibilities and integration

| Member | Delivered functionality | Main files |
|---|---|---|
| Nguyễn Hưng (Task B) | Grammar, name handling, normalizer, coaching and controller diagnostics | `controller/`, `parserAnalyzer/Domus.g4`, `module/ASTGeneration.py`, `test_pipeline.py` |
| Member 2 (Task A) | Immutable AST and state, pure execution, history, export and migration of Studio to the functional core | `module/`, `controller/getResponseForUser.py`, `ui/studio.py`, `ui/export.py`, `test_semantics.py`, `test_facades.py` |
| Member 3 (Task C) | Dashboard, rule builder, What-If, Undo, Chat, Inspector, export page, UI tests and demo materials | `main.py`, `ui/`, `tests/ui/`, `README.md`, `PROJECT_SPEC.md`, `docs/` |

### Task C Status — Smart Home Studio

The Studio branch at `325a2f2` supplied the UI and its Task B integration. Commit `dbb6551` moved Studio to the functional core. The integrated build at `5348d84` includes both changes.

- **Dashboard and Automation.** Forms use `canonical_name`, `is_valid_name` and `to_dsl_name`. Labels use `display_name`. Confirmed removal checks the rule index and text, then calls `step` with `DeleteRuleOp`. Chat has no deletion production.
- **Chat and Inspector.** Chat passes the original text to the controller, presents coaching and renders suggestions as clickable chips. Inspector defaults to off. Studio supplements controller diagnostics with device bindings and state changes.
- **What-If, Undo and Export.** Preview leaves the session’s undo points intact. Each session retains up to 30 changes and refuses a stale Undo. The Export page calls the shared exporter for YAML and JSON.

See the [delivery checklist](docs/task-c-status.md), [demo script](docs/demo-script.md) and [presentation](docs/DOMUS-Studio.pptx). Section 7 records the integrated test run.

### Task B verification history

The following results describe Task B at `3cac1c9` before the functional core migration. Section 7 covers the merged application.

#### Nguyễn Hưng *(updated 2026-12-21; polish rounds 2 and 3 appended)*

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

#### Current language limits

The normalizer recognizes a fixed set of phrases. Unrecognized input gets coaching and example commands.

- A then-less rule treats a verb-named word (e.g. a device called `switch`) as part of the **condition** when it is followed by a comparison operator, completes an exact declared room/device pair (`kitchen switch`), or directly follows an operator and names a device that exists in exactly one room (`fan == switch`). A room-less name that exists in **several** rooms is deliberately not guessed: the user gets coaching, and writing the room or using `then` resolves it.

**Behaviour notes (v1 compatibility)**
- The controller tries canonical DSL before casual interpretation. The grammar accepts declaration, mutation, rule, query and show statements. Use Automation for rule removal.
- Casual extras: `please/the/a/an/my` ignored, trailing `? . !` ignored, `20 C` / `80 °F` / `10 minutes` accepted, `turn on|off`, `make|change <dev> …` (auto `simulate` for sensors / `set` for actuators), `if|whenever … turn on …`, `check <room>`, `how hot is …`, `list devices`, `show house`.
- Bare `add fan in kitchen` creates an **actuator that starts off**; a **sensor must be given a value** (`at 20C`) or the user is coached.
- In an empty house, casual references can receive `empty_house` coaching. A syntactically valid DSL reference reaches the engine for scope checks.
- Reserved words (cannot be names unless quoted): `define set simulate when then in as to what is of show on off true false`. Contextual words are legal names: `sensor actuator status devices rules symbol table celsius fahrenheit seconds minutes`. Quoted names: letter/underscore first, then letters/digits/space/`_`/`-`. `"Living Room"`, `living room`, `living_room`, `living__room`, `living-room` all become the single internal key `living_room`.

#### Controller reply contract

`run_command(history, text)` returns a history and a reply. `get_response_for_user(text, env)` also commits a changed history and returns the reply alone. Studio handles its own commit and can report `stage="storage"` on save failure.

```text
success : {"ok": True, "op": "<OpClass>", "message": str, ...op-specific keys
           (declared | changed, value, triggered | rule | room, devices | device, value | rules | symbols),
           "debug": DEBUG}
failure : {"ok": False,
           "stage": "syntax" | "semantic" | "internal",
           "error_type": "Syntax Error" | "Scope Error" | "Type Error" | "Mutability Error" | "Rule Error" | "Error" | "Internal Error",
           "message": str,          # plain language, safe to show a homeowner
           "suggestions": [str],    # runnable sentences -> render as clickable chips (may be [])
           "detail": str,           # technical diagnostic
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
| `error_source` | `engine` (Stage 5 returned Err) \| `normalizer` (stopped before the engine; `technical_message` is engine-style wording) \| `internal` |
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

### Shared interface contract

| Function | Input and result | Studio usage |
|---|---|---|
| `controller.getResponseForUser.run_command(history, text)` | Returns `(next_history, reply)`. Rejected commands and queries return the original history. | `Studio.run` commits a successful change. `Studio.preview` returns the reply and a snapshot of the candidate home. |
| `module.utilFunction.preview_what_if(state, room, sensor, value)` | Takes an expression such as `UnitLit(30, "C")` and returns `Ok((preview_state, fired_events))` or `Err(error)`. | Available to Python callers. The slider uses the text command path through `run_command`. |
| `Environment.commit(history)` | Writes the current state to JSON, then assigns the history. | Studio saves before recording an Undo point. |
| `module.Exporter.home_assistant_automations(state)` | Returns `Ok(automations)` or the first `Err`. | Studio checks support before calling `export_home_assistant_yaml` or `export_home_assistant_json`. |

## 7. Test Inventory

Verification of `5348d84` on 2026-12-25 used the project virtual environment.

| Suite | Coverage | Result |
|---|---|---|
| `parserAnalyzer/run.py gen` | ANTLR 4.9.2 generation | Successful |
| `parserAnalyzer/run.py test` | Semantics, parser, normalizer, controller, history and export | 282 passed, 1 conditional skip |
| `test_pipeline.MissingAntlrTests` | Startup error when generated parser files are absent | 1 passed separately in an isolated copy |
| `unittest discover -s tests/ui -v` | Studio session logic, Chat and Streamlit AppTest | 17 passed |

Together these runs cover 300 distinct tests. The Streamlit health endpoint returned HTTP 200. Live Home Assistant import and presentation timing remain unverified.

## 8. Notes for AI Collaborators (Claude / Teammates)
- Python version is **3.10+**. Use `@dataclass(frozen=True)`, `match`/`case`, and explicit type unions (`Ok | Err`).
- Keep POPL concepts **out of default user-facing copy** (`"House Overview"` instead of `"symbol table"`, helpful suggestions instead of raw `"Scope Error"`), while populating `reply["debug"]` cleanly for Inspector Mode.
- Do not break existing v1 canonical syntax in `Domus.g4`—treat it as the verified canonical target behind the normalizer and UI builder.
- Never mark ANTLR or v2 features "Verified" until `run.py gen`, `run.py test`, and `streamlit run main.py` have actually been executed.

## 9. Changelog
- **2026-12-25 (Task C)** — Documented the integrated Studio at `5348d84`, the API migration in `dbb6551`, persistence, session Undo and the combined test results.
- **2026-12-21 (Task C)** — Added Dashboard, Automation, What-If, Undo, export and demo materials. Integrated Task B name helpers, suggestion chips and Inspector traces in `325a2f2` with UI regression tests.
- **2026-12-21 (Task B, polish round 3)** — `controller/normalizer.py`: added the leads `show|view|display [me] status of` (QUERY_LEADS stays longest-first) and a third skip rule in the then-less rule splitter (a verb-named word directly after a comparison operator that names a device in exactly one room is part of the condition). Both known limits listed after round 2 are closed. `parserAnalyzer/tests/test_pipeline.py`: +17 tests (`ShowStatusLeadTests`, `RightHandVerbNamedDeviceTests`, `ShowStatusAndRhsEndToEndTests`). Verified after the final edit: `gen` exit 0 with no warnings; `run.py test` → 216 tests, 215 OK, 1 skipped (`MissingAntlrTests`, run separately: OK); 46 semantic + 15 baseline pipeline unchanged and passing. No changes to Task A/C files, `Domus.g4`, `ASTGeneration.py` or `getResponseForUser.py`.
- **2026-12-21 (Task B, polish round 2)** — `controller/normalizer.py`: added the leads `check|what's|whats|tell me … status of` (QUERY_LEADS stays longest-first) and made the then-less rule splitter skip verb-named devices (`kitchen switch`, `switch == on`) while still splitting at the first real action verb; `parserAnalyzer/tests/test_pipeline.py`: +23 tests (`StatusLeadTests`, `ActionVerbNamedDeviceTests`, `StatusAndSwitchEndToEndTests`). Verified after the final edit: `gen` exit 0 with no warnings; `run.py test` → 199 tests, 198 OK, 1 skipped (`MissingAntlrTests`, run separately: OK); 46 semantic + 15 baseline pipeline unchanged and passing. No changes to Task A/C files, `Domus.g4`, `ASTGeneration.py` or `getResponseForUser.py`.
- **2026-12-20 (Task B)** — Ran Milestone 0 for real (v1: `gen` clean, 61/61 tests). Implemented `controller/normalizer.py`, rewrote `controller/getResponseForUser.py` (canonical-first, normalizer fallback, friendly coaching, `suggestions` + `debug` contract), upgraded `Domus.g4` (`QUOTED_ID`, `entityName`, contextual keywords) and `ASTGeneration.py` (`visitEntityName`), extended `test_pipeline.py` (v1 baseline kept byte-identical). Final run: 176 tests OK, 1 skipped (`MissingAntlrTests`, run separately: OK). Removed out-of-boundary files from an earlier hand-off (`module/names.py`, `controller/coach.py`, `test_names.py`, `test_normalizer.py`, `test_coach.py`).
- **2026-12-20** — Strategic pivot to **DOMUS 2.0** ("MySQL analogy" zero-memorization configurator + Home Assistant YAML export), added Python 3.10+ FP Checkmarks (Course Slides 7 & 14), formalized "Names - Forms" policy (Slides 5–9), and finalized 3-member Task A/B/C split (User = Task B).
- **2026-11-26** — Added `README.md`.
- **2026-11-26** — Initial v1 implementation: grammar, semantic layer (tested), visitor, controller, Streamlit GUI, tests, Sections 3–9.