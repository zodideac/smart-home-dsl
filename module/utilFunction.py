"""Stage 5: semantic verification, domain logic and storage glue.

`HomeState` is an immutable snapshot of the house: the Symbol Table
(rooms -> devices) plus the registered rules and their edge-trigger latches.
A command never edits a HomeState; it builds a new one.

`Environment` is the imperative shell: it holds the current HomeState and the
Database. Every Op hands itself to the matching Environment method, which

  1. looks the room/device up            (Scope check      -> ScopeError)
  2. checks hardware mutability          (set vs simulate  -> MutabilityError)
  3. statically type-checks expressions  (Temp/Time/Bool   -> DomusTypeError)
  4. coerces units (F->C, m->s) and builds the next HomeState
  5. after a `simulate`, fires `when` rules whose condition just became true (edge-triggered)
  6. saves the next state, then makes it current, and returns a dict for the chat bubble.

All checks run BEFORE the next state is built, so a rejected command changes nothing.
"""
import operator
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from module.ASTUtils import (ARITH_OPS, BASE_UNITS, ORDER_OPS, TYPE_NAMES, UNIT_DTYPES,
                             BinExpr, BoolLit, DeviceRef, RuleOp, UnitLit, convert_unit,
                             fmt_num)
from module.Database import Database

QUERY_UNITS = {"celsius": "C", "fahrenheit": "F", "seconds": "S", "minutes": "M"}

# First-class functions: each operator symbol maps to the function that computes it.
OPERATORS = {"+": operator.add, "-": operator.sub,
             ">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le,
             "==": operator.eq, "!=": operator.ne}


# ---------------------------------------------------------------------- errors
class DomusError(Exception):
    """`message` is the technical text. `fields` holds the same facts as data,
    so the coach can read them instead of parsing the message."""
    label = "Error"

    def __init__(self, message, **fields):
        super().__init__(message)
        self.message = message
        self.fields = fields


class DomusSyntaxError(DomusError):
    label = "Syntax Error"       # raised at Stage 3 (parser / lexer)

    def __init__(self, message, line=1, column=1, offending=None, expected=(), hint=None):
        super().__init__(message)
        self.line = line
        self.column = column          # 1-based
        self.offending = offending    # the text the parser choked on, or None
        self.expected = list(expected)  # human-readable alternatives
        self.hint = hint
        self.explanation = message

    def with_explanation(self, text):
        self.explanation = text
        return self


class DomusTypeError(DomusError):
    label = "Type Error"


class MutabilityError(DomusError):
    label = "Mutability Error"


class ScopeError(DomusError):
    label = "Scope Error"


class RuleError(DomusError):
    label = "Rule Error"


# ---------------------------------------------------------------------- results
@dataclass(frozen=True)
class Ok:
    value: object

    def then(self, f):
        """Pass the value on to the next check."""
        return f(self.value)


@dataclass(frozen=True)
class Err:
    error: DomusError

    def then(self, f):
        """Skip the remaining checks: the first error wins."""
        return self


def unwrap(result):
    """Shell helper: Ok -> its value, Err -> raise (v1 callers expect exceptions)."""
    match result:
        case Ok(value):
            return value
        case Err(error):
            raise error


# ------------------------------------------------------------------ home state
@dataclass(frozen=True)
class Device:
    kind: str                 # 'sensor' | 'actuator'
    dtype: str                # 'temp' | 'time' | 'bool'
    value: float | bool       # Celsius | seconds | on/off


def _freeze_rooms(rooms):
    """Copy into read-only mappings, so no one can edit the house in place."""
    return MappingProxyType({room: MappingProxyType(dict(devices))
                             for room, devices in rooms.items()})


@dataclass(frozen=True)
class HomeState:
    """rooms: {room: {name: Device}}.  rules: ((RuleOp, was_true), ...)
    was_true is the rule's edge-trigger latch: its condition at the last evaluation."""
    rooms: MappingProxyType = field(default_factory=dict)
    rules: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, "rooms", _freeze_rooms(self.rooms))
        object.__setattr__(self, "rules", tuple(self.rules))

    # Nothing inside can change, so a copy is the same object.
    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def with_devices(self, room, names, device):
        rooms = dict(self.rooms)
        rooms[room] = dict(rooms.get(room, {}), **{name: device for name in names})
        return replace(self, rooms=rooms)

    def with_value(self, room, name, value):
        device = replace(self.rooms[room][name], value=value)
        return self.with_devices(room, [name], device)

    def with_rule(self, rule, was_true):
        return replace(self, rules=self.rules + ((rule, was_true),))

    def without_rule(self, index):
        """index is 0-based. The rule and its latch leave together."""
        return replace(self, rules=self.rules[:index] + self.rules[index + 1:])

    def to_dict(self):
        """JSON shape for Database. Latches are not saved."""
        return {"rooms": {r: {n: {"kind": d.kind, "dtype": d.dtype, "value": d.value}
                              for n, d in ds.items()}
                          for r, ds in self.rooms.items()},
                "rules": [rule.to_state() for rule, _ in self.rules]}

    @classmethod
    def from_dict(cls, data):
        """Latches start False; Environment recomputes them from current values."""
        rooms = {r: {n: Device(d["kind"], d["dtype"], d["value"]) for n, d in ds.items()}
                 for r, ds in data["rooms"].items()}
        return cls(rooms, [(RuleOp.from_state(r), False) for r in data["rules"]])


