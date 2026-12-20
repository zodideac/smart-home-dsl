<div align="center">

# 🏠 DOMUS 2.0

### Configure, simulate, and export your smart home—no YAML or syntax memorization required.
A zero-memorization Smart-Home Studio powered by a **Functional Core**, **ANTLR4**, and **Streamlit**.

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![ANTLR](https://img.shields.io/badge/ANTLR-4.9.2-D2232A)
![Streamlit](https://img.shields.io/badge/GUI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Course](https://img.shields.io/badge/course-Principles%20of%20Programming%20Languages-6f42c1)

[Why DOMUS 2.0](#-why-domus-20) · [See It in Action](#-see-it-in-action) · [How It Works](#-how-it-works-under-the-hood) · [Quick Start](#-quick-start) · [Status](#-status)

</div>

---

## 💡 Why DOMUS 2.0?

Setting up smart-home automations usually forces homeowners to write fragile **Home Assistant YAML** (`platform: numeric_state`, `entity_id`, indentation, manual `°F` to `°C` math) or memorize strict command keywords.

**DOMUS 2.0** works like a modern visual configurator on top of a database:
1. **Configure without memorizing syntax:** Add rooms, sensors, and `when → then` rules using **Visual Builder cards & dropdowns** OR **casual English** (`"turn on living room fan"`).
2. **Test safely before deploying:** Use the **"What-If" temperature slider** and **Undo** to simulate your house without breaking saved configs.
3. **Export real automation configs:** Click once to export clean, unit-checked **Home Assistant YAML / JSON**.
4. **Silent safety net under the hood:** An ANTLR4 parser + **pure Functional Programming engine** quietly blocks impossible logic (like adding `20°C + 5 minutes` or turning `"on"` a temperature sensor) before anything is saved or exported.

---

## 💬 See it in action

**Casual Chat & Smart Normalization**
```text
you   ▸ add sensor temp in living room at 20C
domus ▸ Added temperature sensor "temp" in Living Room (20°C).

you   ▸ add fan, alarm in living room
domus ▸ Added fan and alarm in Living Room (both OFF).

you   ▸ if living room temp > 80F turn on living room fan
domus ▸ Automation saved: When Living Room Temp > 80°F (26.67°C), turn Living Room Fan ON.

you   ▸ make living room temp 30C
domus ▸ Living Room Temp is now 30°C.
        ⚡ Automation triggered: Living Room Fan turned ON!
```

**Helpful Guardrails (instead of cryptic compiler errors)**
```text
you   ▸ turn on living room temp
domus ▸ Living Room Temp is a temperature sensor—it reads values like 30°C rather than turning on/off.
        Tip: Try the What-If slider or "make living room temp 30C".

you   ▸ if living room temp > 20C + 5m turn on fan
domus ▸ Temperature (20°C) and time (5m) can't be added together, so I didn't save that rule.

you   ▸ turn on bedrom fan
domus ▸ I couldn't find room "bedrom". Did you mean "living room", or would you like to create it?
```

**One-Click Export (`Home Assistant YAML`)**
```yaml
alias: Living Room Temp -> Fan
trigger:
  - platform: numeric_state
    entity_id: sensor.living_room_temp
    above: 26.67
action:
  - service: switch.turn_on
    target:
      entity_id: switch.living_room_fan
```

*(Need to inspect the compiler pipeline during Q&A? Flip on **Inspector Mode** in the sidebar to view the normalized canonical DSL, AST, scoped names, and immutable state diffs.)*

---

## 📖 Three Ways to Control Your Home

| Mode | Best for | Examples |
|---|---|---|
| **Visual Studio** | Zero-syntax setup & testing | Click `+ Add Room`, pick templates, drag **What-If** slider, hit **Undo** |
| **Casual Chat** | Fast natural phrasing | `"turn on living room fan"` · `"if kitchen temp > 80F turn on fan"` · `"how hot is kitchen temp in fahrenheit?"` |
| **Canonical DSL** | Direct power-user / test commands | `define sensor temp in "living room" as 20C` · `when kitchen temp > 80F then set kitchen fan to on` |

---

## ⚙️ How it works (Under the Hood)

DOMUS keeps language machinery in **minor internal phases**, combining a human-friendly front-end with a **Functional Core, Imperative Shell** architecture:

```mermaid
flowchart LR
    A["Visual Builder / Casual Chat"] --> B["Normalizer<br/>(multi-word names & intent)"]
    B --> C["ANTLR4 Parser & Visitor<br/>(frozen AST)"]
    C --> D["Pure Functional Core<br/>(unit check · match/case · filter/reduce)"]
    D --> E["Live Dashboard · Undo · Home Assistant YAML"]
    D -. friendly coaching .-> F["Actionable Hint"]
```

<details>
<summary><b>🧠 Technical Highlights (Functional Programming, Names & Scope)</b></summary>

<br>

- **Functional Programming Core (Python 3.10+):**
  - **Immutable Data:** Frozen AST nodes and `HomeState` (`@dataclass(frozen=True)`), enabling **Undo** and side-effect-free **What-If** previews.
  - **Pure Functions & Recursion:** Pure `eval_expr` via `match`/`case` structural pattern matching and recursive dependency extraction.
  - **First-Class Closures & Function Forms:** `when` rules compile to `(predicate, transform)` closures executed lazily via `filter` + `reduce`; `map`/`any`/`all`, `Ok`/`Err` pipeline composition, and curried unit converters (`convert_unit(from_u)(to_u)(val)`).
- **Names & Scope Design:**
  - **Name Forms:** Standard identifiers (`[a-zA-Z_][a-zA-Z0-9_]*`) plus quoted multi-word names (`"living room"`), normalized internally (`living_room`) and case-insensitive.
  - **Reserved vs. Contextual Words:** Core command keywords stay reserved to guarantee unambiguous ANTLR4 parsing, while quoted names and contextual keywords prevent natural device names from failing.
  - **Lexical Room Scoping:** Devices are scoped inside rooms (`kitchen.temp` vs `bedroom.temp`), binding kind/dimension at declaration time and values functionally at execution time.

</details>

---

## 🚀 Quick start

**Requirements:** Python 3.10+, Java (only to generate ANTLR files), and `antlr4-4.9.2-complete.jar` placed in `parserAnalyzer/` (or the `antlr4` CLI from `antlr4-tools`).

```bash
# 1. install Python dependencies
pip install -r requirements.txt

# 2. generate the lexer / parser / visitor from Domus.g4
python parserAnalyzer/run.py gen

# 3. run tests
python parserAnalyzer/run.py test

# 4. launch Smart Home Studio
streamlit run main.py
```

---

## 🧭 Status

| | |
|---|---|
| ✅ | **v1 Semantic Baseline:** Symbol table, dimensional types, mutability, unit coercion, reactive rules, JSON persistence (**46 tests passed pre-pivot**) |
| 🟡 | **v1 Pipeline Baseline:** `Domus.g4`, visitor, controller, Streamlit GUI (**awaiting first local `run.py gen` + `test` run**) |
| ⬜ | **v2 Pivot (Planned):** Casual Normalizer + `QUOTED_ID` multi-word names (Task B) · Python 3.10+ FP Core + Undo + What-If + YAML Exporter (Task A) · Studio UI + hidden Inspector Mode (Task C) |

See [`PROJECT_SPEC.md`](PROJECT_SPEC.md) for the full design decisions, interface contract, and 3-member task breakdown.

---

<div align="center">

*Built for the Principles of Programming Languages course.*

</div>