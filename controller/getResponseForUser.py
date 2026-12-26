"""Stages 1-5 glue: chat text -> Normalizer -> Lexer -> Parser -> AST -> step(state, op).

`run_command(history, text)` is the pure facade: (next_history, reply), nothing saved.
`get_response_for_user(text, env)` runs it and saves through the Environment.
Both ALWAYS return a reply dict and never raise.

REPLY DICT (the contract for the UI / Task C)
---------------------------------------------
success:
    {"ok": True, "op": "MutateOp", "message": str, ...op-specific keys
        (declared / changed / value / triggered / rule / devices / rules / symbols),
     "debug": DEBUG}
failure:
    {"ok": False,
     "stage": "syntax" | "semantic" | "internal",   # where it stopped
     "error_type": "Syntax Error" | "Scope Error" | "Type Error" | "Mutability Error" | "Internal Error",
     "message": str,            # plain language, safe to show to a homeowner
     "suggestions": [str],      # runnable sentences -> clickable chips (may be empty)
     "detail": str,             # technical text (v1 UI prints it for syntax errors)
     "debug": DEBUG}

DEBUG (always has exactly these keys; unknown values are None) -> Inspector Mode
    raw_input         what the user typed, untouched
    canonical_dsl     the canonical sentence that was parsed (None if nothing parsed)
    normalized        True if the normalizer had to rewrite casual English
    pattern           normalizer pattern: add | mutate | rule | query | show (or None)
    ast_repr          readable dump of the Op tree (None if no AST was built)
    stage             executed | syntax | semantic | internal
    error_type        same label as the reply (None on success)
    error_source      "engine" (Stage 5 raised) | "normalizer" (caught before the engine) | "internal"
    technical_message the engine's / parser's original wording (None on success)
    parser_message    ANTLR's message for the as-typed text, when it failed to parse
    coaching          coaching kind (not_understood, typo_verb, unknown_room, mutability, type, ...)

Order of attempts (so verified v1 canonical syntax can never regress):
    1. parse the text exactly as typed (canonical DSL)
    2. only if that is a syntax error: normalize casual English, then parse again
"""
import difflib
import os
import re
import sys
from types import SimpleNamespace

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_COMPILED = os.path.join(ROOT, "parserAnalyzer", "CompiledFiles")
for _p in (ROOT, _COMPILED):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from controller.normalizer import (Coaching, Vocabulary, display_name,  # noqa: E402
                                   normalize)
from module.Database import Database  # noqa: E402
from module.utilFunction import DomusSyntaxError, Environment, Err, Ok, step  # noqa: E402

DEFAULT_DB_PATH = os.path.join(ROOT, "domus_state.json")
SCOPE_KINDS = {"unknown_room", "unknown_device", "ambiguous"}
DEBUG_KEYS = ("raw_input", "canonical_dsl", "normalized", "pattern", "ast_repr", "stage",
              "error_type", "error_source", "technical_message", "parser_message", "coaching")


# ------------------------------------------------------------- ANTLR (lazy import)
_antlr_cache = None


def _antlr():
    global _antlr_cache
    if _antlr_cache is None:
        try:
            from antlr4 import CommonTokenStream, InputStream
            from antlr4.error.ErrorListener import ErrorListener
            from DomusLexer import DomusLexer
            from DomusParser import DomusParser

            from module.ASTGeneration import ASTGeneration
        except ImportError as exc:
            raise RuntimeError("ANTLR files are missing: run `pip install -r requirements.txt` and "
                               "`python parserAnalyzer/run.py gen`. (%s)" % exc) from exc

        class ThrowingErrorListener(ErrorListener):
            def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
                raise DomusSyntaxError("line %d, column %d: %s" % (line, column + 1, msg))

        _antlr_cache = SimpleNamespace(
            CommonTokenStream=CommonTokenStream, InputStream=InputStream, Lexer=DomusLexer,
            Parser=DomusParser, Visitor=ASTGeneration, Listener=ThrowingErrorListener)
    return _antlr_cache


def parse(text):
    """Stages 2 + 3: tokens, then parse tree. Raises DomusSyntaxError."""
    a = _antlr()
    listener = a.Listener()
    lexer = a.Lexer(a.InputStream(text))
    lexer.removeErrorListeners()
    lexer.addErrorListener(listener)
    parser = a.Parser(a.CommonTokenStream(lexer))
    parser.removeErrorListeners()
    parser.addErrorListener(listener)
    return parser.program()


