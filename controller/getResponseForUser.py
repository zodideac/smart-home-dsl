"""Stages 1-3 glue: chat text -> Lexer -> Parser -> AST (Visitor) -> Op.action().

`get_response_for_user(text)` ALWAYS returns a dict and never raises:
    {"ok": True,  "op": "...", "message": "...", ...}              success
    {"ok": False, "stage": "syntax",   "error_type": ..., "message": FALLBACK, "detail": ...,
                 "explanation", "hint", "line", "column", "offending", "expected", "input"}
    {"ok": False, "stage": "semantic", "error_type": ..., "message": ...}
"""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_COMPILED = os.path.join(ROOT, "parserAnalyzer", "CompiledFiles")
for _p in (ROOT, _COMPILED):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from antlr4 import CommonTokenStream, InputStream, Token  # noqa: E402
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


# Friendly names for the token kinds that are not plain keywords.
TOKEN_WORDS = {"ID": "a name", "TEMP_LIT": "a temperature like 20C",
               "TIME_LIT": "a time like 10m", "INT": "a number",
               "<EOF>": "end of the sentence", "QUESTIONMARK": "'?'"}


def _token_word(recognizer, ttype):
    if ttype == Token.EOF:
        return TOKEN_WORDS["<EOF>"]
    literal = recognizer.literalNames[ttype] if ttype < len(recognizer.literalNames) else None
    if literal and literal != "<INVALID>":
        return literal
    name = recognizer.symbolicNames[ttype]
    return TOKEN_WORDS.get(name, name)


def _expected_words(recognizer):
    try:
        types = list(recognizer.getExpectedTokens())
    except Exception:       # lexer errors and odd recovery states have no expectation set
        return []
    words = []
    for t in types:
        w = _token_word(recognizer, t)
        if w not in words:
            words.append(w)
    return words


def _hint(text, column, offending, expected, recognizer):
    """Targeted advice for the mistakes people actually make. `column` is 0-based."""
    rest = text[column:]
    if offending and offending.isdigit():
        if re.match(r"\d+(\.\d+)?\s+[a-z]\b", rest):
            return "Write the unit right after the number, with no space (for example 20C or 10m)."
        if re.match(r"\d+(\.\d+)?[a-z]", rest):
            return "Temperatures use C or F and times use s or m (for example 20C, 80F, 30s, 10m)."
    if offending and expected == ["a name"] and recognizer is not None:
        literals = {l.strip("'") for l in recognizer.literalNames if l and l != "<INVALID>"}
        if offending in literals:
            return "'%s' is a reserved word and cannot be used as a room or device name." % offending
    return None


def _join(words):
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + " or " + words[-1]


class ThrowingErrorListener(ErrorListener):
    """Turns ANTLR's console errors into a DomusSyntaxError with structured detail."""

    def __init__(self, text=""):
        self.text = text

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        if offendingSymbol is not None and offendingSymbol.type == Token.EOF:
            offending = None
        elif offendingSymbol is not None:
            offending = offendingSymbol.text
        else:   # lexer error: no token, ANTLR only gives us the message
            m = re.search(r"at: '(.*)'", msg)
            offending = m.group(1) if m else None
        expected = _expected_words(recognizer) if offendingSymbol is not None else []
        if not self.text.strip():
            what = "nothing was typed"
        elif offending is None and offendingSymbol is not None:
            what = "the sentence ended too early"
        elif offending is None:
            what = "unexpected input"
        elif offendingSymbol is None:
            what = "unrecognised character '%s'" % offending
        else:
            what = "unexpected '%s'" % offending
        explanation = what if not self.text.strip() else "%s at column %d" % (what, column + 1)
        if expected:
            explanation += "; expected %s" % _join(expected)
        raise DomusSyntaxError(
            "line %d, column %d: %s" % (line, column + 1, msg),
            line=line, column=column + 1, offending=offending, expected=expected,
            hint=_hint(self.text, column, offending, expected, recognizer),
        ).with_explanation(explanation)


def parse(text):
    """Stage 2 + 3: tokens, then parse tree. Raises DomusSyntaxError."""
    listener = ThrowingErrorListener(text)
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
        normalized = text.strip().lower()
        op = build_ast(parse(normalized))
        op.action(env)
        return op.to_dict()
    except DomusSyntaxError as err:
        return {"ok": False, "stage": "syntax", "error_type": err.label,
                "message": FALLBACK, "detail": err.message,
                "explanation": err.explanation, "hint": err.hint,
                "line": err.line, "column": err.column,
                "offending": err.offending, "expected": err.expected,
                "input": normalized}
    except DomusError as err:
        return {"ok": False, "stage": "semantic", "error_type": err.label,
                "message": err.message}
    except Exception as err:  # a bug must never crash the chat window
        return {"ok": False, "stage": "internal", "error_type": "Internal Error",
                "message": "Something went wrong on my side.", "detail": repr(err)}