# ------------------------------------------------- lookup, typing, evaluation
# Pure functions of a given HomeState. Checks return Ok/Err instead of raising.
def lookup(state, room, device):
    """Ok(Device) or Err(ScopeError)."""
    if room not in state.rooms:
        return Err(ScopeError("Room '%s' is not declared." % room,
                              reason="unknown_room", room=room, device=device))
    if device not in state.rooms[room]:
        return Err(ScopeError("Device '%s' is not declared in room '%s'." % (device, room),
                              reason="unknown_device", room=room, device=device))
    return Ok(state.rooms[room][device])


def extract_refs(e):
    """Every DeviceRef in an expression, left to right (recursive)."""
    match e:
        case DeviceRef():
            return (e,)
        case BinExpr(_, left, right):
            return extract_refs(left) + extract_refs(right)
        case _:
            return ()


def check_scope(state, e):
    """Ok(e) if every device the expression reads is declared, else the first Err."""
    lookups = (lookup(state, ref.room, ref.device) for ref in extract_refs(e))   # lazy
    return next(filter(lambda r: isinstance(r, Err), lookups), Ok(e))


def type_of(state, e):
    """Static dimensional type: Ok('temp' | 'time' | 'bool') or Err(DomusTypeError)."""
    match e:
        case UnitLit():
            return Ok(e.dtype)
        case BoolLit():
            return Ok("bool")
        case DeviceRef(room, device):
            return lookup(state, room, device).then(lambda dev: Ok(dev.dtype))
        case BinExpr(op, left, right):
            match type_of(state, left), type_of(state, right):
                case Err() as failed, _:
                    return failed
                case _, Err() as failed:
                    return failed
                case Ok(lt), Ok(rt):
                    return _binary_type(e, lt, rt)
    raise TypeError("unknown expression %r" % (e,))


def _binary_type(e, lt, rt):
    if lt != rt:
        return Err(DomusTypeError(
            "'%s' cannot be applied to %s (%s) and %s (%s)." % (
                e.op, TYPE_NAMES[lt], e.left, TYPE_NAMES[rt], e.right),
            reason="mismatch", op=e.op, left=str(e.left), left_type=TYPE_NAMES[lt],
            right=str(e.right), right_type=TYPE_NAMES[rt]))
    if lt == "bool" and (e.op in ARITH_OPS or e.op in ORDER_OPS):
        return Err(DomusTypeError("'%s' cannot be applied to Bool values (%s)." % (e.op, e),
                                  reason="bool_math", op=e.op, expr=str(e)))
    return Ok(lt if e.op in ARITH_OPS else "bool")


def check_expr(state, e):
    """Scope pass, then type pass. Ok(dtype) or the first Err."""
    return check_scope(state, e).then(lambda _: type_of(state, e))


def eval_expr(state, e):
    """Value of a checked expression, in internal units (F->C, m->s)."""
    match e:
        case UnitLit():
            return e.normalized
        case BoolLit(value):
            return value
        case DeviceRef(room, device):
            return state.rooms[room][device].value
        case BinExpr(op, left, right):
            return OPERATORS[op](eval_expr(state, left), eval_expr(state, right))
    raise TypeError("unknown expression %r" % (e,))


def fire_rules(state):
    """Edge-triggered: a rule runs only when its condition goes false -> true.
    One pass, in registration order; later rules see the effects of earlier ones.
    Returns (next_state, fired)."""
    fired, rules = [], []
    for rule, was_true in state.rules:
        now = bool(eval_expr(state, rule.cond))
        if now and not was_true:
            new = eval_expr(state, rule.expr)
            dev = state.rooms[rule.room][rule.device]
            fired.append({"rule": rule.text, "target": "%s.%s" % (rule.room, rule.device),
                          "value": format_value(dev.dtype, new), "changed": dev.value != new})
            state = state.with_value(rule.room, rule.device, new)
        rules.append((rule, now))
    return replace(state, rules=rules), fired


