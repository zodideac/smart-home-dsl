<div align="center">

# 🏠 DOMUS

### Talk to your smart home in controlled English.
A custom Domain-Specific Language, a 5-stage interpreter, and a chatbot, built with **ANTLR4** and **Python**.

![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![ANTLR](https://img.shields.io/badge/ANTLR-4.9.2-D2232A)
![Streamlit](https://img.shields.io/badge/GUI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Course](https://img.shields.io/badge/course-Principles%20of%20Programming%20Languages-6f42c1)

[Demo](#-see-it-in-action) · [Language](#-the-language-in-one-page) · [How it works](#-how-it-works) · [Quick start](#-quick-start) · [Status](#-status) · [Team Members](#-team-members)

</div>

---

## What is DOMUS?

DOMUS is a **Domain-Specific Language (DSL)** for smart home automation and simulation, wrapped in a chat window.
You type sentences like `when kitchen temp > 80F then set kitchen fan to on`, and DOMUS **lexes, parses, type-checks and executes** them, rejecting nonsense such as adding degrees to minutes *before* anything happens.

It is a course project for **Principles of Programming Languages (PPL)**, so the compiler pipeline is the point:

- **A real grammar**: `Domus.g4`, with recursive rules for device lists and expressions
- **A real AST**: a visitor turns the parse tree into `Op` command objects
- **A real type system**: dimensional checking (`Temp` vs `Time` vs `Bool`), hardware mutability, scoped symbol table
- **Reactive rules**: `when` rules fire automatically, once, when a simulated sensor makes their condition become true (edge-triggered)
- **Implicit unit coercion**: `F → C`, `m → s`, done for you

---

## See it in action

```text
you   ▸ define sensor temp in kitchen as 20C
domus ▸ Declared sensor kitchen.temp (Temp).

you   ▸ define actuator fan, alarm in kitchen as off
domus ▸ Declared actuator kitchen.fan, kitchen.alarm (Bool).

you   ▸ when kitchen temp > 80F then set kitchen fan to on
domus ▸ Rule 1 registered: when kitchen temp > 80F then set kitchen fan to on

you   ▸ simulate kitchen temp as 30C
domus ▸ kitchen.temp is now 30C.
        Rule fired: when kitchen temp > 80F then set kitchen fan to on

you   ▸ what is kitchen temp in fahrenheit?
domus ▸ kitchen temp is 86F.
```

And the part that makes it a *language* rather than a chatbot, the rejections:

```text
you   ▸ set kitchen temp to 100C
domus ▸ Mutability Error: kitchen.temp is a read-only sensor. Use 'simulate' to change it.

you   ▸ when kitchen temp > 20C + 5m then set kitchen fan to on
domus ▸ Type Error: '+' cannot be applied to Temp (20C) and Time (5M).

you   ▸ set bedroom ac to on
domus ▸ Scope Error: Room 'bedroom' is not declared.

you   ▸ hello domus please turn on the fan
domus ▸ Sorry, I didn't understand that. Try something like: `define sensor temp in kitchen as 20C` ...
```

The Streamlit GUI also shows a **live status panel** (rooms, devices, current values, registered rules) next to the chat.

---

## The language in one page

Input is a single line, **case-insensitive**.

| Sentence | Syntax | Example |
|---|---|---|
| **Declare** | `define (sensor\|actuator) <ids> in <room> as <expr>` | `define actuator fan, alarm in kitchen as off` |
| **Mutate** | `(set\|simulate) <room> <device> (to\|as) <expr>` | `simulate kitchen temp as 25C + 5C` |
| **Rule** | `when <expr> then set <room> <device> (to\|as) <expr>` | `when kitchen temp >= 30C then set kitchen alarm to on` |
| **Query** | `what is status of <room>?` · `what is <room> <device> [in <unit>]?` | `what is kitchen temp in fahrenheit?` |
| **Delete** | `delete rule <n>` (n as numbered by `show rules`) | `delete rule 2` |
| **Show** | `show (devices\|rules\|symbol table)` | `show symbol table` |

**Literals:** `20C` `80F` (temperature) · `10m` `30s` (time) · `on` `off` `true` `false` (boolean)
**Operators:** `+ -` and `> < >= <= == !=`
**Units for queries:** `celsius` `fahrenheit` `seconds` `minutes`

<details>
<summary><b>The rules DOMUS enforces</b></summary>

<br>

**Hardware mutability**: who may change what

| | `sensor` | `actuator` |
|---|:---:|:---:|
| `set` | ❌ Mutability Error | ✅ |
| `simulate` | ✅ *(and triggers `when` rules)* | ❌ Mutability Error |

**Dimensional typing**

| Expression | Result |
|---|---|
| `Temp ± Temp` | `Temp` |
| `Time ± Time` | `Time` |
| `Temp ± Time` · `Bool ± Bool` | ❌ Type Error |
| `a > b`, `a < b`, `>=`, `<=` (same type, not `Bool`) | `Bool` |
| `a == b`, `a != b` (same type) | `Bool` |
| a value of the wrong type stored into a device | ❌ Type Error |

**Where each error is caught**

| Error | Stage | Example |
|---|---|---|
| Syntax | 3, parser | `show everything` |
| Type | 5, type checker | `simulate kitchen temp as on` |
| Mutability | 5, mutability checker | `set kitchen temp to 100C` |
| Scope | 5, symbol table | `set bedroom ac to on` |

All checks run **before** any state changes, so a rejected command never touches your house or the saved file.

</details>

---

## How it works

DOMUS follows the course lab's **5-stage pipeline**:

```mermaid
flowchart LR
    A["1 · Input<br/>chat sentence"] --> B["2 · Lexer<br/>tokens"]
    B --> C["3 · Parser<br/>parse tree"]
    C --> D["4 · Visitor<br/>AST of Ops"]
    D --> E["5 · Semantics<br/>check · coerce · execute · save"]
    E --> F["chat bubble"]
    C -. syntax error .-> G["safe fallback reply"]
    E -. type / mutability / scope error .-> H["clear error message"]
```

| Stage | What happens | Where |
|---|---|---|
| **1 · Input** | Chat text arrives, is trimmed and lowercased | `main.py`, `controller/getResponseForUser.py` |
| **2 · Lexical analysis** | Characters → tokens; keywords beat `ID`; whitespace skipped | generated `DomusLexer.py` |
| **3 · Syntax analysis** | Tokens → parse tree; a custom error listener turns failures into a friendly fallback | generated `DomusParser.py`, `Domus.g4` |
| **4 · AST generation** | A `DomusVisitor` subclass drops filler words (`in as to what is of ?`) and builds `DeclareOp`, `MutateOp`, `RuleOp`, `QueryOp`, `ShowOp` | `module/ASTGeneration.py`, `module/ASTUtils.py` |
| **5 · Semantics & storage** | Scope lookup → mutability → type check → unit coercion → run → fire rules → save JSON | `module/utilFunction.py`, `module/Database.py` |

**Internal units:** temperatures are stored in °C and times in seconds. `80F` becomes 26.67 °C and `10m` becomes 600 s, so comparisons across units just work.

---

## Quick start

**Requirements:** Python 3.9+, Java (only to generate the ANTLR files), and `antlr4-4.9.2-complete.jar` placed in `parserAnalyzer/` (or the `antlr4` CLI from `antlr4-tools`).

```bash
# 1. install Python dependencies
pip install -r requirements.txt

# 2. generate the lexer / parser / visitor from the grammar
python parserAnalyzer/run.py gen

# 3. run the tests
python parserAnalyzer/run.py test

# 4. launch the chatbot
streamlit run main.py
```

> Your smart home is saved to `domus_state.json` in the project root. Use the **Reset everything** button in the sidebar to start over.

---

## Project structure

```text
smart-home-dsl/
├── main.py                       # Streamlit chat + live status panel
├── controller/
│   └── getResponseForUser.py     # text → lexer → parser → visitor → Op.action() → reply dict
├── module/
│   ├── ASTGeneration.py          # parse tree → AST (visitor)
│   ├── ASTUtils.py               # AST nodes: UnitLit, BoolLit, DeviceRef, BinExpr, and the 5 Ops
│   ├── utilFunction.py           # Environment: symbol table, type/mutability checks, unit coercion, rule engine
│   └── Database.py               # JSON persistence (atomic writes, corrupt-file recovery)
├── parserAnalyzer/
│   ├── Domus.g4                  # the ANTLR4 grammar
│   ├── run.py                    # `gen` and `test` commands
│   ├── CompiledFiles/            # generated by ANTLR (after `run.py gen`)
│   └── tests/                    # test_semantics.py · test_pipeline.py
├── requirements.txt
├── PROJECT_SPEC.md               # full spec, design decisions, live status tracker
└── README.md
```

---

## Testing

- **`test_semantics.py`** has 46 tests of the type checker, mutability rules, unit coercion, reactive rules and persistence. They need no ANTLR and use hand-derived expected values (for example `80F = 26.67C`, `30C = 86F`). A mutation check confirmed they catch realistic bugs.
- **`test_pipeline.py`** has 15 end-to-end tests through all 5 stages, including every must-demo rejection. They skip themselves until you run `python parserAnalyzer/run.py gen`.

---

## Status

| | |
|---|---|
| WIP | Semantic layer: symbol table, dimensional types, mutability, unit coercion, reactive rules, JSON persistence (**tested**) |
| WIP | Grammar, visitor, controller, Streamlit GUI: **written, awaiting first local run** with ANTLR |
| WIP | MongoDB backend · rule/device deletion · hours unit · live-demo script |

The live tracker, design decisions and open questions are in [`PROJECT_SPEC.md`](PROJECT_SPEC.md). **Update it whenever you change something**, so teammates always know what's done and what's next.

---

## Team Members

| Student ID                    | Student Name  |
| :----------------------------:|:-------------:|
| Nguyễn Hưng                   | ITCSIU24030   |
| Nguyễn Dương Đức Thịnh        | ITCSIU24081   |
| Nguyễn Phúc An                | ITCSIU24001   |

---

<div align="center">

*Built for the Principles of Programming Languages course.*

</div>
