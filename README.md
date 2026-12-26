# DOMUS Smart Home Studio

DOMUS Smart Home Studio is a smart home configurator, simulator, and chatbot built with Streamlit, ANTLR 4.9.2, and a Python 3.10+ functional core. You can set up rooms and rules with visual forms or casual English, test sensor changes safely with a slider, undo changes, inspect the language pipeline, and export Home Assistant YAML or JSON.

![Dashboard with rooms and device controls](resources/images/dashboard.png)

## Quick start

Requires Python 3.10 or newer (ideally 3.12). The generated ANTLR parser files are already checked in, so Java is needed only if you edit `parserAnalyzer/Domus.g4`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py --server.address localhost
```

Open the local URL printed by Streamlit and stop the server with **Ctrl+C**. Each visitor receives an isolated home saved under a URL session key (`?s=<id>`), so refreshing keeps your rooms and rules while separate QR code users never overwrite each other. Set `DOMUS_PERSIST=1` locally to share one home saved in `domus_state.json`. Use **Start Over** at the top to clear your rooms, devices, and rules.

## Workflow walkthrough

1. **My Home:** Click **Load sample home** on an empty screen, or create a room (like `Living Room`) with a `Temperature` sensor at `20 C` and actuators (`Fan`, `Alarm`) starting `off`. Toggle switch devices directly from room cards, or use **Remove a room or device** (this also removes the rules that use it).
2. **Automations:** Pick a sensor, comparison (`>`, `<`, `>=`, `<=`, `==`, `!=`), threshold, and actuator target to save a rule. A rule fires when its condition changes from false to true, after a sensor reading or a manual switch. Saving a rule that overlaps an opposite rule on the same device shows a warning.
3. **Simulator:** Move the slider (16°C to 30°C) to `30 C` to preview triggered rules alongside your saved home without changing it. Click **Apply to Home** when you want to commit.
4. **Assistant:** Control devices or query the home using casual phrases or canonical commands, with plain coaching and clickable **Try instead** pills on errors (including wrong unit queries and wrong rule actions).
5. **Undo and Developer View:** Click **Undo** at the top to restore the previous committed state and rule latch. Undo still works after a page refresh. Toggle **Developer View** to inspect `canonical_dsl`, AST dump, room bindings, state diffs, and coaching metadata.
6. **Export Config:** Preview and download Home Assistant `automations.yaml` or JSON drafts (with Fahrenheit and minutes converted to Celsius and seconds).

[Rule builder](resources/images/automation.png) · [Simulator](resources/images/preview.png) · [Assistant](resources/images/chat.png) · [Export Config](resources/images/export.png)

## Supported commands

Input is case insensitive. Canonical syntax is always tried first, and casual English is normalized when needed.

| Intent | Casual Input | Canonical DSL |
| :--- | :--- | :--- |
| Declare | `add sensor temp in living room at 20C` | `define sensor temp in "living room" as 20C` |
| Control or Simulate | `turn on living room fan` · `make kitchen temp 30C` | `set "living room" fan to on` · `simulate kitchen temp as 30C` |
| Rule | `if kitchen temp > 80F turn on kitchen fan` | `when kitchen temp > 80F then set kitchen fan to on` |
| Query | `check kitchen` · `how hot is kitchen temp in fahrenheit?` | `what is status of kitchen?` · `what is kitchen temp in fahrenheit?` |
| Show | `all devices` · `my routines` · `show house` | `show devices` · `show rules` · `show symbol table` |

- **Names:** Supports plain identifiers (`kitchen`), quoted names (`"living room"`), and contextual domain words (`status`, `table`, `rules`). Spaces, hyphens, and underscores normalize to one key (`"Living Room"`, `living-room`, `living_room`).
- **Units:** `C`, `F` (temperature) and `s`, `m` (time). Subtracting values requires spaces around `-` (`30C - 5C`).
- **Temperature limits.** My Home, Automations, Simulator and Assistant accept −30°C through 60°C (−22°F through 140°F), including both endpoints. The limit also applies to arithmetic and rule actions. A rejected command leaves the home unchanged.
- **Automation priority.** My Home and Assistant reject manual commands that disagree with any currently active rule for that device. For example, if a rule requires the kitchen fan to be off at or below 30°C, `turn on the fan` is blocked at 20°C. Use `show rules` to review the automations. If two active rules disagree, resolve the conflict in Automations before controlling the device manually.
- **Input limits.** A command may be up to 300 characters and an expression up to 25 nodes.
- **Home limits.** 15 rooms, 20 devices per room and 30 rules. Each browser session may run 25 commands per 10 seconds, and at most 200 visitor session files are kept (oldest removed first, unused ones after 24 hours at startup).
- **Export scope:** Home Assistant export supports strict numeric sensor threshold rules (`>` or `<`) with constant `on` or `off` switch actions, and withholds the file if any saved rule cannot be represented.

## Tests

```powershell
.\.venv\Scripts\python.exe parserAnalyzer/run.py test
.\.venv\Scripts\python.exe -m unittest discover -s tests/ui -v
```

The generated parser causes one expected skip (`MissingAntlrTests`), which verifies how the controller handles missing parser files.

- `run.py test` covers **305 tests** across the pipeline (183), semantics (107) and facades (15). With the generated parser present, 304 passed and the missing-parser check passed separately in an isolated copy.
- `tests/ui` covers **32 tests** across `My Home`, `Automations`, `Simulator`, `Assistant`, `Export Config`, `Developer View`, automation priority, temperature limits and `?s=` session isolation across refreshes.
- After editing `parserAnalyzer/Domus.g4`, run `python parserAnalyzer/run.py gen` (requires Java) before running tests.

## Project structure

```text
smart-home-dsl/
├── main.py                      # Streamlit entry point, top navigation, Undo, Developer View
├── .streamlit/config.toml       # Theme and minimal client toolbar settings
├── controller/
│   ├── normalizer.py            # Casual English normalizer, name helpers, coaching
│   └── getResponseForUser.py    # ANTLR parse, fallback normalizer, run_command, debug schema
├── module/
│   ├── ASTGeneration.py         # ANTLR DomusVisitor -> frozen Op nodes
│   ├── ASTUtils.py              # Frozen AST dataclasses and curried convert_unit
│   ├── utilFunction.py          # Immutable HomeState, Ok/Err, step(), closures, History
│   ├── Exporter.py              # HomeState -> Home Assistant YAML / JSON exporter
│   └── Database.py              # Atomic JSON persistence
├── ui/                          # Streamlit views, Studio session adapter, form helpers
├── parserAnalyzer/              # Domus.g4, ANTLR JAR, CompiledFiles, run.py, unit/pipeline tests
├── tests/ui/                    # Streamlit AppTest UI suite and memory session helpers
└── resources/                   # Materials
```

## Notes and limits

- When opening an older home, Studio warns about readings adjusted to the nearest limit and skips rules with out-of-range constants. The first save backs up the original file as `<filename>.*.bak` in the same directory. Recreate skipped rules with valid temperatures.
- Undo keeps up to 30 actions per visitor and survives a refresh, but not a server restart. Committed rooms, devices, and rules persist via `?s=<id>` (or `domus_state.json` when `DOMUS_PERSIST=1`).
- With `DOMUS_PERSIST=1`, one shared `domus_state.json` is used across browser tabs, and editing in another tab clears stale Undo history in the current tab.
- The `?s=<id>` link is not access control: anyone who has it can view and change that home. Share only the address without `?s=`. The rate limit is per browser session and does not replace hosting-level DDoS protection.
- Confirmed rule deletion is available in **Automations** (`DeleteRuleOp`) and is not exposed as an Assistant chat command.

[Project specification](PROJECT_SPEC.md)