def format_value(dtype, value, unit=None):
    """Display a stored value. unit is a query word like 'fahrenheit' (None = internal unit)."""
    if dtype == "bool":
        return "on" if value else "off"
    base = BASE_UNITS[dtype]
    shown = QUERY_UNITS[unit] if unit else base
    suffix = shown if dtype == "temp" else shown.lower()
    return fmt_num(convert_unit(base)(shown)(value)) + suffix


# ----------------------------------------------------------------- environment
class Environment:
    """Imperative shell: the current HomeState plus the Database."""

    def __init__(self, db=None):
        self.db = db if db is not None else Database(None)
        state = HomeState.from_dict(self.db.load())
        # Latches are recomputed from current values, so a reload never re-fires.
        self.state = replace(state, rules=[(rule, bool(eval_expr(state, rule.cond)))
                                           for rule, _ in state.rules])

    # ---- read-only views (the UI and the controller read these) -------------
    @property
    def rooms(self):
        return self.state.rooms

    @property
    def rules(self):
        return tuple(rule for rule, _ in self.state.rules)

    @property
    def _latched(self):
        return tuple(was_true for _, was_true in self.state.rules)

    # v1 compatibility: ui/studio.py assigns rooms, then rules, then _latched.
    @rooms.setter
    def rooms(self, rooms):
        self.state = replace(self.state, rooms=rooms)

    @rules.setter
    def rules(self, rules):
        latches = self._latched + (False,) * len(rules)
        self.state = replace(self.state, rules=zip(rules, latches))

    @_latched.setter
    def _latched(self, latches):
        self.state = replace(self.state, rules=zip(self.rules, latches))

    # ---- the pure core, unwrapped (Err becomes an exception here) ----------
    def lookup(self, room, device):
        return unwrap(lookup(self.state, room, device))

    def type_of(self, e):
        return unwrap(check_expr(self.state, e))

    def evaluate(self, e):
        return eval_expr(self.state, e)

    # ---- Op handlers --------------------------------------------------------
    def declare(self, op):
        dtype = self.type_of(op.expr)
        value = self.evaluate(op.expr)
        existing, seen = self.rooms.get(op.room, {}), set()
        for name in op.names:
            if name in existing or name in seen:
                raise ScopeError("Device '%s' is already declared in room '%s'." % (name, op.room),
                                 reason="duplicate", room=op.room, device=name)
            seen.add(name)
        # One Device shared by every name is safe: it can never change.
        self._commit(self.state.with_devices(op.room, op.names, Device(op.kind, dtype, value)))
        names = ["%s.%s" % (op.room, n) for n in op.names]
        return {"declared": names,
                "message": "Declared %s %s (%s)." % (op.kind, ", ".join(names), TYPE_NAMES[dtype])}

    def mutate(self, op):
        dev = self.lookup(op.room, op.device)
        target = "%s.%s" % (op.room, op.device)
        where = {"room": op.room, "device": op.device, "verb": op.verb}
        if op.verb == "set" and dev.kind != "actuator":
            raise MutabilityError("%s is a read-only sensor. Use 'simulate' to change it." % target,
                                  reason="read_only", **where)
        if op.verb == "simulate" and dev.kind != "sensor":
            raise MutabilityError("%s is an actuator. 'simulate' only applies to sensors; use 'set'." % target,
                                  reason="not_sensor", **where)
        vtype = self.type_of(op.expr)
        if vtype != dev.dtype:
            raise DomusTypeError("%s holds %s, but the value given is %s." % (
                target, TYPE_NAMES[dev.dtype], TYPE_NAMES[vtype]),
                reason="wrong_value", room=op.room, device=op.device,
                expected=TYPE_NAMES[dev.dtype], got=TYPE_NAMES[vtype])
        state = self.state.with_value(op.room, op.device, self.evaluate(op.expr))
        triggered = []
        if op.verb == "simulate":
            state, triggered = fire_rules(state)
        self._commit(state)
        shown = format_value(dev.dtype, state.rooms[op.room][op.device].value)
        lines = ["%s is now %s." % (target, shown)]
        lines += ["Rule fired: %s" % t["rule"] for t in triggered]
        return {"changed": target, "value": shown, "triggered": triggered,
                "message": "\n".join(lines)}

    def add_rule(self, op):
        ctype = self.type_of(op.cond)
        if ctype != "bool":
            raise DomusTypeError("A rule condition must be a comparison or Bool, not %s." % TYPE_NAMES[ctype],
                                 reason="not_boolean", got=TYPE_NAMES[ctype])
        dev = self.lookup(op.room, op.device)
        if dev.kind != "actuator":
            raise MutabilityError("%s.%s is a read-only sensor; a rule can only 'set' actuators." % (
                op.room, op.device), reason="read_only", room=op.room, device=op.device, verb="rule")
        vtype = self.type_of(op.expr)
        if vtype != dev.dtype:
            raise DomusTypeError("%s.%s holds %s, but the rule sets it to %s." % (
                op.room, op.device, TYPE_NAMES[dev.dtype], TYPE_NAMES[vtype]),
                reason="wrong_value", room=op.room, device=op.device,
                expected=TYPE_NAMES[dev.dtype], got=TYPE_NAMES[vtype])
        if op in self.rules:      # value equality of frozen nodes
            index = self.rules.index(op) + 1
            raise RuleError("That rule is already registered (rule %d)." % index,
                            reason="duplicate", index=index)
        # Registering never fires; a rule that is already true waits for its
        # next false -> true transition.
        self._commit(self.state.with_rule(op, bool(self.evaluate(op.cond))))
        return {"rule": op.text, "index": len(self.rules),
                "message": "Rule %d registered: %s" % (len(self.rules), op.text)}

    def delete_rule(self, op):
        if not 1 <= op.index <= len(self.rules):
            raise RuleError("Rule %d does not exist (there are %d rules)." % (
                op.index, len(self.rules)), reason="missing", index=op.index, count=len(self.rules))
        removed = self.rules[op.index - 1]
        self._commit(self.state.without_rule(op.index - 1))
        return {"deleted": removed.text,
                "message": "Rule %d deleted: %s" % (op.index, removed.text)}

    def query(self, op):
        if op.device is None:
            if op.room not in self.rooms:
                raise ScopeError("Room '%s' is not declared." % op.room,
                                 reason="unknown_room", room=op.room, device=None)
            devices = [self._row(n, d) for n, d in self.rooms[op.room].items()]
            lines = ["Status of %s:" % op.room] + [
                "- %s (%s) = %s" % (d["name"], d["kind"], d["value"]) for d in devices]
            return {"room": op.room, "devices": devices, "message": "\n".join(lines)}
        dev = self.lookup(op.room, op.device)
        if op.unit is not None and UNIT_DTYPES[QUERY_UNITS[op.unit]] != dev.dtype:
            raise DomusTypeError("%s.%s holds %s and cannot be shown in %s." % (
                op.room, op.device, TYPE_NAMES[dev.dtype], op.unit),
                reason="unit", room=op.room, device=op.device,
                expected=TYPE_NAMES[dev.dtype], unit=op.unit)
        shown = format_value(dev.dtype, dev.value, op.unit)
        return {"room": op.room, "device": op.device, "value": shown,
                "message": "%s %s is %s." % (op.room, op.device, shown)}

    def show(self, op):
        if op.target == "devices":
            devices = [dict(self._row(n, d), room=r)
                       for r, ds in self.rooms.items() for n, d in ds.items()]
            lines = ["- %s.%s (%s) = %s" % (d["room"], d["name"], d["kind"], d["value"])
                     for d in devices] or ["No devices declared yet."]
            return {"devices": devices, "message": "\n".join(lines)}
        if op.target == "rules":
            texts = [r.text for r in self.rules]
            lines = ["%d. %s" % (i, t) for i, t in enumerate(texts, 1)] or ["No rules registered yet."]
            return {"rules": texts, "message": "\n".join(lines)}
        symbols = [{"room": r, "name": n, "kind": d.kind, "type": TYPE_NAMES[d.dtype]}
                   for r, ds in self.rooms.items() for n, d in ds.items()]
        lines = ["- %s.%s : %s %s" % (s["room"], s["name"], s["kind"], s["type"])
                 for s in symbols] or ["Symbol table is empty."]
        return {"symbols": symbols, "message": "\n".join(lines)}

    # ---- helpers ------------------------------------------------------------
    def _row(self, name, dev):
        return {"name": name, "kind": dev.kind, "type": TYPE_NAMES[dev.dtype],
                "value": format_value(dev.dtype, dev.value)}

    def snapshot(self):
        """Read-only view for the GUI's live status panel."""
        return {"rooms": {r: {n: {"kind": d.kind, "type": TYPE_NAMES[d.dtype],
                                  "value": format_value(d.dtype, d.value)}
                              for n, d in ds.items()}
                          for r, ds in self.rooms.items()},
                "rules": [r.text for r in self.rules]}

    def _commit(self, state):
        """Save first, then switch: if saving fails, the current state is untouched."""
        self.db.save(state.to_dict())
        self.state = state

    def _save(self):
        self.db.save(self.state.to_dict())
