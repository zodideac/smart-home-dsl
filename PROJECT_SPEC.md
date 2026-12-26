# DOMUS - Project Specification

> **Rule for updates:** Keep Section 5 (Status) honest. Only mark something verified after running it.

## 1. Overview
**DOMUS Smart Home Studio** is a smart home configurator, simulator, and chatbot built for **Principles of Programming Languages** (HCMIU, VNU-HCMC).

Instead of making users write Home Assistant YAML or memorize strict DSL keywords (`define actuator ...`, `simulate` and `set`), DOMUS puts a Streamlit Studio and casual English assistant in front of a lightweight compiler pipeline:
- **User surface (`My Home`, `Automations`, `Simulator`, `Assistant`, `Export Config`):** Visual room and device cards, `Load sample home`, rule builder, simulator slider, session `Undo`, `Start Over`, casual chat with clickable **Try instead** pills, and Home Assistant YAML or JSON export.
- **Language and FP core (minor background phases):** Deterministic normalizer, ANTLR 4.9.2 grammar (`Domus.g4`), AST visitor (`ASTGeneration.py`), and a Python 3.10+ functional core (`utilFunction.py`, `ASTUtils.py`) that validates names, scope, mutability, and unit dimensions before anything changes or exports.
- **Developer View:** An off-by-default top toggle reveals the underlying canonical DSL, AST, room bindings, state diffs, and debug metadata.

---

## 2. Repository Structure
```text
smart-home-dsl/
├── main.py                          # Streamlit app entry point, top tabs, Undo, Developer View, Start Over
├── .streamlit/config.toml           # Theme palette and minimal client toolbar
├── controller/
│   ├── __init__.py
│   ├── normalizer.py                # Casual English -> canonical DSL, multi-word name helpers, coaching
│   └── getResponseForUser.py        # Pipeline glue: compile_command, run_command, get_response_for_user
├── module/
│   ├── __init__.py
│   ├── ASTGeneration.py             # ANTLR DomusVisitor -> frozen Op AST nodes
│   ├── ASTUtils.py                  # Frozen AST dataclasses & curried convert_unit
│   ├── utilFunction.py              # Immutable HomeState, Ok/Err checks, step(), closures, History
│   ├── Exporter.py                  # HomeState -> Home Assistant YAML / JSON draft exporter
│   └── Database.py                  # Atomic JSON persistence
├── ui/
│   ├── __init__.py
│   ├── home.py                      # My Home: room tiles, sample home loader, device templates
│   ├── rules.py                     # Automations builder, confirmed delete, Simulator slider
│   ├── chat.py                      # Assistant view, quick buttons, suggestion pills, Developer View panel
│   ├── export.py                    # Export Config: YAML / JSON preview & download
│   ├── session.py                   # Per-visitor ?s=<id> temp-file session persistence
│   ├── studio.py                    # Thread-safe Studio session, preview, separate chat_log/log, undo
│   └── language.py                  # Form identifier & friendly display helpers (uses controller.normalizer)
├── parserAnalyzer/
│   ├── Domus.g4                     # ANTLR4 lexer & parser grammar
│   ├── antlr4-4.9.2-complete.jar    # ANTLR generator JAR
│   ├── run.py                       # `gen` (ANTLR codegen) and `test` runner
│   ├── CompiledFiles/               # Generated DomusLexer, DomusParser, DomusVisitor
│   └── tests/                       # test_semantics.py, test_facades.py, test_pipeline.py
├── tests/ui/                        # test_chat.py, test_studio.py, memory.py (Streamlit AppTest)
├── resources/                       # Materials
└── requirements.txt                 # antlr4-python3-runtime==4.9.2, streamlit>=1.55, PyYAML>=6.0
```

---

## 3. Language and Design Summary

