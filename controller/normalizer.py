"""Stage 1 front door: casual English -> canonical DOMUS DSL (deterministic, pure).

    normalize(text, vocab) -> Normalized(canonical, pattern, coaching)

* No AI, no network: a fixed phrase table + the names that exist in the house.
* `Vocabulary` is a read-only snapshot of {room: {device: kind/dtype}}. The
  controller builds it from whatever state object the engine uses, so this file
  never imports the engine (Task A can refactor freely).
* On success `canonical` is a sentence that Domus.g4 accepts. On failure
  `coaching` explains what went wrong in plain words and offers runnable
  suggestions ("Did you mean ...?").

Names - Forms: multi-word names are matched against the vocabulary, then written
back out as QUOTED_ID ("living room"); reserved words become legal names by quoting.
"""
import difflib
import re
from dataclasses import dataclass, field
from typing import Mapping


# =============================================================== Names - Forms
# Name forms     : plain ID  [a-zA-Z_][a-zA-Z0-9_]*   or   QUOTED_ID  "living room"
# Case           : insensitive (everything is lower-cased)
# Canonical form : runs of spaces / underscores / hyphens collapse to one '_', so
#                  "Living Room" == living_room == living__room  (ONE internal key:
#                  the visitor, the normalizer and the state lookups all use it)
# Reserved words : verbs/connectors the grammar needs unambiguous. They can still be
#                  NAMES if quoted ("on").
# Contextual     : sensor, actuator, status, devices, rules, symbol, table and the
#                  unit words are keywords only where the grammar expects them, so
#                  they may be plain names (`kitchen status`).
RESERVED = frozenset({
    "define", "set", "simulate", "when", "then", "in", "as", "to",
    "what", "is", "of", "show", "on", "off", "true", "false",
})

_SEPARATORS = re.compile(r"[\s_\-]+")
_VALID = re.compile(r"^[a-z_][a-z0-9_]*$")


def canonical_name(raw):
    """'  Living Room ' / '"living room"' / living__room  ->  'living_room'."""
    text = raw.strip().strip('"').strip().lower()
    return _SEPARATORS.sub("_", text)


def is_valid_name(canonical):
    """Names must start with a letter/underscore: letters, digits, '_' only."""
    return bool(_VALID.match(canonical))


def to_dsl_name(canonical):
    """Canonical name -> how it is written in canonical DSL text."""
    if canonical[:1] != "_" and "_" in canonical[1:-1]:   # interior underscore = multi-word name
        return '"%s"' % canonical.replace("_", " ")
    if canonical in RESERVED:
        return '"%s"' % canonical
    return canonical


def display_name(canonical):
    """living_room -> 'Living Room' (for friendly replies)."""
    return " ".join(w.capitalize() for w in canonical.split("_") if w)


# ------------------------------------------------------------------ data types
@dataclass(frozen=True)
class DeviceInfo:
    kind: str                      # 'sensor' | 'actuator'
    dtype: str | None = None       # 'temp' | 'time' | 'bool' | None (unknown)


def _info(value):
    if isinstance(value, DeviceInfo):
        return value
    if isinstance(value, str):
        return DeviceInfo(value)
    return DeviceInfo(*value)


@dataclass(frozen=True)
class Vocabulary:
    """Canonical room names -> canonical device names -> DeviceInfo."""
    table: Mapping[str, Mapping[str, DeviceInfo]] = field(default_factory=dict)

    @classmethod
    def of(cls, spec):
        return cls({canonical_name(r): {canonical_name(d): _info(v) for d, v in devs.items()}
                    for r, devs in spec.items()})

    @property
    def rooms(self):
        return list(self.table)

    def has_room(self, room):
        return room in self.table

    def has(self, room, device):
        return device in self.table.get(room, {})

    def devices(self, room):
        return list(self.table.get(room, {}))

    def info(self, room, device):
        return self.table.get(room, {}).get(device)

    def rooms_with(self, device):
        return [r for r, devs in self.table.items() if device in devs]

    def all_devices(self):
        seen = {}
        for devs in self.table.values():
            for d in devs:
                seen.setdefault(d, None)
        return list(seen)


