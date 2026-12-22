"""AST node classes for DOMUS.

Expressions : UnitLit, BoolLit, DeviceRef, BinExpr
Commands    : DeclareOp, MutateOp, RuleOp, DeleteRuleOp, QueryOp, ShowOp  (all subclass Op)

Every node is a frozen dataclass: built once by the visitor, never changed.
Two nodes with the same fields are equal (value equality).
All semantic work happens in module/utilFunction.py.

Internal units: Temp is stored in Celsius, Time in seconds.
"""
from dataclasses import dataclass

ARITH_OPS = ("+", "-")
ORDER_OPS = (">", "<", ">=", "<=")
EQUALITY_OPS = ("==", "!=")

TYPE_NAMES = {"temp": "Temp", "time": "Time", "bool": "Bool"}


def fmt_num(x):
    """20.0 -> '20', 26.6667 -> '26.67' (display only)."""
    text = ("%.2f" % x).rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


# ------------------------------------------------------------------------ units
UNIT_DTYPES = {"C": "temp", "F": "temp", "S": "time", "M": "time"}
BASE_UNITS = {"temp": "C", "time": "S"}            # internal units

_TO_BASE = {"C": lambda x: x, "F": lambda x: (x - 32) * 5 / 9,
            "S": lambda x: x, "M": lambda x: x * 60}
_FROM_BASE = {"C": lambda x: x, "F": lambda x: x * 9 / 5 + 32,
              "S": lambda x: x, "M": lambda x: x / 60}


def convert_unit(from_u):
    """Curried: convert_unit("F")("C")(212) == 100.0.
    Each call fixes one argument, so convert_unit("F")("C") is a reusable converter."""
    def to(to_u):
        if UNIT_DTYPES[from_u] != UNIT_DTYPES[to_u]:
            raise ValueError("cannot convert %s to %s" % (from_u, to_u))
        return lambda value: _FROM_BASE[to_u](_TO_BASE[from_u](value))
    return to


# ----------------------------------------------------------------- expressions
class Expr:
    def to_dict(self):
        raise NotImplementedError


@dataclass(frozen=True)
class UnitLit(Expr):
    """A number with a unit: C/F (Temp) or S/M (Time)."""
    number: float
    unit: str

    def __post_init__(self):
        unit = self.unit.upper()
        if unit not in UNIT_DTYPES:
            raise ValueError("unknown unit %r" % self.unit)
        # Frozen: the only way to clean up fields is during construction.
        object.__setattr__(self, "unit", unit)
        object.__setattr__(self, "number", float(self.number))

    @property
    def dtype(self):
        return UNIT_DTYPES[self.unit]

    @property
    def normalized(self):
        """Value in the internal unit (Celsius or seconds)."""
        return convert_unit(self.unit)(BASE_UNITS[self.dtype])(self.number)

    def __str__(self):
        return fmt_num(self.number) + self.unit

    def to_dict(self):
        return {"node": "unit", "number": self.number, "unit": self.unit}


@dataclass(frozen=True)
class BoolLit(Expr):
    value: bool

    def __post_init__(self):
        object.__setattr__(self, "value", bool(self.value))

    def __str__(self):
        return "on" if self.value else "off"

    def to_dict(self):
        return {"node": "bool", "value": self.value}


@dataclass(frozen=True)
class DeviceRef(Expr):
    room: str
    device: str

    def __str__(self):
        return "%s %s" % (self.room, self.device)

    def to_dict(self):
        return {"node": "ref", "room": self.room, "device": self.device}


@dataclass(frozen=True)
class BinExpr(Expr):
    op: str
    left: Expr
    right: Expr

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
    """Base command. `action(env)` runs it and returns the chat reply."""

    def action(self, env):
        reply = dict({"ok": True, "op": type(self).__name__}, **self._run(env))
        # Bridge for v1 callers that do `op.action(env)` then `op.to_dict()`.
        # The reply is not a field: it is not part of the tree and not compared.
        object.__setattr__(self, "result", reply)
        return reply

    def _run(self, env):
        raise NotImplementedError

    def to_dict(self):
        if "result" not in vars(self):
            raise RuntimeError("action() has not been called")
        return self.result


@dataclass(frozen=True)
class DeclareOp(Op):
    kind: str                 # 'sensor' | 'actuator'
    names: tuple
    room: str
    expr: Expr

    def __post_init__(self):
        object.__setattr__(self, "names", tuple(self.names))   # visitor passes a list

    def _run(self, env):
        return env.declare(self)


@dataclass(frozen=True)
class MutateOp(Op):
    verb: str                 # 'set' | 'simulate'
    room: str
    device: str
    expr: Expr

    def _run(self, env):
        return env.mutate(self)


@dataclass(frozen=True)
class RuleOp(Op):
    """when <cond> then set <room> <device> to <expr>"""
    cond: Expr
    room: str
    device: str
    expr: Expr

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


@dataclass(frozen=True)
class DeleteRuleOp(Op):
    """delete rule <n>  (n is 1-based, as listed by `show rules`)"""
    index: int

    def _run(self, env):
        return env.delete_rule(self)


@dataclass(frozen=True)
class QueryOp(Op):
    """device=None -> status of the whole room; otherwise one device value."""
    room: str
    device: str | None = None
    unit: str | None = None   # 'celsius' | 'fahrenheit' | 'seconds' | 'minutes' | None

    def _run(self, env):
        return env.query(self)


@dataclass(frozen=True)
class ShowOp(Op):
    target: str               # 'devices' | 'rules' | 'symbol table'

    def _run(self, env):
        return env.show(self)
