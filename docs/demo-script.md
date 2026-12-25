# DOMUS Studio · Five-minute demonstration

Use an empty demonstration checkout. Keep the screenshots linked below open in case the projector or browser stops responding. If someone else has used this checkout, use a fresh copy. Reset affects every session connected to the same server.

## 0:00–0:30 · The question

“How can we check that the kitchen fan will switch on when the temperature rises above 80 degrees Fahrenheit? I’ll build the rule without typing a command, then show the language machinery behind it.”

## 0:30–1:20 · [Dashboard](dashboard.png)

Enter Kitchen as the new room name. Keep Temperature, temp, 20 and C. Click **Add device**. Expand the form again, select Kitchen and Fan, keep off and add it.

“The room comes into existence with its first device. The sensor provides readings. The fan accepts actions. A second room could use exactly the same device names.”

## 1:20–2:05 · [Automation](automation.png)

Select Kitchen / Temp, greater than, 80, F. Choose Kitchen / Fan and on. Save once.

“The builder sends this command through the controller.”

```text
when kitchen temp > 80.00F then set kitchen fan to on
```

“ANTLR parses it. The visitor creates a RuleOp. The engine checks the temperature comparison and confirms that the fan can receive an on/off value.”

## 2:05–2:50 · [What-If](preview.png)

Select Kitchen / Temp and set the slider to 30 C. Point out both columns. Pause before applying.

“80 °F is about 26.67 °C. The preview shows the fan turning on. The saved home still reads 20 °C. What-If computes a new state in memory. Apply reading runs the command again and saves the result.”

Click **Apply reading**. Point out the actual event. The updated preview can now show no new events because the condition is already true.

## 2:50–3:45 · Inspector

Enable **Inspector Mode**. Select the simulation. Show `canonical_dsl` and `ast_repr` in the sidebar, then expand Room bindings and State changes.

“The mutation targets kitchen.temp. The rule changes kitchen.fan during that same operation. The two entries in the diff explain why one user action changed two values.”

Select the earlier rule to identify the comparison, sensor reference and Boolean action. Turn Inspector off.

## 3:45–4:25 · [Undo and Chat](chat.png)

Press **Undo** once. Open Chat and submit `check kitchen`. Verify 20C and off. Click **Show rules** to confirm that the rule remains.

“A query does not create another undo step. The history also restores the rule’s previous trigger state, so we can cross the threshold again.”

## 4:25–5:00 · [Export](export.png)

Show YAML, switch to JSON and point to the sensor, numeric threshold and switch action.

“The export assumes the sensor reports Celsius. We must verify the device IDs and units against the actual installation. The demo verifies the generated configuration locally.”

## Defense questions

- **Why still use ANTLR?** Both interaction paths need the same syntax and semantic checks. A form produces a command instead of writing directly to storage.
- **Is the current core immutable?** Yes. The controller calls `step` on an immutable `HomeState`. A query returns the current state. A successful simulation computes a candidate state. Studio calls `Environment.commit` when the user applies the reading.
- **Why do two readings above the limit trigger only once?** The rule tracks its previous truth value. It fires on a false-to-true transition.
- **What belongs to Task C?** The Streamlit views, form-to-command translation, preview and undo controls, Chat, Inspector, UI tests and demo. Task A migrated the session and export views to the shared core. The shared grammar and execution engine remain separate.
- **What happens when export cannot translate a rule?** The Studio identifies the first incompatible rule and withholds the download to avoid silently omitting logic.