@dataclass(frozen=True)
class Coaching:
    kind: str            # not_understood | typo_verb | incomplete | bad_name | missing_unit |
                         # rule_action | unknown_room | unknown_device | ambiguous | empty_house
    message: str
    suggestions: tuple = ()
    technical: str = ""            # what the engine would have said (Inspector Mode)


@dataclass(frozen=True)
class Normalized:
    canonical: str | None
    pattern: str | None            # add | mutate | rule | query | show  (for Inspector Mode)
    coaching: Coaching | None


@dataclass(frozen=True)
class TargetError:
    kind: str
    message: str
    fixes: tuple = ()              # ((room, device), ...) corrected targets
    technical: str = ""


class _Stop(Exception):
    """Internal control flow: abandon normalization with a coaching reply."""

    def __init__(self, coaching):
        super().__init__(coaching.message)
        self.coaching = coaching


# ------------------------------------------------------------------- constants
ADD_VERBS = {"add", "create", "install", "register"}
TURN_VERBS = {"turn", "switch"}
MAKE_VERBS = {"make", "change", "update", "put", "adjust"}
RULE_VERBS = {"if", "whenever", "when"}
SHOW_VERBS = {"show", "list", "view", "display"}
QUERY_VERBS = {"check", "status", "how", "what", "what's", "whats", "tell", "get", "read"}
ALL_VERBS = sorted(ADD_VERBS | TURN_VERBS | MAKE_VERBS | RULE_VERBS | SHOW_VERBS
                   | QUERY_VERBS | {"set", "simulate"})
ACTION_VERBS = TURN_VERBS | MAKE_VERBS | {"set"}          # allowed after `then`

FILLERS = {"the", "a", "an", "my", "please"}
POLITE_PREFIXES = [("hey", "domus"), ("domus",), ("can", "you"), ("could", "you"),
                   ("would", "you"), ("please",)]
BOOLS = {"on", "off", "true", "false"}
OPS = {"+", "-", ">", "<", ">=", "<=", "==", "!="}
LITERAL = re.compile(r"^-?\d+(?:\.\d+)?[cfsm]$")
NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")

_TOKEN = re.compile(r'"[^"]*"|>=|<=|==|!=|[<>+,]|[^\s"<>+,=!]+')
_TEMP_UNIT = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:°|degrees?|deg\b)?\s*(celsius|fahrenheit|c|f)\b")
_MINUTES = re.compile(r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|m)\b")
_SECONDS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b")

_COMPARATOR_PHRASES = {
    ">=": ["is at least", "at least", "is greater than or equal to", "greater than or equal to"],
    "<=": ["is at most", "at most", "is less than or equal to", "less than or equal to"],
    "!=": ["is not equal to", "does not equal", "is not", "isn't", "isnt"],
    ">": ["is greater than", "greater than", "is more than", "more than", "is above", "above",
          "is over", "over", "is higher than", "higher than", "is hotter than", "hotter than",
          "exceeds"],
    "<": ["is less than", "less than", "is below", "below", "is under", "under",
          "is lower than", "lower than", "is colder than", "colder than"],
    "==": ["is equal to", "equal to", "equals", "is"],
}
COMPARATORS = sorted(((tuple(p.split()), sym) for sym, ps in _COMPARATOR_PHRASES.items()
                      for p in ps), key=lambda item: -len(item[0]))

QUERY_LEADS = sorted([
    ("how", "hot", "is"), ("how", "cold", "is"), ("how", "warm", "is"), ("how", "long", "is"),
    ("how", "much", "is"), ("how", "is"), ("what", "is", "the", "status", "of"),
    ("what", "is", "status", "of"), ("what", "is"), ("what's",), ("whats",),
    ("tell", "me", "about"), ("tell", "me", "status", "of"), ("check", "status", "of"),
    ("what's", "status", "of"), ("whats", "status", "of"), ("show", "me", "status", "of"),
    ("show", "status", "of"), ("view", "status", "of"), ("display", "status", "of"),
    ("check", "on"), ("check",),
    ("status", "of"), ("status",),
    ("show", "me"), ("show",), ("view",), ("display",), ("list",), ("get",), ("read",),
], key=lambda t: -len(t))