### Pipeline Order
1. **Canonical-first parse:** `compile_command()` runs `DomusLexer` and `DomusParser` directly on lowercased input so formal syntax cannot regress.
2. **Casual normalization fallback:** On `DomusSyntaxError`, `normalizer.py` uses a read-only `Vocabulary` snapshot to resolve spaced names, rewrite casual phrases into canonical DSL, and re-parse, or return plain coaching with runnable `suggestions`.
3. **AST and functional execution:** `ASTGeneration` builds frozen `Op` nodes (`DeclareOp`, `MutateOp`, `RuleOp`, `DeleteRuleOp`, `QueryOp`, `ShowOp`, and the UI-only `RemoveOp`). `step(state, op)` runs scope, mutability, and dimensional type checks via `Ok` and `Err` before returning a new immutable `HomeState` and triggered rule events.

### Canonical Syntax (Case-Insensitive)
| Command | Canonical Syntax | Casual Example |
|---|---|---|
| **Declare** | `define (sensor\|actuator) <idList> in <name> as <expr>` | `add sensor temp in living room at 20C` |
| **Mutate** | `(set\|simulate) <name> <name> (to\|as) <expr>` | `turn on living room fan` · `make kitchen temp 30C` |
| **Rule** | `when <expr> then set <name> <name> (to\|as) <expr>` | `if kitchen temp > 80F turn on kitchen fan` |
| **Query** | `what is status of <name>[?]` · `what is <name> <name> [in <unit>][?]` | `check kitchen` · `how hot is kitchen temp in fahrenheit?` |
| **Show** | `show (devices\|rules\|symbol table)` | `list devices` · `view rules` · `show house` |

- **Literals:** `20C`/`80F` (`Temp`), `10m`/`30s` (`Time`), `on`/`off`/`true`/`false` (`Bool`). Internal base units are Celsius (`C`) and seconds (`S`).
- **Temperature limits.** Temperature literals and arithmetic results must stay within −30°C to 60°C inclusive (−22°F to 140°F). Registration checks the condition and constant parts of the action. When a rule fires, the engine evaluates its action using current values. A range error rejects the entire command, including earlier actions and latch changes in the same simulation.
- **Operators:** `+ -` and `> < >= <= == !=`. Subtracting values requires spaces around `-` (`30C - 5C`).
- **Names and Forms:** Accepts `ID` (`[a-zA-Z_][a-zA-Z0-9_]*`), `QUOTED_ID` (`"living room"`), and 11 contextual keywords (`sensor`, `actuator`, `status`, `devices`, `rules`, `symbol`, `table`, `celsius`, `fahrenheit`, `seconds`, `minutes`). 16 structural words (`define`, `set`, `simulate`, `when`, `then`, `in`, `as`, `to`, `what`, `is`, `of`, `show`, `on`, `off`, `true`, `false`) are reserved unless quoted. `canonical_name()` collapses spaces, hyphens, and underscores to `_` (`"Living Room"` $\equiv$ `living-room` $\equiv$ `living_room`).
- **Semantics and Rules:** `set` applies only to actuators; `simulate` applies only to sensors. Both evaluate rules in one pass with rising-edge latching (`false -> true`), and a rule becomes ready again once its condition is false after the pass. `DeleteRuleOp` is exposed via confirmed deletion in **Automations** (not in `Domus.g4` chat grammar).
- **Automation priority.** A manual `set` must agree with every rule targeting that room and device whose condition is true in the current state. The engine evaluates each required value in internal units. The first disagreement returns a `RuleError` with reason `automation_conflict` and leaves state, history and latches unchanged. The check itself never fires rules; an accepted `set` then runs the normal rule pass. Saving a rule still initializes its latch without executing the action.
- **Input limits.** A command may be up to 300 characters and an expression up to 25 nodes.
- **Home limits.** 15 rooms, 20 devices per room and 30 rules. Each browser session may run 25 commands per 10 seconds, and at most 200 visitor session files are kept (oldest removed first, unused ones after 24 hours at startup).
- **Removal.** `RemoveOp` deletes a device or room together with every rule that uses it; an emptied room is removed.
- **Overlap warning.** Saving a rule warns (without blocking) when another rule sets the same device differently and both conditions can be true. Only single sensor-to-constant comparisons are checked.
- **Simulator range.** The temperature slider covers 16°C to 30°C; typed commands keep the −30°C to 60°C limit.
- **Home Assistant Export:** `Exporter.py` exports rules matching `when <sensor> (> | <) <limit> then set <actuator> to (on | off)` with Celsius/seconds thresholds rounded to 2 decimal places (`26.67`); unsupported rules reject the export cleanly.

