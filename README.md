# DOMUS Studio

Build a smart home in Streamlit, test a sensor reading and inspect the command the interface sends to ANTLR. This branch implements the **Member 3 (Task C)** interface against the current DOMUS engine.

![Dashboard with two rooms and independent device controls](docs/dashboard.png)

## Run locally

Use Python 3.10 or newer. Run these PowerShell commands from the repository root. The checked-in parser is ready to use. Java is needed only when regenerating the ANTLR files.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py --server.address localhost
```

Open the local URL printed by Streamlit. Stop the server with **Ctrl+C**. The application saves one shared home in `domus_state.json` in this checkout. Use a separate checkout for demonstrations. Reset clears the shared home after confirmation. Chat and Undo belong to the current browser session.

## Try a kitchen automation

1. On **Dashboard**, create a room called Kitchen with a Temperature sensor named temp at 20 C. Add a Fan in Kitchen with its initial state set to off.
2. In **Automation**, choose Kitchen / Temp, select `>` and enter 80 F. Set Kitchen / Fan to on and save. A rule fires when its condition changes from false to true.
3. On **What-If**, move the slider to 30 C. Compare the saved and preview columns. **Apply reading** saves the reading and the triggered action together.
4. Open **Inspector Mode** and select the simulation. Review the canonical command, abstract syntax tree, room bindings and state changes. **Undo** restores 20 C and turns the fan off.
5. Open **Export** to inspect a configuration draft. Verify entity IDs and units before importing.

[Rule builder](docs/automation.png) · [What-If](docs/preview.png) · [Chat](docs/chat.png) · [Export](docs/export.png)

## Chat commands

On a fresh home, send one line at a time.

```text
define sensor temp in kitchen as 20C
define actuator fan in kitchen as off
when kitchen temp > 80F then set kitchen fan to on
simulate kitchen temp to 30C
what is kitchen fan?
show rules
```

The final query returns `kitchen fan is on.`. Chat also accepts a small set of shortcuts, including `turn off kitchen fan`, `make kitchen temp 25C` and `check kitchen`. Names with spaces become underscore identifiers. Use `living_room` or `"living room"` in canonical commands. The UI translates quoted names before parsing. The grammar itself is unchanged.

## Test

```powershell
.\.venv\Scripts\python.exe parserAnalyzer/run.py test
.\.venv\Scripts\python.exe -m unittest discover -s tests/ui -v
```

To regenerate after a grammar change, install Java and run `.\.venv\Scripts\python.exe parserAnalyzer/run.py gen` before testing. The repository includes the ANTLR 4.9.2 JAR.

## Integration status

- The controller still checks every command. The Studio adapter uses temporary copies of the existing mutable environment for previews and keeps up to 30 undo entries per session. Reloading loses session history.
- Chat shortcuts cover specific patterns. The complete Task B normalizer and the Task A immutable history API are separate work.
- Export supports strict numeric sensor thresholds (`>` or `<`) and constant on/off actions. It rejects the entire export if a rule cannot be represented. Drafts assume Celsius or seconds and switch entities. The tests check serialized data. A live Home Assistant installation has not been tested.
- The local app is intended for a single household demonstration. Multiple tabs share devices and rules. Refresh a stale view before editing.

[Project specification](PROJECT_SPEC.md) · [Task C status](docs/task-c-status.md) · [Five-minute demo](docs/demo-script.md) · [Presentation](docs/DOMUS-Studio.pptx)