UNIT_WORDS = {"celsius": "celsius", "c": "celsius", "fahrenheit": "fahrenheit", "f": "fahrenheit",
              "seconds": "seconds", "sec": "seconds", "secs": "seconds", "s": "seconds",
              "minutes": "minutes", "min": "minutes", "mins": "minutes", "m": "minutes"}

SHOW_TARGETS = {
    "devices": "devices", "all devices": "devices", "device list": "devices",
    "rules": "rules", "all rules": "rules", "automations": "rules", "automation": "rules",
    "house": "symbol table", "home": "symbol table", "overview": "symbol table",
    "house overview": "symbol table", "symbol table": "symbol table",
    "symbols": "symbol table",
}


# --------------------------------------------------------------------- helpers
def _spaced(canonical):
    return canonical.replace("_", " ")


def _canon(words):
    return canonical_name(" ".join(w.strip('"') for w in words))


def _example_value(vocab, room, device):
    info = vocab.info(room, device)
    return "10m" if info and info.dtype == "time" else "30C"


def examples(vocab):
    """Three runnable example sentences built from the real house."""
    if not vocab.rooms:
        return ("add sensor temp in kitchen at 20C", "add fan in kitchen", "show house")
    first_room = _spaced(vocab.rooms[0])
    actuator = next(((r, d) for r, devs in vocab.table.items()
                     for d, i in devs.items() if i.kind == "actuator"), None)
    temp = next(((r, d) for r, devs in vocab.table.items()
                 for d, i in devs.items() if i.kind == "sensor" and i.dtype == "temp"), None)
    out = []
    if actuator:
        out.append("turn on %s %s" % (_spaced(actuator[0]), _spaced(actuator[1])))
    else:
        out.append("add fan in %s" % first_room)
    out.append("check %s" % first_room)
    if actuator and temp:
        out.append("if %s %s > 80F turn on %s %s" % (
            _spaced(temp[0]), _spaced(temp[1]), _spaced(actuator[0]), _spaced(actuator[1])))
    return tuple(out)


def _replace_phrases(tokens, table):
    out, i = [], 0
    while i < len(tokens):
        for phrase, replacement in table:
            if tuple(tokens[i:i + len(phrase)]) == phrase:
                out.append(replacement)
                i += len(phrase)
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def _value_like(tok):
    return tok in OPS or tok in BOOLS or tok in ("to", "as") or bool(LITERAL.match(tok)) \
        or bool(NUMBER.match(tok))