---

## 4. Shared Module Interfaces
- **Controller (`controller/getResponseForUser.py`):**
  - `run_command(history, text) -> (next_history, reply_dict)` — pure; never raises or writes to disk.
  - `get_response_for_user(text, env=None) -> reply_dict` — runs `run_command` and commits via `Environment`.
  - `reply_dict` includes `ok`, `message`, `suggestions` (runnable strings), and `debug` (11 keys for Developer View).
- **Functional Core (`module/utilFunction.py` & `module/Exporter.py`):**
  - `step(state, op) -> Ok((next_state, reply)) | Err(DomusError)`
  - `preview_what_if(state, room, sensor, value) -> Ok((preview_state, fired)) | Err(DomusError)`
  - `export_home_assistant_yaml(state) -> str` / `export_home_assistant_json(state) -> str`
- **Session Persistence (`ui/session.py`):**
  - Default mode assigns each visitor a `?s=<id>` key backed by a temp-folder JSON file (isolated across QR users, survives page refresh, including Undo points while the server runs). The key is not access control. `DOMUS_PERSIST=1` shares one `domus_state.json`.

---

## 5. Team Split and Status *(as of 2026-12-26)*

| Member | Scope | Files Owned | Status |
|---|---|---|---|
| **Nguyễn Hưng (Task B)** | Grammar (`QUOTED_ID`, contextual names), AST visitor, casual normalizer, `err.fields` coaching, `run_command` / `debug` contract | `Domus.g4`, `ASTGeneration.py`, `normalizer.py`, `getResponseForUser.py`, `test_pipeline.py` | **Verified:** `run.py gen` clean (0 ANTLR ambiguities); `183` pipeline tests (`182` OK, `1` pre-gen skip) |
| **Nguyễn Dương Đức Thịnh (Task A)** | Frozen AST, immutable `HomeState` & `History`, `Ok`/`Err`, `match`/`case` recursion, rule closures, `Exporter.py` | `ASTUtils.py`, `utilFunction.py`, `Database.py`, `Exporter.py`, `test_semantics.py`, `test_facades.py` | **Verified:** `107` semantic/FP tests + `15` facade/What-If/YAML tests OK |
| **Nguyễn Phúc An (Task C)** | Streamlit Studio UI, mobile top nav, `?s=` session persistence, sample home, Developer View, demo & slides | `main.py`, `ui/*`, `tests/ui/*`, `docs/*` | `tests/ui` expanded to `32` tests (`test_chat.py` & `test_studio.py` updated for `My Home`, `Automations`, `Simulator`, `Assistant`, `Export Config`, `Clear all rooms`) |

**2026-12-26 updates:**
- **Compat #3:** `getResponseForUser.py` picks engine-error coaching from `err.fields` instead of parsing message text; backend suite verified at `289` tests (`288` passed, `1` pre-gen skipped).
- **UI & Deployment Polish:** Added top tab navigation, `Load sample home`, `?s=<id>` session persistence (`ui/session.py`), `Developer View`, `Start Over` / `Clear all rooms`, rounded YAML threshold output, and fixed `.streamlit/config.toml` (`toolbarMode = "minimal"`).

**Latest fixes:** manual switches run rules, unreadable values get their own message, room/device removal, overlap warning, Undo after refresh, 16–30°C slider, and input and resource limits.

### How to Run and Test
```powershell
pip install -r requirements.txt
python parserAnalyzer/run.py gen                  # regenerate ANTLR files (requires Java)
python parserAnalyzer/run.py test                 # 305 tests (304 passed, missing-parser test run separately)
python -m unittest discover -s tests/ui -v        # 32 UI tests
python -m streamlit run main.py                   # launch DOMUS Smart Home Studio
```