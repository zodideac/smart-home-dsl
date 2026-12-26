"""Stage 5: semantic verification, domain logic and storage glue.

Functional core
  `HomeState` is an immutable snapshot of the house: the Symbol Table
  (rooms -> devices) plus the registered rules and their edge-trigger latches.
  `step(state, op)` is the one pure transition: Ok((next_state, reply)) or Err(error).
  For every command it
    1. looks the room/device up            (Scope check      -> ScopeError)
    2. checks hardware mutability          (set vs simulate  -> MutabilityError)
    3. statically type-checks expressions  (Temp/Time/Bool   -> DomusTypeError)
    4. coerces units, checks manual sets against active rules, and builds the next HomeState
    5. after `set` or `simulate`, fires `when` rules whose condition just became true (edge-triggered)

Imperative shell
  `Environment` holds the current HomeState and the Database. It runs `step`,
  saves the next state, then makes it current.

Only a fully validated transition can be committed, so a rejected command changes nothing.
"""
import operator
from dataclasses import dataclass, field, replace
from functools import reduce
from types import MappingProxyType

from module.ASTUtils import (ARITH_OPS, BASE_UNITS, ORDER_OPS, TYPE_NAMES, UNIT_DTYPES,
                             BinExpr, BoolLit, DeclareOp, DeleteRuleOp, DeviceRef, RemoveOp, MutateOp,
                             QueryOp, RuleOp, ShowOp, UnitLit, convert_unit, fmt_num)
from module.Database import Database

QUERY_UNITS = {"celsius": "C", "fahrenheit": "F", "seconds": "S", "minutes": "M"}
TEMP_MIN_C, TEMP_MAX_C = -30.0, 60.0


def temperature_bounds(unit):
    """Inclusive limits in the unit selected by the user."""
    convert = convert_unit("C")(unit)
    return convert(TEMP_MIN_C), convert(TEMP_MAX_C)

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


class TemperatureRangeError(DomusError):
    label = "Temperature Range Error"

    def __init__(self, value):
        low_f, high_f = temperature_bounds("F")
        super().__init__(
            f"Temperature must be between {TEMP_MIN_C:g}°C and {TEMP_MAX_C:g}°C "
            f"({low_f:g}°F to {high_f:g}°F), inclusive.",
            reason="temperature_range", value=value, minimum=TEMP_MIN_C, maximum=TEMP_MAX_C)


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


# --------------------------------------------------------------------- history
UNDO_LIMIT = 30


@dataclass(frozen=True)
class History:
    """Committed states, oldest first. The last one is the current house.
    Unchanged parts are shared between states, so keeping many is cheap."""
    states: tuple = (HomeState(),)

    @property
    def current(self):
        return self.states[-1]

    @property
    def can_undo(self):
        return len(self.states) > 1

    def push(self, state):
        """Add the next house; the oldest states drop off past UNDO_LIMIT undos."""
        return History((self.states + (state,))[-(UNDO_LIMIT + 1):])

    def undo(self):
        """Ok(history without its last state) or Err if there is nothing to undo."""
        if not self.can_undo:
            return Err(DomusError("Nothing to undo.", reason="empty_history"))
        return Ok(History(self.states[:-1]))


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
    """Evaluate a type-checked expression in internal units (F->C, m->s)."""
    return _evaluate(state, e)[0]


def _evaluate(state, e):
    """Carry the dimension so a comparison cannot hide an invalid temperature."""
    match e:
        case UnitLit():
            value, dtype = e.normalized, e.dtype
        case BoolLit(value):
            return value, "bool"
        case DeviceRef(room, device):
            dev = state.rooms[room][device]
            value, dtype = dev.value, dev.dtype
        case BinExpr(op, left, right):
            lhs, dtype = _evaluate(state, left)
            rhs, _ = _evaluate(state, right)
            value = OPERATORS[op](lhs, rhs)
            if op not in ARITH_OPS:
                return value, "bool"
        case _:
            raise TypeError("unknown expression %r" % (e,))
    if dtype == "temp" and not TEMP_MIN_C <= value <= TEMP_MAX_C:
        raise TemperatureRangeError(value)
    return value, dtype


def _check_constants(state, expr):
    """Only constant parts of a rule action are known before it fires."""
    if not extract_refs(expr):
        eval_expr(state, expr)
    elif isinstance(expr, BinExpr):
        _check_constants(state, expr.left)
        _check_constants(state, expr.right)