# ----------------------------------------------------------------- name lookup
def resolve_target(words, vocab, exact_only=False):
    """words -> ((room, device), None) or (None, TargetError).

    Tries every room/device split ("living room fan" -> living_room + fan), then a
    room-less device name when it is unique, then fuzzy matches for coaching.
    """
    n = len(words)
    if n == 0:
        return None, TargetError("incomplete", "Which device do you mean?", technical="No device was given.")
    splits = [(_canon(words[:k]), _canon(words[k:])) for k in range(1, n)]
    exact = [(r, d) for r, d in splits if vocab.has(r, d)]
    if exact:
        return exact[-1], None
    if exact_only:
        return None, None
    if not vocab.rooms:
        return None, TargetError(
            "empty_house", "Your house has no rooms yet. Start by adding one, for example: "
                           "add sensor temp in kitchen at 20C", technical="No rooms are declared.")
    device = _canon(words)
    holders = vocab.rooms_with(device)
    if len(holders) == 1:
        return (holders[0], device), None
    if len(holders) > 1:
        return None, TargetError(
            "ambiguous", '"%s" exists in more than one room (%s). Which one do you mean?' % (
                _spaced(device), ", ".join(_spaced(r) for r in holders)),
            tuple((r, device) for r in holders),
            "Device '%s' is declared in several rooms: %s." % (device, ", ".join(holders)))

    known = [(r, d) for r, d in splits if vocab.has_room(r)]
    if known:
        room, dev = known[-1]
        close = difflib.get_close_matches(dev, vocab.devices(room), n=1, cutoff=0.6)
        if close:
            return None, TargetError(
                "unknown_device", 'I found %s, but nothing called "%s" in it. Did you mean "%s"?' % (
                    _spaced(room), _spaced(dev), _spaced(close[0])), ((room, close[0]),),
                "Device '%s' is not declared in room '%s'." % (dev, room))
        return None, TargetError(
            "unknown_device", 'I found %s, but nothing called "%s" in it. It has: %s.' % (
                _spaced(room), _spaced(dev), ", ".join(_spaced(d) for d in vocab.devices(room))),
            technical="Device '%s' is not declared in room '%s'." % (dev, room))

    fixes, shown = [], None
    for room, dev in splits:
        near = difflib.get_close_matches(room, vocab.rooms, n=1, cutoff=0.75)
        if not near:
            continue
        if vocab.has(near[0], dev):
            fixes.append((near[0], dev))
        else:
            dm = difflib.get_close_matches(dev, vocab.devices(near[0]), n=1, cutoff=0.6)
            if dm:
                fixes.append((near[0], dm[0]))
        if fixes and shown is None:
            shown = (room, near[0])
    if fixes and shown is not None:
        return None, TargetError(
            "unknown_room", 'I don\'t see a room called "%s". Did you mean "%s"?' % (
                _spaced(shown[0]), _spaced(shown[1])), tuple(fixes),
            "Room '%s' is not declared." % shown[0])

    near_dev = difflib.get_close_matches(device, vocab.all_devices(), n=1, cutoff=0.75)
    if near_dev:
        rooms = vocab.rooms_with(near_dev[0])
        return None, TargetError(
            "unknown_device", 'I don\'t see a device called "%s". Did you mean "%s"?' % (
                _spaced(device), _spaced(near_dev[0])), tuple((r, near_dev[0]) for r in rooms),
            "Device '%s' is not declared in any room." % device)
    return None, TargetError(
        "unknown_room", 'I couldn\'t find "%s" among your rooms (%s).' % (
            _spaced(device), ", ".join(_spaced(r) for r in vocab.rooms)),
        technical="'%s' is not a declared room or device." % device)


class _Ctx:
    """The token list being normalized + the vocabulary; all indices are absolute."""

    def __init__(self, full, vocab):
        self.full = full
        self.vocab = vocab

    def coaching(self, err, lo, hi):
        if err.kind == "empty_house":
            return Coaching(err.kind, err.message, examples(self.vocab), err.technical)
        suggestions = tuple(
            " ".join(self.full[:lo] + [_spaced(r), _spaced(d)] + self.full[hi:])
            for r, d in err.fixes)
        return Coaching(err.kind, err.message, suggestions, err.technical)

    def resolve(self, lo, hi):
        target, err = resolve_target(self.full[lo:hi], self.vocab)
        if err is not None:
            raise _Stop(self.coaching(err, lo, hi))
        assert target is not None
        return target

    def prefix_target(self, lo, hi):
        """Shortest prefix of full[lo:hi] naming a real device -> ((room, device), end)."""
        for exact_only in (True, False):
            for k in range(lo + 1, hi + 1):
                target, _ = resolve_target(self.full[lo:k], self.vocab, exact_only)
                if target:
                    return target, k
        end = next((k for k in range(lo, hi) if _value_like(self.full[k])), hi)
        if end == lo:
            raise _Stop(Coaching("incomplete", "Which device do you mean?", examples(self.vocab)[:1]))
        self.resolve(lo, end)          # raises with the right coaching
        raise _Stop(Coaching("not_understood", "I couldn't tell which device you mean."))

    def expr(self, lo, hi, value=False):
        """Tokens -> canonical expression text (refs resolved, names quoted)."""
        out, i = [], lo
        while i < hi:
            tok = self.full[i]
            if tok in OPS or tok in BOOLS or LITERAL.match(tok):
                out.append(tok)
                i += 1
            elif NUMBER.match(tok):
                raise _Stop(Coaching(
                    "missing_unit", '"%s" needs a unit: for example %sC or %sF for temperature, '
                                    '%sm or %ss for time.' % (tok, tok, tok, tok, tok)))
            elif tok == ",":
                i += 1
            else:
                j = i
                while j < hi and self.full[j] != "," and not (
                        self.full[j] in OPS or self.full[j] in BOOLS
                        or LITERAL.match(self.full[j]) or NUMBER.match(self.full[j])):
                    j += 1
                is_value = (value and i == lo and hi == lo + 1) or (i > lo and self.full[i - 1] in OPS)
                err = resolve_target(self.full[i:j], self.vocab)[1] if is_value and j == i + 1 else None
                if err and err.kind == "unknown_room" and not err.fixes:
                    raise _Stop(Coaching("bad_value", '"%s" isn\'t a value I understand. Use a number '
                                         'with a unit (like 25C or 10m), or on / off.' % tok))
                room, dev = self.resolve(i, j)
                out.append("%s %s" % (to_dsl_name(room), to_dsl_name(dev)))
                i = j
        return " ".join(out)


