# DOMUS Studio

DOMUS Studio is a smart home configurator, simulator, and chatbot built with Streamlit, ANTLR 4.9.2, and a Python 3.10+ functional core. You can set up rooms and rules with visual forms or casual English, test sensor changes safely with a What-If slider, undo changes, inspect the language pipeline, and export Home Assistant YAML or JSON.

![Dashboard with rooms and device controls](docs/dashboard.png)

## Quick start

Requires Python 3.10 or newer. The generated ANTLR parser files are already checked in, so Java is needed only if you edit `parserAnalyzer/Domus.g4`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py --server.address localhost
```

Open the local URL printed by Streamlit and stop the server with **Ctrl+C**. Each browser session has its own in-memory home. Set `DOMUS_PERSIST=1` to share one home saved in `domus_state.json`. Use **Reset** at the top to clear rooms, devices, and rules.

## Workflow walkthrough

1. **Dashboard:** Create a room (like `Living Room`) by adding a `Temperature` sensor at `20 C`, then add actuators (`Fan`, `Alarm`) starting `off`. Toggle boolean devices directly from room cards.
2. **Automation:** Pick a sensor, comparison (`>`, `<`, `>=`, `<=`, `==`, `!=`), threshold, and actuator target to save a rule. Rules fire when a simulated sensor crosses from false to true.
3. **What-If:** Move the slider to `30 C` to preview triggered rules alongside the saved home without changing your home. Click **Apply reading** when you want to save.
4. **Chat:** Control devices or query the home using casual phrases or canonical commands, with clickable suggestion chips when an error occurs.
5. **Undo and Inspector Mode:** Click **Undo** at the top to restore the previous committed state and rule latch. Toggle **Inspector Mode** to view `canonical_dsl`, AST dump, room bindings, state diffs, and coaching metadata.
6. **Export:** Preview and download Home Assistant `automations.yaml` or JSON drafts (with Fahrenheit and minutes converted to Celsius and seconds).

[Rule builder](docs/automation.png) · [What-If](docs/preview.png) · [Chat](docs/chat.png) · [Export](docs/export.png)

## Supported commands

Input is case insensitive. Canonical syntax is always tried first, and casual English is normalized when needed.

| Intent | Casual Input | Canonical DSL |
| :--- | :--- | :--- |
| Declare | `add sensor temp in living room at 20C` | `define sensor temp in "living room" as 20C` |
| Control / Simulate | `turn on living room fan` · `make kitchen temp 30C` | `set "living room" fan to on` · `simulate kitchen temp as 30C` |
| Rule | `if kitchen temp > 80F turn on kitchen fan` | `when kitchen temp > 80F then set kitchen fan to on` |
| Query | `check kitchen` · `how hot is kitchen temp in fahrenheit?` | `what is status of kitchen?` · `what is kitchen temp in fahrenheit?` |
| Show | `list devices` · `view rules` · `show house` | `show devices` · `show rules` · `show symbol table` |

- **Names:** Supports plain identifiers (`kitchen`), quoted names (`"living room"`), and contextual domain words (`status`, `table`, `rules`). Spaces, hyphens, and underscores normalize to one key (`"Living Room"`, `living-room`, `living_room`).
- **Units:** `C`, `F` (temperature) and `s`, `m` (time). Subtracting values requires spaces around `-` (`30C - 5C`).
- **Export scope:** Home Assistant export supports strict numeric sensor threshold rules (`>` or `<`) with constant `on` or `off` switch actions, and withholds the file if any saved rule cannot be represented.

## Tests

```powershell
.\.venv\Scripts\python.exe parserAnalyzer/run.py test
.\.venv\Scripts\python.exe -m unittest discover -s tests/ui -v
```

The generated parser causes one expected skip. `MissingAntlrTests` checks how the controller responds when the parser files are absent. See the [test inventory](PROJECT_SPEC.md#7-test-inventory) for the separate run.

- `run.py test`: **283 tests** (`282` passed, `1` skipped pre-generation check) covering grammar, Names and Forms, normalizer, functional core, Undo, What-If, and YAML export.
- `tests/ui`: **17 tests** covering Streamlit Dashboard, Automation, What-If, Chat, Export, and Inspector Mode.
- After editing `parserAnalyzer/Domus.g4`, run `python parserAnalyzer/run.py gen` (requires Java) before running tests.

## Project structure

```text
smart-home-dsl/
├── main.py                      # Streamlit entry point and workspace routing
├── controller/
│   ├── normalizer.py            # Casual English normalizer, name helpers, coaching
│   └── getResponseForUser.py    # ANTLR parse, fallback normalizer, run_command, debug schema
├── module/
│   ├── ASTGeneration.py         # ANTLR DomusVisitor -> frozen Op nodes
│   ├── ASTUtils.py              # Frozen AST dataclasses and curried convert_unit
│   ├── utilFunction.py          # Immutable HomeState, Ok/Err, step(), closures, History
│   ├── Exporter.py              # HomeState -> Home Assistant YAML / JSON exporter
│   └── Database.py              # Atomic JSON persistence (domus_state.json)
├── ui/                          # Streamlit views, Studio session adapter, form helpers
├── parserAnalyzer/              # Domus.g4, ANTLR JAR, CompiledFiles, run.py, unit/pipeline tests
├── tests/ui/                    # Streamlit AppTest UI suite
└── docs/                        # Screenshots, demo script, slides, compatibility notes
```

## Notes and limits

- Undo history is stored per browser session (up to 30 actions) and resets on page reload; the home also resets unless `DOMUS_PERSIST=1`.
- With `DOMUS_PERSIST=1`, one shared `domus_state.json` is used across browser tabs; editing in another tab clears stale Undo history in the current tab.
- Confirmed rule deletion is available in the **Automation** view (`DeleteRuleOp`) and is not exposed as a chat command.

[Project specification](PROJECT_SPEC.md)