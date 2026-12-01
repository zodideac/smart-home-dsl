"""Stage 5: semantic verification, domain logic and storage glue.

`Environment` owns the Symbol Table (rooms -> devices) and the registered rules.
Every Op hands itself to the matching Environment method, which

  1. looks the room/device up            (Scope check      -> ScopeError)
  2. checks hardware mutability          (set vs simulate  -> MutabilityError)
  3. statically type-checks expressions  (Temp/Time/Bool   -> DomusTypeError)
  4. coerces units (F->C, m->s) and mutates state
  5. after a `simulate`, fires `when` rules whose condition just became true (edge-triggered)
  6. persists via Database and returns a dict for the chat bubble.

All checks run BEFORE any state is touched, so a rejected command changes nothing.
"""
from module.ASTUtils import (ARITH_OPS, ORDER_OPS, TYPE_NAMES, BinExpr, BoolLit,
                             DeviceRef, RuleOp, UnitLit, fmt_num)
from module.Database import Database

UNIT_DTYPES = {"celsius": "temp", "fahrenheit": "temp",
               "seconds": "time", "minutes": "time"}


# ---------------------------------------------------------------------- errors
class DomusError(Exception):
    label = "Error"

    def __init__(self, message):
        super().__init__(message)
        self.message = message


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


# --------------------------------------------------------------------- devices
class Device:
    def __init__(self, kind, dtype, value):
        self.kind = kind        # 'sensor' | 'actuator'
        self.dtype = dtype      # 'temp' | 'time' | 'bool'
        self.value = value      # Celsius float | seconds float | bool


def format_value(dtype, value, unit=None):
    if dtype == "bool":
        return "on" if value else "off"
    if dtype == "temp":
        if unit == "fahrenheit":
            return fmt_num(value * 9 / 5 + 32) + "F"
        return fmt_num(value) + "C"
    if unit == "minutes":
        return fmt_num(value / 60) + "m"
    return fmt_num(value) + "s"