def build_ast(tree):
    """Stage 4: parse tree -> Op."""
    return tree.accept(_antlr().Visitor())


def describe_ast(node):
    """Readable dump of an AST for Inspector Mode (duck-typed: works for any Op/Expr)."""
    if node is None or isinstance(node, (str, int, float, bool)):
        return repr(node)
    if isinstance(node, (list, tuple)):
        return "[%s]" % ", ".join(describe_ast(x) for x in node)
    try:
        fields = vars(node).items()
    except TypeError:
        return repr(node)
    return "%s(%s)" % (type(node).__name__, ", ".join(
        "%s=%s" % (k, describe_ast(v)) for k, v in fields if k != "result" and not k.startswith("_")))


# --------------------------------------------------------------------- environment
def vocabulary_from_state(state):
    """Read-only name snapshot of a HomeState for the normalizer and the coach."""
    return Vocabulary.of({
        room: {name: (dev.kind, dev.dtype) for name, dev in devices.items()}
        for room, devices in state.rooms.items()})


def vocabulary_from_env(env):
    return vocabulary_from_state(env.state)


_default_env = None


def get_default_env():
    global _default_env
    if not isinstance(_default_env, Environment) or not hasattr(_default_env, "load_warnings"):
        _default_env = Environment(Database(DEFAULT_DB_PATH))
    return _default_env


def reset_default_env():
    """Forget every room, device and rule (also deletes the JSON file)."""
    global _default_env
    if os.path.exists(DEFAULT_DB_PATH):
        os.remove(DEFAULT_DB_PATH)
    _default_env = None
    return get_default_env()


# ------------------------------------------------------ friendly error coaching
# Engine errors -> plain language. Dispatch is by error CLASS NAME (ScopeError /
# MutabilityError / DomusTypeError), then by err.fields["reason"]. The message text
# is never parsed; it is only echoed by the fallbacks and survives in
# reply["debug"]["technical_message"].
_NOUN = {"Temp": "temperature", "Time": "time", "Bool": "on/off value"}
_VERB = {"+": "added together", "-": "subtracted"}          # everything else: compared


def _spaced(name):
    return name.replace("_", " ")


def _pretty(literal):
    """'5M' -> '5m' (time units are lower-case in the DSL)."""
    return re.sub(r"(?<=\d)([MS])\b", lambda m: m.group(1).lower(), literal)


def _both(room, device):
    return "%s %s" % (display_name(room), display_name(device))


def _sample(vocab, room, device):
    info = vocab.info(room, device)
    return "10m" if info and info.dtype == "time" else "30C"


def _outcome(op):
    return "I didn't save that rule" if type(op).__name__ == "RuleOp" else "nothing was changed"


def _scope(err, op, vocab):
    f = getattr(err, "fields", {})
    reason, room, device = f.get("reason"), f.get("room"), f.get("device")
    if reason == "unknown_room":
        if not vocab.rooms:
            return Coaching("scope", "Your house has no rooms yet. Start with: "
                                     "add sensor temp in kitchen at 20C",
                            ("add sensor temp in kitchen at 20C",))
        near = difflib.get_close_matches(room, vocab.rooms, n=1, cutoff=0.75)
        if near:
            return Coaching("scope", 'I don\'t see a room called "%s". Did you mean "%s"?' % (
                _spaced(room), _spaced(near[0])), ("check %s" % _spaced(near[0]),))
        return Coaching("scope", 'I couldn\'t find a room called "%s". Want to create it?' % _spaced(room),
                        ("add sensor temp in %s at 20C" % _spaced(room),))
    if reason == "unknown_device":
        near = difflib.get_close_matches(device, vocab.devices(room), n=1, cutoff=0.6)
        tail = (' Did you mean "%s"?' % _spaced(near[0]) if near else
                " It has: %s." % ", ".join(_spaced(d) for d in vocab.devices(room)))
        return Coaching("scope", 'I found %s, but nothing called "%s" in it.%s' % (
            display_name(room), _spaced(device), tail), ("check %s" % _spaced(room),))
    if reason == "duplicate":
        info = vocab.info(room, device)
        spaced = "%s %s" % (_spaced(room), _spaced(device))
        hint = ("make %s %s" % (spaced, _sample(vocab, room, device))
                if info and info.kind == "sensor" else "turn on %s" % spaced)
        return Coaching("scope", "%s already exists in %s." % (display_name(device), display_name(room)), (hint,))

    if reason == "label_collision":
        label = _both(f["existing_room"], f["existing_device"])
        return Coaching("scope", "That would also be read as %s. Please choose another name." % label)
    
    return Coaching("scope", "Sorry, that didn't work: %s" % err.message)



