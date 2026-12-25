# DOMUS Studio

DOMUS Studio is a Streamlit app for defining devices and testing home automations. Build a rule with the visual controls or type it in Chat. Both paths use the same ANTLR grammar and functional core.

![Dashboard with two rooms and independent device controls](docs/dashboard.png)

## Run locally

Use Python 3.10 or newer. The repository includes a generated parser. Java is required only to regenerate it.

For a fresh checkout of `main`, run these commands in PowerShell.

```powershell
git clone --branch main https://github.com/zodideac/smart-home-dsl.git
Set-Location .\smart-home-dsl
```

From the repository root, create a virtual environment, install the dependencies and start Studio.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py --server.address localhost
```

Open the local URL printed by Streamlit. If port 8501 is busy, append `--server.port 8502` to the launch command. Stop the server with **Ctrl+C**. For later runs, repeat just the Streamlit command.

The application saves one shared home in `domus_state.json` in this checkout. Use a separate checkout for demonstrations. Reset clears the shared home after confirmation. Chat and Undo belong to the current browser session.

## Try a kitchen automation

1. On **Dashboard**, create a room called Kitchen with a Temperature sensor named temp at 20 °C. Add a Fan in Kitchen with its initial state set to off.
2. In **Automation**, choose Kitchen / Temp, select `>` and enter 80 °F. Set Kitchen / Fan to on and save. A rule fires when its condition changes from false to true.
3. On **What-If**, move the slider to 30 °C. Compare the saved and preview columns. **Apply reading** saves the reading and the triggered action together.
4. Open **Inspector Mode** and select the simulation. Review the canonical command, abstract syntax tree, room bindings and state changes. **Undo** restores 20 °C and turns the fan off.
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

`what is kitchen fan?` returns `kitchen fan is on.` and `show rules` lists the saved automation.

Try `turn off kitchen fan`, `make kitchen temp 25C` or `show me status of kitchen`. A typo such as `turn on kitchne fan` produces a clickable suggestion when Kitchen is available. Open **Inspector Mode** to see how the controller interpreted the command.

The controller tries canonical DSL first. If parsing fails, the normalizer uses the declared rooms and devices to interpret supported English phrases. The grammar accepts quoted names such as `"living room"` and reserved words such as `"on"`. The visitor converts `"living room"` to the key `living_room`.

To remove a rule, open **Automation**, check **Confirm removal** and click **Delete rule**. Undo can restore the rule. The Chat grammar omits `delete rule <n>`.

## Test

Run both suites from the repository root. The first covers the language and engine. The second covers the Streamlit interface.

```powershell
.\.venv\Scripts\python.exe parserAnalyzer/run.py test
.\.venv\Scripts\python.exe -m unittest discover -s tests/ui -v
```

The generated parser causes one expected skip. `MissingAntlrTests` checks how the controller responds when the parser files are absent. See the [test inventory](PROJECT_SPEC.md#7-test-inventory) for the separate run.

To regenerate after a grammar change, install Java and run `.\.venv\Scripts\python.exe parserAnalyzer/run.py gen` before testing. The repository includes the ANTLR 4.9.2 JAR.

## How Studio handles changes

- **Preview and apply.** What-If runs the simulation against the current immutable home and displays the resulting readings. **Apply reading** runs the command against the latest home and saves the result, including any triggered actions.
- **Undo and reset.** Each session keeps up to 30 undo points. Queries and previews consume none. If the shared home differs from the last expected state, Studio clears stale undo points. Confirming reset empties the shared home and clears the current session.
- **Export.** YAML and JSON support a single sensor compared with `>` or `<` against a numeric literal with units, followed by a constant on/off action. One unsupported rule blocks the full download. The exporter assumes Celsius or seconds and switch entities. Check entity IDs and units before importing into Home Assistant.

Live Home Assistant deployment remains untested.

## Project documentation

[Project specification](PROJECT_SPEC.md) · [Task C status](docs/task-c-status.md) · [Five-minute demo](docs/demo-script.md) · [Presentation](docs/DOMUS-Studio.pptx)
