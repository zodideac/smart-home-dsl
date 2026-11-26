"""Imported by every test module so plain unittest/pytest work from anywhere."""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

COMPILED = os.path.join(ROOT, "parserAnalyzer", "CompiledFiles")
# True only when `python run.py gen` has been run AND the antlr4 runtime is installed.
ANTLR_READY = (os.path.exists(os.path.join(COMPILED, "DomusParser.py"))
               and importlib.util.find_spec("antlr4") is not None)