def _mutability(err, op, vocab):
    f = getattr(err, "fields", {})
    # The op attributes stand in for an error raised without fields.
    room = f.get("room") or getattr(op, "room", None)
    device = f.get("device") or getattr(op, "device", None)
    verb = f.get("verb") or ("rule" if type(op).__name__ == "RuleOp" else getattr(op, "verb", ""))
    reason = f.get("reason") or ("not_sensor" if verb == "simulate" else "read_only")
    if device is None:
        return Coaching("mutability", "Sorry, that didn't work: %s" % err.message)
    name, spaced = _both(room, device), "%s %s" % (_spaced(room), _spaced(device))
    if reason == "not_sensor":
        return Coaching("mutability", "%s is a device you control directly, so there's nothing to "
                                      "simulate. Try: turn on %s" % (name, spaced),
                        ("turn on %s" % spaced,))
    if verb == "rule":
        return Coaching("mutability", "Rules can only control devices like a fan or an alarm, "
                                      "and %s is a sensor." % name)
    hint = "make %s %s" % (spaced, _sample(vocab, room, device))
    return Coaching("mutability", "%s is a read-only sensor, so it can't be set directly. Use the "
                                  "Simulator slider, or try: %s" % (name, hint), (hint,))


def _type(err, op, vocab):
    f = getattr(err, "fields", {})
    reason = f.get("reason")
    if reason == "mismatch":
        noun = _NOUN[f["left_type"]]
        return Coaching("type", "%s (%s) and %s (%s) can't be %s, so %s." % (
            noun[0].upper() + noun[1:], _pretty(f["left"]), _NOUN[f["right_type"]],
            _pretty(f["right"]), _VERB.get(f["op"], "compared"), _outcome(op)))
    if reason == "bool_math":
        return Coaching("type", "On/off values can't be %s, so %s." % (
            _VERB.get(f["op"], "compared"), _outcome(op)))
    if reason == "wrong_value":
        room, device, held = f["room"], f["device"], f["expected"]
        name, value = _both(room, device), _pretty(str(getattr(op, "expr", "")))
        if held == "Bool":
            return Coaching("type", "%s is an on/off device, so it expects on or off, not %s." % (name, value))
        return Coaching("type", "%s expects a %s (like %s), not %s." % (
            name, _NOUN[held], _sample(vocab, room, device), value))
    if reason == "not_boolean":
        return Coaching("type", 'A rule needs a yes/no condition, like "kitchen temp > 80F", '
                                "not just a %s." % _NOUN.get(f["got"], f["got"].lower()))
    if reason == "unit":
        held = f["expected"]
        return Coaching("type", "%s holds %s %s, so it can't be shown in %s." % (
            _both(f["room"], f["device"]), "an" if held == "Bool" else "a", _NOUN[held], f["unit"]))
    return Coaching("type", "That doesn't add up: %s" % err.message)


def friendly_error(err, op, vocab):
    names = {cls.__name__ for cls in type(err).__mro__}
    if "RuleError" in names and err.fields.get("reason") == "automation_conflict":
        f = err.fields
        target = _both(f["room"], f["device"])
        message = (f"Cannot set {target} to {f['requested']}. "
                   f"Rule {f['index']} requires {f['required']} when {f['condition']}.")
        for room, device, value in f["readings"]:
            message += f" {_both(room, device)} is {value}."
        return Coaching("automation_conflict", message, ("show rules",))
    if "TemperatureRangeError" in names:
        return Coaching("temperature_range", err.message)
    if "ScopeError" in names:
        return _scope(err, op, vocab)
    if "MutabilityError" in names:
        return _mutability(err, op, vocab)
    if "DomusTypeError" in names:
        return _type(err, op, vocab)
    return Coaching("error", "Sorry, that didn't work: %s" % err.message)


# ------------------------------------------------------------------ reply builders
def new_debug(text):
    debug = dict.fromkeys(DEBUG_KEYS)
    debug.update(raw_input=text, normalized=False)
    return debug


