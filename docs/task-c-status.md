# Task C delivery checklist

The numbers refer to the 30 goals in the Member 3 plan. Related changes share commits.

| Goals | Result | Evidence |
|---|---|---|
| 01–03 | Chat baseline, shared submission and confirmed reset | tests/ui/test_chat.py, main.py, tests/ui/test_studio.py |
| 04–06 | Workspace navigation, counts, room cards and empty state | main.py, ui/home.py |
| 07–09 | First device creates the room, device templates, field checks and backend errors | ui/home.py |
| 10–12 | Room-scoped switches, suggested commands, session activity | ui/home.py, ui/chat.py |
| 13–16 | Typed conditions, action preview, save and confirmed rule removal | ui/rules.py |
| 17–18 | Automated walkthrough, browser checks at desktop width, narrow export view and keyboard slider | tests/ui/test_studio.py, screenshots in this directory |
| 19–21 | Working compatibility layer for history, selected casual phrases, names and Undo. Shared v2 APIs still pending | ui/studio.py, ui/language.py |
| 22–24 | Preview and apply, YAML and JSON drafts for supported rules | ui/rules.py, ui/export.py |
| 25–27 | Optional trace, scope and state changes, integration tests against the existing engine | ui/chat.py, tests/ui |
| 28–30 | Setup guide, screenshots, timed script and slides with speaker notes | README.md, demo-script.md, DOMUS-Studio.pptx |

## Handoff

- Task A can replace the temporary copy and persistence adapter with the shared history and preview functions. Keep the tests for failed writes, rule latches and non-persistent preview.
- With Task B installed, Chat forwards raw text to the controller. Forms use its name helpers. The legacy aliases are reserved for the standalone UI. Suggestions are runnable strings. Inspector Mode retains controller debug data and supplements it with local state changes and bindings derived from the canonical command.
- The confirmed Automation removal button uses the existing DeleteRuleOp on a detached home, with the same persistence and Undo path as other changes. Chat deletion still requires grammar support, missing in Task B commit 3cac1c9.
- Recheck the export mapping when the shared exporter arrives. Validate entity IDs against an actual installation before deployment.
- The five-minute script is a proposed speaking schedule. The browser walkthrough checks behavior, not presentation timing.
