"""Home Assistant export: HomeState -> automation drafts as YAML or JSON. Pure.

A rule can be exported when Home Assistant's numeric_state trigger can express it:
    when <room> <sensor> > or < <number with unit> then set <room> <device> to on|off
Thresholds are written in internal units (Celsius, seconds).
The export is all-or-nothing: one unsupported rule rejects the whole file.
"""
import json

import yaml

from module.ASTUtils import BinExpr, BoolLit, DeviceRef, RuleOp, UnitLit
from module.utilFunction import DomusError, Err, Ok, unwrap

THRESHOLD_KEYS = {">": "above", "<": "below"}


class ExportError(DomusError):
    label = "Export Error"


def automation(state, index, rule):
    """Ok(one automation) or Err(ExportError) if Home Assistant can't express the rule."""
    match rule:
        case RuleOp(cond=BinExpr(op, DeviceRef(room, device), UnitLit() as limit),
                    expr=BoolLit(on)) if (op in THRESHOLD_KEYS
                                          and state.rooms[room][device].kind == "sensor"):
            trigger = {"platform": "numeric_state", THRESHOLD_KEYS[op]: round(limit.normalized, 2),
                       "entity_id": "sensor.%s_%s" % (room, device)}
            action = {"service": "switch.turn_on" if on else "switch.turn_off",
                      "target": {"entity_id": "switch.%s_%s" % (rule.room, rule.device)}}
            return Ok({"id": "domus_rule_%d" % index, "alias": rule.text,
                       "trigger": [trigger], "action": [action]})
    return Err(ExportError(
        "Rule %d cannot be exported. Use a sensor above or below a numeric limit "
        "and an on/off action." % index, reason="unsupported_rule", index=index))


def home_assistant_automations(state):
    """Ok([automation, ...]) or the Err of the first rule that can't be exported."""
    results = [automation(state, i, rule) for i, (rule, _) in enumerate(state.rules, 1)]
    failed = next((r for r in results if isinstance(r, Err)), None)
    if failed is not None:
        return failed
    return Ok([r.value for r in results if isinstance(r, Ok)])


def export_home_assistant_yaml(state):
    """YAML text for automations.yaml. Raises ExportError for an unsupported rule."""
    return yaml.safe_dump(unwrap(home_assistant_automations(state)), sort_keys=False)


def export_home_assistant_json(state):
    """The same automations as JSON. Raises ExportError for an unsupported rule."""
    return json.dumps(unwrap(home_assistant_automations(state)), indent=2)
