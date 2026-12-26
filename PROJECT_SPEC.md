# DOMUS - Project Specification

> **Rule for updates:** Keep Section 5 (Status) honest—only mark something verified after running it.

## 1. Overview
**DOMUS** is a smart home configurator, simulator, and chatbot built for **Principles of Programming Languages** (HCMIU, VNU-HCMC).

Instead of making users write Home Assistant YAML or memorize strict DSL keywords (`define actuator ...`, `simulate` vs. `set`), DOMUS puts a visual Streamlit Studio and casual English chat in front of a lightweight compiler pipeline:
- **User surface:** Visual room/device cards, rule builder, What-If preview slider, session Undo, casual chat with quick-fix suggestion chips, and Home Assistant YAML/JSON export.
- **Language & FP core (minor background phases):** Deterministic normalizer, ANTLR 4.9.2 grammar (`Domus.g4`), AST visitor (`ASTGeneration.py`), and a Python 3.10+ Functional Programming core (`utilFunction.py`, `ASTUtils.py`) that validates names, scope, mutability, and unit dimensions before anything changes or exports.
- **Inspector Mode:** An off-by-default sidebar toggle reveals the underlying canonical DSL, AST, room bindings, state diffs, and debug metadata.

---

## 2. Repository Structure
```text
smart-home-dsl/
├── main.py                          # Streamlit app entry point & sidebar navigation
├── controller/
│   ├── normalizer.py                # Casual English -> canonical DSL, multi-word name helpers, coaching
│   └── getResponseForUser.py        # Pipeline glue: compile_command, run_command, get_response_for_user
├── module/
│   ├── ASTGeneration.py             # ANTLR DomusVisitor -> frozen Op AST nodes
│   ├── ASTUtils.py                  # Frozen AST dataclasses & curried unit converter
│   ├── utilFunction.py              # Immutable HomeState, Ok/Err checks, step(), rule closures, History
│   ├── Exporter.py                  # HomeState -> Home Assistant YAML / JSON draft exporter
│   └── Database.py                  # Atomic JSON persistence (domus_state.json)
├── ui/
│   ├── home.py                      # Dashboard, room cards, device templates
│   ├── rules.py                     # Automation rule builder, confirmed delete, What-If slider
│   ├── chat.py                      # Chat view, suggestion pills, Inspector panel
│   ├── export.py                    # YAML / JSON preview & download
│   ├── studio.py                    # Thread-safe Studio session & undo adapter
│   └── language.py                  # Form identifier helpers (uses controller.normalizer)
├── parserAnalyzer/
│   ├── Domus.g4                     # ANTLR4 lexer & parser grammar
│   ├── run.py                       # `gen` (ANTLR codegen) and `test` runner
│   ├── CompiledFiles/               # Generated DomusLexer, DomusParser, DomusVisitor
│   └── tests/                       # test_semantics.py, test_facades.py, test_pipeline.py
├── tests/ui/                        # test_chat.py, test_studio.py (Streamlit AppTest)
├── docs/                            # Screenshots, demo-script.md, DOMUS-Studio.pptx, notes
└── requirements.txt                 # antlr4-python3-runtime==4.9.2, streamlit>=1.55, PyYAML>=6.0
```

---

## 3. Language & Design Summary

### Pipeline Order
1. **Canonical-first parse:** `compile_command()` runs `DomusLexer` + `DomusParser` directly on lowercased input so formal syntax cannot regress.
2. **Casual normalization fallback:** On `DomusSyntaxError`, `normalizer.py` uses a read-only `Vocabulary` snapshot to resolve multi-word names, rewrite casual phrases into canonical DSL, and re-parse—or return plain coaching with runnable `suggestions`.
3. **AST & Functional execution:** `ASTGeneration` builds frozen `Op` nodes (`DeclareOp`, `MutateOp`, `RuleOp`, `DeleteRuleOp`, `QueryOp`, `ShowOp`). `step(state, op)` runs scope, mutability, and dimensional type checks via `Ok`/`Err` before returning a new immutable `HomeState` and triggered rule events.

### Canonical Syntax (Case-Insensitive)
| Command | Canonical Syntax | Casual Example |
|---|---|---|
| **Declare** | `define (sensor\|actuator) <idList> in <name> as <expr>` | `add sensor temp in living room at 20C` |
| **Mutate** | `(set\|simulate) <name> <name> (to\|as) <expr>` | `turn on living room fan` · `make kitchen temp 30C` |
| **Rule** | `when <expr> then set <name> <name> (to\|as) <expr>` | `if kitchen temp > 80F turn on kitchen fan` |
| **Query** | `what is status of <name>[?]` · `what is <name> <name> [in <unit>][?]` | `check kitchen` · `how hot is kitchen temp in fahrenheit?` |
| **Show** | `show (devices\|rules\|symbol table)` | `list devices` · `show house` |