# ------------------------------------------------------------------ rules
def compile_rule(rule):
    """Turn a rule's AST into two closures over it:
    predicate(state) -> bool (when to fire), transform(state) -> state (what it does)."""
    def predicate(state):
        return bool(eval_expr(state, rule.cond))

    def transform(state):
        return state.with_value(rule.room, rule.device, eval_expr(state, rule.expr))

    return predicate, transform


def fire_rules(state):
    """Edge-triggered: a rule runs only when its condition goes false -> true.
    One pass, in registration order; later rules see the effects of earlier ones.
    Returns (next_state, fired)."""
    def visit(acc, pair):
        current, latches, fired = acc
        rule, was_true = pair
        predicate, transform = compile_rule(rule)
        now = predicate(current)
        if now and not was_true:
            after = transform(current)
            fired += (_fired(rule, current, after),)
            current = after
        return current, latches + (now,), fired

    end, latches, fired = reduce(visit, state.rules, (state, (), ()))
    # A rule whose condition no longer holds (even by its own action) is ready again.
    rules = [(rule, now and compile_rule(rule)[0](end))
             for (rule, _), now in zip(state.rules, latches)]
    return replace(end, rules=rules), list(fired)


def _fired(rule, before, after):
    old = before.rooms[rule.room][rule.device]
    new = after.rooms[rule.room][rule.device]
    return {"rule": rule.text, "target": "%s.%s" % (rule.room, rule.device),
            "value": format_value(new.dtype, new.value), "changed": old.value != new.value}


def format_value(dtype, value, unit=None):
    """Display a stored value. unit is a query word like 'fahrenheit' (None = internal unit)."""
    if dtype == "bool":
        return "on" if value else "off"
    base = BASE_UNITS[dtype]
    shown = QUERY_UNITS[unit] if unit else base
    suffix = shown if dtype == "temp" else shown.lower()
    return fmt_num(convert_unit(base)(shown)(value)) + suffix


def _row(name, dev):
    return {"name": name, "kind": dev.kind, "type": TYPE_NAMES[dev.dtype],
            "value": format_value(dev.dtype, dev.value)}


def _wrong_value(room, device, expected, got, by_rule):
    template = ("%s.%s holds %s, but the rule sets it to %s." if by_rule
                else "%s.%s holds %s, but the value given is %s.")
    return Err(DomusTypeError(template % (room, device, TYPE_NAMES[expected], TYPE_NAMES[got]),
                              reason="wrong_value", room=room, device=device,
                              expected=TYPE_NAMES[expected], got=TYPE_NAMES[got]))


# ------------------------------------------------------------------ step
def step(state, op):
    """The pure transition: Ok((next_state, reply)) or Err(error).
    Read-only commands return the same state object they were given."""
    try:
        return _transition(state, op)
    except TemperatureRangeError as error:
        # Discard the entire candidate, including any earlier actions and latches.
        return Err(error)


def _transition(state, op):
    match op:
        case DeclareOp():
            return _declare(state, op)
        case MutateOp():
            return _mutate(state, op)
        case RuleOp():
            return _add_rule(state, op)
        case RemoveOp():
            return _remove(state, op)
        case DeleteRuleOp():
            return _delete_rule(state, op)
        case QueryOp():
            return _query(state, op)
        case ShowOp():
            return _show(state, op)
    raise TypeError("unknown command %r" % (op,))


def preview_what_if(state, room, sensor, value):
    """What-If: simulate a sensor reading without committing anything.
    value is an expression such as UnitLit(30, "C").
    Ok((preview_state, fired_rules)) or Err (unknown sensor, wrong type, ...)."""
    return step(state, MutateOp("simulate", room, sensor, value)).then(
        lambda result: Ok((result[0], result[1]["triggered"])))

def _label_key(room, device):
    """Word tuple matching how the UI reads `room device` (living_room.fan == living.room_fan)."""
    return tuple(part for part in f"{room}_{device}".split("_") if part)