# ----------------------------------------------------------------- environment
class Environment:
    def __init__(self, db=None):
        self.db = db if db is not None else Database(None)
        state = self.db.load()
        self.rooms = {
            room: {name: Device(d["kind"], d["dtype"], d["value"])
                   for name, d in devices.items()}
            for room, devices in state["rooms"].items()}
        self.rules = [RuleOp.from_state(r) for r in state["rules"]]
        # Edge-trigger latches, parallel to self.rules: was the condition true
        # at the last evaluation? Not persisted; recomputed from current values
        # so that reloading a saved house never re-fires anything.
        self._latched = [bool(self.evaluate(r.cond)) for r in self.rules]

    # ---- symbol table -------------------------------------------------------
    def lookup(self, room, device):
        if room not in self.rooms:
            raise ScopeError("Room '%s' is not declared." % room)
        if device not in self.rooms[room]:
            raise ScopeError("Device '%s' is not declared in room '%s'." % (device, room))
        return self.rooms[room][device]

    # ---- static dimensional type checking -----------------------------------
    def type_of(self, e):
        if isinstance(e, UnitLit):
            return e.dtype
        if isinstance(e, BoolLit):
            return "bool"
        if isinstance(e, DeviceRef):
            return self.lookup(e.room, e.device).dtype
        if isinstance(e, BinExpr):
            lt, rt = self.type_of(e.left), self.type_of(e.right)
            if lt != rt:
                raise DomusTypeError("'%s' cannot be applied to %s (%s) and %s (%s)." % (
                    e.op, TYPE_NAMES[lt], e.left, TYPE_NAMES[rt], e.right))
            if lt == "bool" and (e.op in ARITH_OPS or e.op in ORDER_OPS):
                raise DomusTypeError("'%s' cannot be applied to Bool values (%s)." % (e.op, e))
            return lt if e.op in ARITH_OPS else "bool"
        raise TypeError("unknown expression %r" % (e,))

    # ---- evaluation (with implicit unit coercion) ---------------------------
    def evaluate(self, e):
        if isinstance(e, UnitLit):
            return e.normalized
        if isinstance(e, BoolLit):
            return e.value
        if isinstance(e, DeviceRef):
            return self.lookup(e.room, e.device).value
        left, right = self.evaluate(e.left), self.evaluate(e.right)
        return {"+": lambda: left + right, "-": lambda: left - right,
                ">": lambda: left > right, "<": lambda: left < right,
                ">=": lambda: left >= right, "<=": lambda: left <= right,
                "==": lambda: left == right, "!=": lambda: left != right}[e.op]()

    # ---- Op handlers --------------------------------------------------------
    def declare(self, op):
        dtype = self.type_of(op.expr)
        value = self.evaluate(op.expr)
        existing, seen = self.rooms.get(op.room, {}), set()
        for name in op.names:
            if name in existing or name in seen:
                raise ScopeError("Device '%s' is already declared in room '%s'." % (name, op.room))
            seen.add(name)
        room = self.rooms.setdefault(op.room, {})
        for name in op.names:
            room[name] = Device(op.kind, dtype, value)
        self._save()
        names = ["%s.%s" % (op.room, n) for n in op.names]
        return {"declared": names,
                "message": "Declared %s %s (%s)." % (op.kind, ", ".join(names), TYPE_NAMES[dtype])}

    def mutate(self, op):
        dev = self.lookup(op.room, op.device)
        target = "%s.%s" % (op.room, op.device)
        if op.verb == "set" and dev.kind != "actuator":
            raise MutabilityError("%s is a read-only sensor. Use 'simulate' to change it." % target)
        if op.verb == "simulate" and dev.kind != "sensor":
            raise MutabilityError("%s is an actuator. 'simulate' only applies to sensors; use 'set'." % target)
        vtype = self.type_of(op.expr)
        if vtype != dev.dtype:
            raise DomusTypeError("%s holds %s, but the value given is %s." % (
                target, TYPE_NAMES[dev.dtype], TYPE_NAMES[vtype]))
        dev.value = self.evaluate(op.expr)
        triggered = self._fire_rules() if op.verb == "simulate" else []
        self._save()
        shown = format_value(dev.dtype, dev.value)
        lines = ["%s is now %s." % (target, shown)]
        lines += ["Rule fired: %s" % t["rule"] for t in triggered]
        return {"changed": target, "value": shown, "triggered": triggered,
                "message": "\n".join(lines)}

    def add_rule(self, op):
        ctype = self.type_of(op.cond)
        if ctype != "bool":
            raise DomusTypeError("A rule condition must be a comparison or Bool, not %s." % TYPE_NAMES[ctype])
        dev = self.lookup(op.room, op.device)
        if dev.kind != "actuator":
            raise MutabilityError("%s.%s is a read-only sensor; a rule can only 'set' actuators." % (
                op.room, op.device))
        vtype = self.type_of(op.expr)
        if vtype != dev.dtype:
            raise DomusTypeError("%s.%s holds %s, but the rule sets it to %s." % (
                op.room, op.device, TYPE_NAMES[dev.dtype], TYPE_NAMES[vtype]))
        if any(r.to_state() == op.to_state() for r in self.rules):
            raise RuleError("That rule is already registered (rule %d)." % (
                next(i for i, r in enumerate(self.rules, 1) if r.to_state() == op.to_state())))
        self.rules.append(op)
        # Registering never fires; a rule that is already true waits for its
        # next false -> true transition.
        self._latched.append(bool(self.evaluate(op.cond)))
        self._save()
        return {"rule": op.text, "index": len(self.rules),
                "message": "Rule %d registered: %s" % (len(self.rules), op.text)}

    def delete_rule(self, op):
        if not 1 <= op.index <= len(self.rules):
            raise RuleError("Rule %d does not exist (there are %d rules)." % (
                op.index, len(self.rules)))
        removed = self.rules.pop(op.index - 1)
        self._latched.pop(op.index - 1)
        self._save()
        return {"deleted": removed.text,
                "message": "Rule %d deleted: %s" % (op.index, removed.text)}

    def query(self, op):
        if op.device is None:
            if op.room not in self.rooms:
                raise ScopeError("Room '%s' is not declared." % op.room)
            devices = [self._row(n, d) for n, d in self.rooms[op.room].items()]
            lines = ["Status of %s:" % op.room] + [
                "- %s (%s) = %s" % (d["name"], d["kind"], d["value"]) for d in devices]
            return {"room": op.room, "devices": devices, "message": "\n".join(lines)}
        dev = self.lookup(op.room, op.device)
        if op.unit is not None and UNIT_DTYPES[op.unit] != dev.dtype:
            raise DomusTypeError("%s.%s holds %s and cannot be shown in %s." % (
                op.room, op.device, TYPE_NAMES[dev.dtype], op.unit))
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

    def _fire_rules(self):
        """Edge-triggered: a rule runs only when its condition goes false -> true
        since the last evaluation. Rules are checked once, in registration order,
        and later rules see the effects of earlier ones."""
        fired = []
        for i, rule in enumerate(self.rules):
            now = bool(self.evaluate(rule.cond))
            rising = now and not self._latched[i]
            self._latched[i] = now
            if not rising:
                continue
            dev = self.rooms[rule.room][rule.device]
            new = self.evaluate(rule.expr)
            changed = dev.value != new
            dev.value = new
            fired.append({"rule": rule.text, "target": "%s.%s" % (rule.room, rule.device),
                          "value": format_value(dev.dtype, new), "changed": changed})
        return fired

    def snapshot(self):
        """Read-only view for the GUI's live status panel."""
        return {"rooms": {r: {n: {"kind": d.kind, "type": TYPE_NAMES[d.dtype],
                                  "value": format_value(d.dtype, d.value)}
                              for n, d in ds.items()}
                          for r, ds in self.rooms.items()},
                "rules": [r.text for r in self.rules]}

    def _save(self):
        self.db.save({
            "rooms": {r: {n: {"kind": d.kind, "dtype": d.dtype, "value": d.value}
                          for n, d in ds.items()}
                      for r, ds in self.rooms.items()},
            "rules": [r.to_state() for r in self.rules]})