def coaching_reply(coaching, debug, parser_detail=""):
    scope = coaching.kind in SCOPE_KINDS
    stage, label = ("semantic", "Scope Error") if scope else ("syntax", "Syntax Error")
    detail = ((coaching.technical or parser_detail) if scope else (parser_detail or coaching.technical))
    return {"ok": False, "stage": stage, "error_type": label,
            "message": coaching.message, "suggestions": list(coaching.suggestions),
            "detail": detail or coaching.kind,
            "debug": dict(debug, stage=stage, error_type=label, error_source="normalizer",
                          technical_message=coaching.technical or parser_detail or None,
                          coaching=coaching.kind)}


def internal_error_reply(err, debug):
    """A bug must never crash the chat window."""
    return {"ok": False, "stage": "internal", "error_type": "Internal Error",
            "message": "Something went wrong on my side.", "suggestions": [],
            "detail": repr(err),
            "debug": dict(debug, stage="internal", error_type="Internal Error",
                          error_source="internal", technical_message=repr(err))}


def semantic_error_reply(err, op, vocab, debug):
    coaching = friendly_error(err, op, vocab)
    return {"ok": False, "stage": "semantic", "error_type": err.label,
            "message": coaching.message, "suggestions": list(coaching.suggestions),
            "detail": err.message,
            "debug": dict(debug, stage="semantic", error_type=err.label, error_source="engine",
                          technical_message=err.message, coaching=coaching.kind)}


# ------------------------------------------------------------------------ pipeline
MAX_INPUT_LEN = 300
MAX_EXPR_NODES = 25


def _expr_nodes(expr):
    if expr is None:
        return 0
    return 1 + _expr_nodes(getattr(expr, "left", None)) + _expr_nodes(getattr(expr, "right", None))


def _within_limits(op, debug):
    """(op, debug), or (None, reply) if one of its expressions is too large."""
    if max(_expr_nodes(getattr(op, name, None)) for name in ("cond", "expr")) > MAX_EXPR_NODES:
        return None, coaching_reply(Coaching(
            "too_complex", "That calculation is too complicated. Please use a shorter one."), debug)
    return op, debug


def compile_command(text, vocab):
    """Everything before execution. Returns (op, debug) or (None, reply). Pure."""
    if len(text) > MAX_INPUT_LEN:        # checked before any parsing
        return None, coaching_reply(Coaching(
            "too_long", "That command is too long. Please keep it to %d characters." % MAX_INPUT_LEN),
            new_debug(text[:MAX_INPUT_LEN]))
    raw = text.strip().lower()           # input is case-insensitive: normalise once
    debug = new_debug(text)
    try:
        op = build_ast(parse(raw))
        debug.update(canonical_dsl=raw, ast_repr=describe_ast(op))
        return _within_limits(op, debug)
    except DomusSyntaxError as first:
        parser_detail = first.message
        debug["parser_message"] = parser_detail

    result = normalize(raw, vocab)
    if result.coaching is not None:
        return None, coaching_reply(result.coaching, debug, parser_detail)
    try:
        op = build_ast(parse(result.canonical))
    except DomusSyntaxError as second:     # normalizer bug: degrade to the friendly fallback
        debug.update(canonical_dsl=result.canonical, parser_message=second.message)
        fallback = normalize("", vocab).coaching
        return None, coaching_reply(fallback, debug, second.message)
    debug.update(canonical_dsl=result.canonical, normalized=True, pattern=result.pattern,
                 ast_repr=describe_ast(op))
    return _within_limits(op, debug)


def run_command(history, text):
    """Pure facade: (history, raw text) -> (next_history, reply). Saves nothing.
    Read-only and rejected commands return the same history object."""
    debug = new_debug(text)
    try:
        state = history.current
        vocab = vocabulary_from_state(state)
        op, debug = compile_command(text, vocab)
        if op is None:
            return history, debug            # a ready-made coaching reply
        match step(state, op):
            case Err(err):
                return history, semantic_error_reply(err, op, vocab, debug)
            case Ok((next_state, reply)):
                next_history = history if next_state is state else history.push(next_state)
                return next_history, dict({"ok": True, "op": type(op).__name__}, **reply,
                                          debug=dict(debug, stage="executed"))
    except Exception as err:
        return history, internal_error_reply(err, debug)


def get_response_for_user(text, env=None):
    """run_command on the Environment's history, then save the result."""
    env = env if env is not None else get_default_env()
    history, reply = run_command(env.history, text)
    if history is not env.history:
        try:
            env.commit(history)
        except Exception as err:             # e.g. the disk is full: nothing changed
            return internal_error_reply(err, reply["debug"])
    return reply
