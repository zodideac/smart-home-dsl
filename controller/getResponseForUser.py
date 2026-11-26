"""Stages 1-3 glue: chat text -> Lexer -> Parser -> AST (Visitor) -> Op.action().

`get_response_for_user(text)` ALWAYS returns a dict and never raises:
    {"ok": True,  "op": "...", "message": "...", ...}              success
    {"ok": False, "stage": "syntax",   "error_type": ..., "message": FALLBACK, "detail": ...}
    {"ok": False, "stage": "semantic", "error_type": ..., "message": ...}
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_COMPILED = os.path.join(ROOT, "parserAnalyzer", "CompiledFiles")
for _p in (ROOT, _COMPILED):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from antlr4 import CommonTokenStream, InputStream  # noqa: E402
from antlr4.error.ErrorListener import ErrorListener  # noqa: E402

from DomusLexer import DomusLexer  # noqa: E402  (generated)
from DomusParser import DomusParser  # noqa: E402  (generated)

from module.ASTGeneration import ASTGeneration  # noqa: E402
from module.Database import Database  # noqa: E402
from module.utilFunction import DomusError, DomusSyntaxError, Environment  # noqa: E402

DEFAULT_DB_PATH = os.path.join(ROOT, "domus_state.json")

FALLBACK = ("Sorry, I didn't understand that. Try something like: "
            "`define sensor temp in kitchen as 20C`, `set kitchen fan to on`, "
            "`what is status of kitchen?` or `show devices`.")


class ThrowingErrorListener(ErrorListener):
    """Turns ANTLR's console errors into a DomusSyntaxError."""

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        raise DomusSyntaxError("line %d, column %d: %s" % (line, column + 1, msg))


def parse(text):
    """Stage 2 + 3: tokens, then parse tree. Raises DomusSyntaxError."""
    listener = ThrowingErrorListener()
    lexer = DomusLexer(InputStream(text))
    lexer.removeErrorListeners()
    lexer.addErrorListener(listener)
    parser = DomusParser(CommonTokenStream(lexer))
    parser.removeErrorListeners()
    parser.addErrorListener(listener)
    return parser.program()


def build_ast(tree):
    """Stage 4: parse tree -> Op."""
    return tree.accept(ASTGeneration())


_default_env = None


def get_default_env():
    global _default_env
    if _default_env is None:
        _default_env = Environment(Database(DEFAULT_DB_PATH))
    return _default_env


def reset_default_env():
    """Forget every room, device and rule (also deletes the JSON file)."""
    global _default_env
    if os.path.exists(DEFAULT_DB_PATH):
        os.remove(DEFAULT_DB_PATH)
    _default_env = None
    return get_default_env()


def get_response_for_user(text, env=None):
    env = env if env is not None else get_default_env()
    try:
        # Input is case-insensitive: normalise once, before the lexer.
        op = build_ast(parse(text.strip().lower()))
        op.action(env)
        return op.to_dict()
    except DomusSyntaxError as err:
        return {"ok": False, "stage": "syntax", "error_type": err.label,
                "message": FALLBACK, "detail": err.message}
    except DomusError as err:
        return {"ok": False, "stage": "semantic", "error_type": err.label,
                "message": err.message}
    except Exception as err:  # a bug must never crash the chat window
        return {"ok": False, "stage": "internal", "error_type": "Internal Error",
                "message": "Something went wrong on my side.", "detail": repr(err)}