# -------------------------------------------------------------------- handlers
def _add(ctx):
    t, n, vocab = ctx.full, len(ctx.full), ctx.vocab
    i, qualifier = 1, "actuator"
    if i < n and t[i] in ("sensor", "actuator"):
        qualifier, i = t[i], i + 1
    elif i < n and t[i] == "device":
        i += 1
    marker = next((k for k in range(i, n) if t[k] in ("in", "inside", "into", "to")), None)
    sample_room = _spaced(vocab.rooms[0]) if vocab.rooms else "kitchen"
    if marker is None or marker + 1 >= n:
        what = " ".join(t[i:marker if marker else n]) or "fan"
        raise _Stop(Coaching("incomplete", "Which room should it go in? For example: "
                             "add %s in %s" % (what, sample_room),
                             ("add %s in %s" % (what, sample_room),)))
    value_at = next((k for k in range(marker + 1, n)
                     if t[k] in ("at", "as", "with") or LITERAL.match(t[k]) or t[k] in BOOLS), None)
    room_hi = value_at if value_at is not None else n
    v_lo = None if value_at is None else (value_at + 1 if t[value_at] in ("at", "as", "with") else value_at)

    names, group = [], []
    for tok in t[i:marker] + [","]:
        if tok in (",", "and"):
            if group:
                names.append(_canon(group))
            group = []
        else:
            group.append(tok)
    if not names:
        raise _Stop(Coaching("incomplete", "What should I call it? For example: "
                             "add sensor temp in %s at 20C" % sample_room))
    room = _canon(t[marker + 1:room_hi])
    for name in names + [room]:
        if not is_valid_name(name):
            raise _Stop(Coaching("bad_name", 'Names need to start with a letter and use only letters, '
                                             'numbers, spaces or underscores: "%s"' % _spaced(name)))
    if v_lo is not None and v_lo < n:
        value = ctx.expr(v_lo, n)
    elif qualifier == "actuator":
        value = "off"
    else:
        s = "add sensor %s in %s at 20C" % (_spaced(names[0]), _spaced(room))
        raise _Stop(Coaching("incomplete", "What should %s start at? Sensors need a first reading, "
                             "like 20C (temperature) or 10m (time)." % _spaced(names[0]), (s,)))
    return "define %s %s in %s as %s" % (
        qualifier, ", ".join(to_dsl_name(x) for x in names), to_dsl_name(room), value)