- **Literals:** `20C`/`80F` (`Temp`), `10m`/`30s` (`Time`), `on`/`off`/`true`/`false` (`Bool`). Internal base units are Celsius (`C`) and seconds (`S`).
- **Operators:** `+ -` and `> < >= <= == !=`.
- **Names - Forms:** Accepts `ID` (`[a-zA-Z_][a-zA-Z0-9_]*`), `QUOTED_ID` (`"living room"`), and 11 contextual keywords (`sensor`, `actuator`, `status`, `devices`, `rules`, `symbol`, `table`, `celsius`, `fahrenheit`, `seconds`, `minutes`). 16 structural words (`define`, `set`, `simulate`, `when`, `then`, `in`, `as`, `to`, `what`, `is`, `of`, `show`, `on`, `off`, `true`, `false`) are reserved unless quoted. `canonical_name()` collapses spaces, hyphens, and underscores to `_` (`"Living Room"` $\equiv$ `living-room` $\equiv$ `living_room`).
- **Semantics & Rules:** `set` applies only to actuators; `simulate` applies only to sensors and evaluates rules in one pass with **rising-edge latching** (`false → true`). `DeleteRuleOp` is exposed via the confirmed UI delete button (not in `Domus.g4` chat grammar).
- **Home Assistant Export:** `Exporter.py` exports rules of the form `when <sensor> (> | <) <limit> then set <actuator> to (on | off)` in Celsius/seconds; unsupported rules reject the export cleanly.

---

## 4. Shared Module Interfaces
- **Controller (`controller/getResponseForUser.py`):**
  - `run_command(history, text) -> (next_history, reply_dict)` — pure; never raises or writes to disk.
  - `get_response_for_user(text, env=None) -> reply_dict` — runs `run_command` and commits via `Environment`.
  - `reply_dict` includes `ok`, `message`, `suggestions` (runnable strings), and `debug` (11 keys for Inspector Mode).
- **Functional Core (`module/utilFunction.py` & `module/Exporter.py`):**
  - `step(state, op) -> Ok((next_state, reply)) | Err(DomusError)`
  - `preview_what_if(state, room, sensor, value) -> Ok((preview_state, fired)) | Err(DomusError)`
  - `export_home_assistant_yaml(state) -> str` / `export_home_assistant_json(state) -> str`

---

## 5. Team Split & Verified Status *(as of 2026-12-26)*

| Member | Scope | Files Owned | Status |
|---|---|---|---|
| **Nguyễn Hưng (Task B)** | Grammar (`QUOTED_ID`, contextual names), AST visitor, casual normalizer, coaching, `run_command` / `debug` contract | `Domus.g4`, `ASTGeneration.py`, `normalizer.py`, `getResponseForUser.py`, `test_pipeline.py` | **Verified:** `run.py gen` clean (0 ANTLR ambiguities); `176` pipeline tests (`175` OK, `1` pre-gen skip) |
| **Nguyễn Dương Đức Thịnh (Task A)** | Frozen AST, immutable `HomeState` & `History`, `Ok`/`Err`, `match`/`case` recursion, rule closures, `Exporter.py` | `ASTUtils.py`, `utilFunction.py`, `Database.py`, `Exporter.py`, `test_semantics.py`, `test_facades.py` | **Verified:** `98` semantic/FP tests + `15` facade/What-If/YAML tests OK |
| **Nguyễn Phúc An (Task C)** | Streamlit Studio UI, visual builders, What-If slider, Inspector, YAML tab, demo & slides | `main.py`, `ui/*`, `tests/ui/*`, `docs/*`, `README.md` | **Verified:** `17` Streamlit UI tests OK (`tests/ui`); desktop walkthrough & screenshots in `docs/` |

**2026-12-26, Compat #3:** `getResponseForUser.py` now picks engine-error coaching from `err.fields` instead of parsing message text. Wrong-unit queries and wrong-type rule actions now get plain-language messages. Both test suites passed; `run.py gen` was not rerun (grammar unchanged).

### How to Run & Test
```powershell
pip install -r requirements.txt
python parserAnalyzer/run.py gen       # regenerate ANTLR files (requires Java)
python parserAnalyzer/run.py test      # 289 tests (288 passed, 1 pre-gen skipped on 2026-12-26)
python -m unittest discover -s tests/ui -v   # 17 UI tests passed on 2026-12-26
python -m streamlit run main.py        # launch DOMUS Studio
```