def _declare(state, op):
    def no_duplicates(dtype):
        existing = state.rooms.get(op.room, {})
        clash = next((name for i, name in enumerate(op.names)
                      if name in existing or name in op.names[:i]), None)
        if clash is not None:
            return Err(ScopeError("Device '%s' is already declared in room '%s'." % (clash, op.room),
                                  reason="duplicate", room=op.room, device=clash))
        return Ok(dtype)
    def no_label_collisions(dtype):
        existing = {
            _label_key(room, dev): (room, dev)
            for room, devices in state.rooms.items()
            if room != op.room
            for dev in devices
        }
        for name in op.names:
            hit = existing.get(_label_key(op.room, name))
            if hit is not None:
                other_room, other_dev = hit
                return Err(ScopeError(
                    "Device '%s' in room '%s' collides with '%s.%s'." % (
                        name, op.room, other_room, other_dev),
                    reason="label_collision", room=op.room, device=name,
                    existing_room=other_room, existing_device=other_dev))
        return Ok(dtype)
    def add(dtype):
        # One Device shared by every name is safe: it can never change.
        device = Device(op.kind, dtype, eval_expr(state, op.expr))
        names = ["%s.%s" % (op.room, n) for n in op.names]
        return Ok((state.with_devices(op.room, op.names, device),
                   {"declared": names, "message": "Declared %s %s (%s)." % (
                       op.kind, ", ".join(names), TYPE_NAMES[dtype])}))

    return check_expr(state, op.expr).then(no_duplicates).then(no_label_collisions).then(add)


def _manual_conflict(state, op, dev, requested):
    """Return the first active rule opposing a manual set, without firing any rules."""
    for index, (rule, _) in enumerate(state.rules, 1):
        if (rule.room, rule.device) != (op.room, op.device):
            continue
        # A set can change a condition without updating its simulation latch.
        if not eval_expr(state, rule.cond):
            continue
        required = eval_expr(state, rule.expr)
        if required == requested:
            continue
        readings = []
        for ref in dict.fromkeys(extract_refs(rule.cond)):
            source = state.rooms[ref.room][ref.device]
            readings.append((ref.room, ref.device, format_value(source.dtype, source.value)))
        return RuleError(
            f"Manual set of {op.room}.{op.device} conflicts with rule {index}: {rule.text}.",
            reason="automation_conflict", index=index, room=op.room, device=op.device,
            requested=format_value(dev.dtype, requested), required=format_value(dev.dtype, required),
            condition=str(rule.cond), readings=readings)
    return None


def _mutate(state, op):
    target = "%s.%s" % (op.room, op.device)
    where = {"room": op.room, "device": op.device, "verb": op.verb}

    def mutable(dev):
        if op.verb == "set" and dev.kind != "actuator":
            return Err(MutabilityError("%s is a read-only sensor. Use 'simulate' to change it." % target,
                                       reason="read_only", **where))
        if op.verb == "simulate" and dev.kind != "sensor":
            return Err(MutabilityError(
                "%s is an actuator. 'simulate' only applies to sensors; use 'set'." % target,
                reason="not_sensor", **where))
        return Ok(dev)

    def value_fits(dev):
        return check_expr(state, op.expr).then(
            lambda vtype: Ok(dev) if vtype == dev.dtype
            else _wrong_value(op.room, op.device, dev.dtype, vtype, by_rule=False))

    def apply(dev):
        value = eval_expr(state, op.expr)
        if op.verb == "set":
            conflict = _manual_conflict(state, op, dev, value)
            if conflict is not None:
                return Err(conflict)
        after = state.with_value(op.room, op.device, value)
        after, triggered = fire_rules(after)
        shown = format_value(dev.dtype, after.rooms[op.room][op.device].value)
        lines = ["%s is now %s." % (target, shown)] + ["Rule fired: %s" % t["rule"] for t in triggered]
        return Ok((after, {"changed": target, "value": shown, "triggered": triggered,
                           "message": "\n".join(lines)}))

    return lookup(state, op.room, op.device).then(mutable).then(value_fits).then(apply)


def _threshold(state, cond):
    """(sensor, limit, predicate) if cond compares one sensor with a constant, else None."""
    match cond:
        case BinExpr(op, DeviceRef() as ref, other) if not extract_refs(other):
            limit = eval_expr(state, other)
            return ref, limit, lambda x: OPERATORS[op](x, limit)
        case BinExpr(op, other, DeviceRef() as ref) if not extract_refs(other):
            limit = eval_expr(state, other)
            return ref, limit, lambda x: OPERATORS[op](limit, x)
    return None


def conflicting_rules(state, new):
    """Numbers of saved rules that set the same device differently while both
    conditions can be true. Only single sensor-to-constant comparisons are checked."""
    mine = _threshold(state, new.cond)
    if mine is None:
        return []
    found = []
    for number, (rule, _) in enumerate(state.rules, 1):
        theirs = _threshold(state, rule.cond)
        if (theirs is None or theirs[0] != mine[0]
                or (rule.room, rule.device) != (new.room, new.device)
                or eval_expr(state, rule.expr) == eval_expr(state, new.expr)):
            continue
        a, b = mine[1], theirs[1]
        points = (a - 0.5, a, a + 0.5, (a + b) / 2, b - 0.5, b, b + 0.5)
        if any(mine[2](x) and theirs[2](x) for x in points):
            found.append(number)
    return found