def _mutation(ctx, verb, lo, force_set):
    """Parse the words after a mutate verb -> (verb_out, room, device, value)."""
    t, n = ctx.full, len(ctx.full)
    if verb in TURN_VERBS:
        rest = t[lo:]
        if rest and rest[0] in ("on", "off"):
            value, t_lo, t_hi = rest[0], lo + 1, n
        elif len(rest) > 1 and rest[-1] in ("on", "off"):
            value, t_lo, t_hi = rest[-1], lo, n - 1
        else:
            raise _Stop(Coaching("incomplete", "Turn it on or off? For example: turn on kitchen fan"))
        room, dev = ctx.resolve(t_lo, t_hi)
        return "set", room, dev, value
    marker = next((k for k in range(lo, n) if t[k] in ("to", "as")), None)
    if marker is not None and marker > lo:
        room, dev = ctx.resolve(lo, marker)
        v_lo = marker + 1
    else:
        (room, dev), v_lo = ctx.prefix_target(lo, n)
    value = ctx.expr(v_lo, n, value=True) if v_lo < n else ""
    if not value:
        info = ctx.vocab.info(room, dev)
        spaced = "%s %s" % (_spaced(room), _spaced(dev))
        hint = ("turn on %s" % spaced if info and info.kind == "actuator"
                else "make %s %s" % (spaced, _example_value(ctx.vocab, room, dev)))
        raise _Stop(Coaching("incomplete", "What value should %s get? For example: %s" % (spaced, hint), (hint,)))
    kind = ctx.vocab.info(room, dev).kind
    if force_set or verb == "set":
        out = "set"
    elif verb == "simulate":
        out = "simulate"
    else:
        out = "simulate" if kind == "sensor" else "set"
    return out, room, dev, value


def _mutate(ctx):
    verb = ctx.full[0]
    out, room, dev, value = _mutation(ctx, verb, 1, force_set=False)
    return "%s %s %s %s %s" % (out, to_dsl_name(room), to_dsl_name(dev),
                               "as" if out == "simulate" else "to", value)


def _split_action(ctx):
    """Index of the first action verb that belongs to the ACTION, for a rule written without `then`.

    A device may be named like an action verb ("kitchen switch"). A verb word is part of the
    CONDITION, and is skipped, when it is followed by a comparison operator (`switch == on`),
    when it completes a declared room/device pair (`kitchen switch`), or when it directly follows
    an operator and names a device that exists in exactly one room (`fan == switch`, room-less).
    The first verb that is none of these is the real action, so "... turn on living room switch"
    still splits at `turn`.
    """
    t, n = ctx.full, len(ctx.full)
    for k in range(2, n):
        if t[k] not in ACTION_VERBS:
            continue
        if k + 1 < n and t[k + 1] in OPS:
            continue
        if any(resolve_target(t[s:k + 1], ctx.vocab, exact_only=True)[0] for s in range(1, k)):
            continue
        if t[k - 1] in OPS and len(ctx.vocab.rooms_with(t[k])) == 1:
            continue
        return k
    return None


def _rule(ctx):
    t, n = ctx.full, len(ctx.full)
    then = next((k for k in range(1, n) if t[k] == "then"), None)
    if then is not None:
        c_hi, a_lo = then, then + 1
    else:
        action = _split_action(ctx)
        if action is None:
            raise _Stop(Coaching("incomplete", "What should happen then? For example: "
                                 "if kitchen temp > 80F turn on kitchen fan"))
        c_hi, a_lo = action, action
    while c_hi > 1 and t[c_hi - 1] == ",":
        c_hi -= 1
    if c_hi <= 1 or a_lo >= n:
        raise _Stop(Coaching("incomplete", "A rule needs a condition and an action. For example: "
                             "if kitchen temp > 80F turn on kitchen fan"))
    verb = t[a_lo]
    if verb not in ACTION_VERBS:
        raise _Stop(Coaching("rule_action", "A rule can turn a device on/off or set it, for example "
                             '"turn on kitchen fan". It can\'t do "%s".' % verb))
    cond = ctx.expr(1, c_hi)
    _, room, dev, value = _mutation(ctx, verb, a_lo + 1, force_set=True)
    return "when %s then set %s %s to %s" % (cond, to_dsl_name(room), to_dsl_name(dev), value)


