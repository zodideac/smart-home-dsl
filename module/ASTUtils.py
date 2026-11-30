"""AST node classes for DOMUS.

Expressions : UnitLit, BoolLit, DeviceRef, BinExpr
Commands    : DeclareOp, MutateOp, RuleOp, QueryOp, ShowOp  (all subclass Op)

Nodes only hold data. All semantic work happens in module/utilFunction.py;
each Op just hands itself to the Environment from `action(env)`.

Internal units (design call): Temp is stored in Celsius, Time in seconds.
"""

ARITH_OPS = ("+", "-")
ORDER_OPS = (">", "<", ">=", "<=")
EQUALITY_OPS = ("==", "!=")

TYPE_NAMES = {"temp": "Temp", "time": "Time", "bool": "Bool"}


def fmt_num(x):
    """20.0 -> '20', 26.6667 -> '26.67' (display only)."""
    text = ("%.2f" % x).rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


# ----------------------------------------------------------------- expressions
class Expr:
    def to_dict(self):
        raise NotImplementedError


class UnitLit(Expr):
    """A number with a unit: C/F (Temp) or S/M (Time)."""

    DTYPES = {"C": "temp", "F": "temp", "S": "time", "M": "time"}

    def __init__(self, number, unit):
        unit = unit.upper()
        if unit not in self.DTYPES:
            raise ValueError("unknown unit %r" % unit)
        self.number = float(number)
        self.unit = unit

    @property
    def dtype(self):
        return self.DTYPES[self.unit]

    @property
    def normalized(self):
        """Value in the internal unit (Celsius or seconds)."""
        if self.unit == "F":
            return (self.number - 32) * 5 / 9
        if self.unit == "M":
            return self.number * 60
        return self.number

    def __str__(self):
        return fmt_num(self.number) + self.unit

    def to_dict(self):
        return {"node": "unit", "number": self.number, "unit": self.unit}


class BoolLit(Expr):
    def __init__(self, value):
        self.value = bool(value)

    def __str__(self):
        return "on" if self.value else "off"

    def to_dict(self):
        return {"node": "bool", "value": self.value}


class DeviceRef(Expr):
    def __init__(self, room, device):
        self.room = room
        self.device = device

    def __str__(self):
        return "%s %s" % (self.room, self.device)

    def to_dict(self):
        return {"node": "ref", "room": self.room, "device": self.device}


class BinExpr(Expr):
    def __init__(self, op, left, right):
        self.op = op
        self.left = left
        self.right = right

    @property
    def is_comparison(self):
        return self.op in ORDER_OPS or self.op in EQUALITY_OPS

    def __str__(self):
        return "%s %s %s" % (self.left, self.op, self.right)

    def to_dict(self):
        return {"node": "bin", "op": self.op,
                "left": self.left.to_dict(), "right": self.right.to_dict()}


def expr_from_dict(d):
    node = d["node"]
    if node == "unit":
        return UnitLit(d["number"], d["unit"])
    if node == "bool":
        return BoolLit(d["value"])
    if node == "ref":
        return DeviceRef(d["room"], d["device"])
    if node == "bin":
        return BinExpr(d["op"], expr_from_dict(d["left"]), expr_from_dict(d["right"]))
    raise ValueError("unknown expression node %r" % node)


# -------------------------------------------------------------------- commands
class Op:
    """Base command. `action(env)` runs it; `to_dict()` is the chat reply."""

    def __init__(self):
        self.result = None

    def action(self, env):
        self.result = self._run(env)

    def _run(self, env):
        raise NotImplementedError

    def to_dict(self):
        if self.result is None:
            raise RuntimeError("action() has not been called")
        out = {"ok": True, "op": type(self).__name__}
        out.update(self.result)
        return out


class DeclareOp(Op):
    def __init__(self, kind, names, room, expr):
        super().__init__()
        self.kind = kind          # 'sensor' | 'actuator'
        self.names = list(names)
        self.room = room
        self.expr = expr

    def _run(self, env):
        return env.declare(self)


class MutateOp(Op):
    def __init__(self, verb, room, device, expr):
        super().__init__()
        self.verb = verb          # 'set' | 'simulate'
        self.room = room
        self.device = device
        self.expr = expr

    def _run(self, env):
        return env.mutate(self)


class RuleOp(Op):
    """when <cond> then set <room> <device> to <expr>"""

    def __init__(self, cond, room, device, expr):
        super().__init__()
        self.cond = cond
        self.room = room
        self.device = device
        self.expr = expr

    @property
    def text(self):
        return "when %s then set %s %s to %s" % (
            self.cond, self.room, self.device, self.expr)

    def _run(self, env):
        return env.add_rule(self)

    def to_state(self):
        return {"cond": self.cond.to_dict(), "room": self.room,
                "device": self.device, "expr": self.expr.to_dict()}

    @classmethod
    def from_state(cls, d):
        return cls(expr_from_dict(d["cond"]), d["room"], d["device"],
                   expr_from_dict(d["expr"]))


class DeleteRuleOp(Op):
    """delete rule <n>  (n is 1-based, as listed by `show rules`)"""

    def __init__(self, index):
        super().__init__()
        self.index = index

    def _run(self, env):
        return env.delete_rule(self)


class QueryOp(Op):
    """device=None -> status of the whole room; otherwise one device value."""

    def __init__(self, room, device=None, unit=None):
        super().__init__()
        self.room = room
        self.device = device
        self.unit = unit          # 'celsius' | 'fahrenheit' | 'seconds' | 'minutes' | None

    def _run(self, env):
        return env.query(self)


class ShowOp(Op):
    def __init__(self, target):
        super().__init__()
        self.target = target      # 'devices' | 'rules' | 'symbol table'

    def _run(self, env):
        return env.show(self)
