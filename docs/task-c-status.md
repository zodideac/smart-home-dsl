# Task C delivery checklist

The numbers refer to the 30 goals in the [Member 3 plan](task-c-plan.md). Related changes share commits.

| Goals | Result | Evidence |
|---|---|---|
| 01–03 | Chat baseline, shared submission and confirmed reset | tests/ui/test_chat.py, main.py, tests/ui/test_studio.py |
| 04–06 | Workspace navigation, counts, room cards and empty state | main.py, ui/home.py |
| 07–09 | First device creates the room, device templates, field checks and backend errors | ui/home.py |
| 10–12 | Room-scoped switches, suggested commands, session activity | ui/home.py, ui/chat.py |
| 13–16 | Typed conditions, action preview, save and confirmed rule removal | ui/rules.py |
| 17–18 | Automated walkthrough, browser checks at desktop width, narrow export view and keyboard slider | tests/ui/test_studio.py, screenshots in this directory |
| 19–21 | Shared normalizer, quoted names and per-session Undo over immutable home states | `ui/language.py`, `ui/studio.py`, `controller/normalizer.py` |
| 22–24 | What-If preview and apply, YAML and JSON drafts for supported rules | `ui/rules.py`, `ui/export.py`, `module/Exporter.py` |
| 25–27 | Optional trace, scope and state changes, integration tests against the existing engine | ui/chat.py, tests/ui |
| 28–30 | Setup guide, screenshots, timed script and slides with speaker notes | README.md, demo-script.md, DOMUS-Studio.pptx |

## Integrated build at `5348d84`

Task C entered the shared branch in `8d3f975`. Commit `dbb6551` migrated the Studio session and export views to the functional core.

- **Chat** forwards the original text to `run_command`. The controller tries canonical DSL first and calls the normalizer on a syntax failure. Forms use the shared name helpers. Clickable suggestions submit one command each.
- **Inspector Mode** starts off. For parsed commands it displays controller diagnostics, room bindings and the difference between the previous and resulting device values and rules.
- **What-If** displays a snapshot of the proposed state. Applying the command commits the new state. Undo can restore the previous readings and rule latches for up to 30 changes in this session. A mismatch with the expected home clears stale undo points.
- **Automation** verifies the selected rule before calling `step(state, DeleteRuleOp(index))`. Removal uses the usual save and Undo path. Chat rejects `delete rule <n>`.
- **Export** checks every rule with `home_assistant_automations`. Only strict numeric sensor thresholds with constant on/off actions qualify. Check units and entity IDs before using a draft.

## Verification on 2026-12-25

The [combined test run](../PROJECT_SPEC.md#7-test-inventory) covered 283 engine and pipeline tests, including the separately run missing-parser case, and 17 Studio tests. Streamlit responded to its local health check. The UI suite uses AppTest. The screenshots document an earlier browser walkthrough.

The [five-minute demonstration](demo-script.md) gives a proposed schedule. A timed rehearsal and a live Home Assistant import remain open.