def _query(ctx):
    t, n, vocab = ctx.full, len(ctx.full), ctx.vocab
    lo = next((len(lead) for lead in QUERY_LEADS if tuple(t[:len(lead)]) == lead), 1)
    hi, unit = n, None
    if hi - lo >= 3 and t[hi - 2] in ("in", "as") and t[hi - 1] in UNIT_WORDS:
        unit, hi = UNIT_WORDS[t[hi - 1]], hi - 2
    if hi <= lo:
        raise _Stop(Coaching("incomplete", "Check what? For example: check %s" % (
            _spaced(vocab.rooms[0]) if vocab.rooms else "kitchen")))
    whole = _canon(t[lo:hi])
    if vocab.has_room(whole):
        return "what is status of %s" % to_dsl_name(whole)
    target, err = resolve_target(t[lo:hi], vocab)
    if err is not None:
        if hi - lo == 1 and err.kind in ("unknown_room", "unknown_device"):
            near = difflib.get_close_matches(whole, vocab.rooms, n=1, cutoff=0.75)
            if near:
                raise _Stop(Coaching(
                    "unknown_room", 'I don\'t see a room called "%s". Did you mean "%s"?' % (
                        _spaced(whole), _spaced(near[0])),
                    (" ".join(t[:lo] + [_spaced(near[0])] + t[hi:]),),
                    "Room '%s' is not declared." % whole))
        raise _Stop(ctx.coaching(err, lo, hi))
    assert target is not None
    room, dev = target
    text = "what is %s %s" % (to_dsl_name(room), to_dsl_name(dev))
    return text + (" in %s" % unit if unit else "")


def _show(ctx):
    rest = ctx.full[1:]
    if rest[:1] == ["me"]:
        rest = rest[1:]
    key = " ".join(rest)
    if key in SHOW_TARGETS:
        return "show %s" % SHOW_TARGETS[key], "show"
    return _query(ctx), "query"


def _not_understood(vocab):
    return Coaching("not_understood", "Sorry, I didn't understand that. Here are a few things you can say:",
                    examples(vocab))


def _dispatch(ctx):
    t, vocab = ctx.full, ctx.vocab
    if not t:
        raise _Stop(_not_understood(vocab))
    verb = t[0]
    if verb in ADD_VERBS:
        return _add(ctx), "add"
    if verb in TURN_VERBS or verb in MAKE_VERBS or verb in ("set", "simulate"):
        return _mutate(ctx), "mutate"
    if verb in RULE_VERBS:
        ctx.full = _replace_phrases(t, COMPARATORS)
        return _rule(ctx), "rule"
    if verb in SHOW_VERBS:
        return _show(ctx)
    if verb in QUERY_VERBS:
        return _query(ctx), "query"
    close = difflib.get_close_matches(verb, ALL_VERBS, n=1, cutoff=0.7)
    if close:
        corrected = [close[0]] + t[1:]
        try:
            _dispatch(_Ctx(list(corrected), vocab))
        except _Stop:
            pass
        else:
            sentence = " ".join(corrected)
            raise _Stop(Coaching("typo_verb", 'I don\'t know the word "%s". Did you mean "%s"?' % (
                verb, close[0]), (sentence,)))
    raise _Stop(_not_understood(vocab))


# ------------------------------------------------------------------ public API
def _preprocess(text):
    s = text.strip().lower().replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"[\s?.!]+$", "", s)
    s = _TEMP_UNIT.sub(lambda m: m.group(1) + m.group(2)[0], s)
    s = _MINUTES.sub(lambda m: m.group(1) + "m", s)
    return _SECONDS.sub(lambda m: m.group(1) + "s", s)


def _tokenize(s):
    tokens = _TOKEN.findall(s)
    tokens = ["+" if tok == "plus" else "-" if tok == "minus" else tok for tok in tokens]
    changed = True
    while changed:
        changed = False
        for prefix in POLITE_PREFIXES:
            if tuple(tokens[:len(prefix)]) == prefix:
                tokens, changed = tokens[len(prefix):], True
    return [tok for tok in tokens if tok.startswith('"') or tok not in FILLERS]


def normalize(text, vocab):
    """Casual or canonical text -> Normalized(canonical | None, pattern, coaching)."""
    ctx = _Ctx(_tokenize(_preprocess(text)), vocab)
    try:
        canonical, pattern = _dispatch(ctx)
    except _Stop as stop:
        return Normalized(None, None, stop.coaching)
    return Normalized(canonical, pattern, None)