def _add_rule(state, op):
    def is_condition(ctype):
        if ctype != "bool":
            return Err(DomusTypeError(
                "A rule condition must be a comparison or Bool, not %s." % TYPE_NAMES[ctype],
                reason="not_boolean", got=TYPE_NAMES[ctype]))
        return lookup(state, op.room, op.device)

    def actuator(dev):
        if dev.kind != "actuator":
            return Err(MutabilityError(
                "%s.%s is a read-only sensor; a rule can only 'set' actuators." % (op.room, op.device),
                reason="read_only", room=op.room, device=op.device, verb="rule"))
        return Ok(dev)

    def value_fits(dev):
        return check_expr(state, op.expr).then(
            lambda vtype: Ok(dev) if vtype == dev.dtype
            else _wrong_value(op.room, op.device, dev.dtype, vtype, by_rule=True))

    def not_duplicate(_):
        rules = [rule for rule, _ in state.rules]
        if op in rules:           # value equality of frozen nodes
            index = rules.index(op) + 1
            return Err(RuleError("That rule is already registered (rule %d)." % index,
                                 reason="duplicate", index=index))
        return Ok(op)

    def add(_):
        _check_constants(state, op.expr)
        predicate, _transform = compile_rule(op)
        # Registering never fires; a rule that is already true waits for its
        # next false -> true transition.
        after = state.with_rule(op, predicate(state))
        index = len(after.rules)
        reply = {"rule": op.text, "index": index,
                 "message": "Rule %d registered: %s" % (index, op.text)}
        if clashes := conflicting_rules(state, op):      # saved anyway, but say so
            reply["warning"] = (
                "Check your limits: this rule and rule %s set %s.%s differently, and both conditions "
                "can be true at once, so it may not switch when you expect."
                % (", ".join(map(str, clashes)), op.room, op.device))
        return Ok((after, reply))

    return (check_expr(state, op.cond).then(is_condition).then(actuator)
            .then(value_fits).then(not_duplicate).then(add))


def rules_using(state, room, device=None):
    """Rules that read or drive a device (or anything in the room, if device is None)."""
    def uses(rule):
        pairs = [(rule.room, rule.device)] + [
            (ref.room, ref.device) for e in (rule.cond, rule.expr) for ref in extract_refs(e)]
        return any(r == room and device in (None, d) for r, d in pairs)
    return [rule for rule, _ in state.rules if uses(rule)]


def _remove(state, op):
    if op.room not in state.rooms or (op.device and op.device not in state.rooms[op.room]):
        return Err(ScopeError("That room or device no longer exists.",
                              reason="unknown_device", room=op.room, device=op.device))
    rooms = {room: dict(devices) for room, devices in state.rooms.items()}
    if op.device:
        del rooms[op.room][op.device]
    if not op.device or not rooms[op.room]:
        del rooms[op.room]
    dead = rules_using(state, op.room, op.device)
    rules = [(rule, latch) for rule, latch in state.rules if rule not in dead]
    return Ok((replace(state, rooms=rooms, rules=rules), {"removed_rules": len(dead)}))


def _delete_rule(state, op):
    count = len(state.rules)
    if not 1 <= op.index <= count:
        return Err(RuleError("Rule %d does not exist (there are %d rules)." % (op.index, count),
                             reason="missing", index=op.index, count=count))
    removed, _ = state.rules[op.index - 1]
    return Ok((state.without_rule(op.index - 1),
               {"deleted": removed.text,
                "message": "Rule %d deleted: %s" % (op.index, removed.text)}))


def _query(state, op):
    if op.device is None:
        if op.room not in state.rooms:
            return Err(ScopeError("Room '%s' is not declared." % op.room,
                                  reason="unknown_room", room=op.room, device=None))
        devices = [_row(n, d) for n, d in state.rooms[op.room].items()]
        lines = ["Status of %s:" % op.room] + [
            "- %s (%s) = %s" % (d["name"], d["kind"], d["value"]) for d in devices]
        return Ok((state, {"room": op.room, "devices": devices, "message": "\n".join(lines)}))

    def in_unit(dev):
        if op.unit is not None and UNIT_DTYPES[QUERY_UNITS[op.unit]] != dev.dtype:
            return Err(DomusTypeError("%s.%s holds %s and cannot be shown in %s." % (
                op.room, op.device, TYPE_NAMES[dev.dtype], op.unit),
                reason="unit", room=op.room, device=op.device,
                expected=TYPE_NAMES[dev.dtype], unit=op.unit))
        shown = format_value(dev.dtype, dev.value, op.unit)
        return Ok((state, {"room": op.room, "device": op.device, "value": shown,
                           "message": "%s %s is %s." % (op.room, op.device, shown)}))

    return lookup(state, op.room, op.device).then(in_unit)


def _show(state, op):
    if op.target == "devices":
        devices = [dict(_row(n, d), room=r)
                   for r, ds in state.rooms.items() for n, d in ds.items()]
        lines = ["- %s.%s (%s) = %s" % (d["room"], d["name"], d["kind"], d["value"])
                 for d in devices] or ["No devices declared yet."]
        return Ok((state, {"devices": devices, "message": "\n".join(lines)}))
    if op.target == "rules":
        texts = [rule.text for rule, _ in state.rules]
        lines = ["%d. %s" % (i, t) for i, t in enumerate(texts, 1)] or ["No rules registered yet."]
        return Ok((state, {"rules": texts, "message": "\n".join(lines)}))
    symbols = [{"room": r, "name": n, "kind": d.kind, "type": TYPE_NAMES[d.dtype]}
               for r, ds in state.rooms.items() for n, d in ds.items()]
    lines = ["- %s.%s : %s %s" % (sym["room"], sym["name"], sym["kind"], sym["type"])
             for sym in symbols] or ["Symbol table is empty."]
    return Ok((state, {"symbols": symbols, "message": "\n".join(lines)}))


def snapshot(state):
    """Display view of a house (formatted values, rule texts) for the GUI."""
    return {"rooms": {r: {n: {"kind": d.kind, "type": TYPE_NAMES[d.dtype],
                              "value": format_value(d.dtype, d.value)}
                          for n, d in ds.items()}
                      for r, ds in state.rooms.items()},
            "rules": [rule.text for rule, _ in state.rules]}


# ----------------------------------------------------------------- environment
def _restore_home(state):
    """Adapt legacy temperatures in memory. Never execute actions during load."""
    changes = []
    for room, devices in state.rooms.items():
        for name, dev in devices.items():
            if dev.dtype == "temp" and not TEMP_MIN_C <= dev.value <= TEMP_MAX_C:
                bounded = max(TEMP_MIN_C, min(TEMP_MAX_C, dev.value))
                state = state.with_value(room, name, bounded)
                changes.append(f"{room}.{name} adjusted from {dev.value:g}°C to {bounded:g}°C.")

    rules = []
    for rule, _ in state.rules:
        try:
            _check_constants(state, rule.cond)
            _check_constants(state, rule.expr)
        except TemperatureRangeError:
            changes.append(f"Skipped out-of-range rule: {rule.text}.")
            continue
        try:
            latch = bool(eval_expr(state, rule.cond))
        except TemperatureRangeError:
            # A dynamic expression can become valid again on the next simulation.
            latch = False
        rules.append((rule, latch))
    return replace(state, rules=rules), changes


class Environment:
    """Imperative shell: the undo History plus the Database.
    `run(op)` is the only way in; `commit` is the only side effect."""

    def __init__(self, db=None):
        self.db = db if db is not None else Database(None)
        state, self.load_warnings = _restore_home(HomeState.from_dict(self.db.load()))
        self.history = History((state,))

    def run(self, op):
        """Run one command: the pure step, then commit. Raises the DomusError on failure."""
        state, reply = unwrap(step(self.state, op))
        if state is not self.state:          # read-only commands write nothing
            self.commit(self.history.push(state))
        return dict({"ok": True, "op": type(op).__name__}, **reply)

    def undo(self):
        """Go back one committed state (latches included). Raises if there is none."""
        self.commit(unwrap(self.history.undo()))
        return {"ok": True, "op": "Undo", "message": "Restored the previous home."}

    def commit(self, history):
        """Make `history` current. Save first, then switch: if saving fails, nothing changes."""
        if self.load_warnings:
            self.db.backup()
        self.db.save(history.current.to_dict())
        self.load_warnings = []
        self.history = history

    # ---- read-only views (the UI and the controller read these) -------------
    @property
    def state(self):
        return self.history.current

    @property
    def rooms(self):
        return self.state.rooms

    @property
    def rules(self):
        return tuple(rule for rule, _ in self.state.rules)

    def lookup(self, room, device):
        return unwrap(lookup(self.state, room, device))

    def snapshot(self):
        return snapshot(self.state)
