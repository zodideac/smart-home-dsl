"""Usage:
    python parserAnalyzer/run.py gen    # generate DomusLexer/Parser/Visitor into CompiledFiles/
    python parserAnalyzer/run.py test   # run every test under parserAnalyzer/tests
"""

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = os.path.join(HERE, "antlr4-4.9.2-complete.jar")
OUT = os.path.join(HERE, "CompiledFiles")


def gen():
    os.makedirs(OUT, exist_ok=True)
    args = ["-Dlanguage=Python3", "-visitor", "-no-listener", "-o", OUT, "Domus.g4"]
    if os.path.exists(JAR):
        cmd = ["java", "-jar", JAR] + args
    elif shutil.which("antlr4"):
        cmd = ["antlr4"] + args
    else:
        print("ANTLR not found: put antlr4-4.9.2-complete.jar next to run.py "
              "or install the `antlr4` CLI (pip install antlr4-tools).")
        return 1
    code = subprocess.call(cmd, cwd=HERE)
    print("Generated into", OUT if code == 0 else "(failed)")
    return code


def test():
    return subprocess.call(
        [sys.executable, "-m", "unittest", "discover", "-s", os.path.join(HERE, "tests"),
         "-p", "test_*.py", "-v"], cwd=HERE)


if __name__ == "__main__":
    commands = {"gen": gen, "test": test}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        print(__doc__)
        sys.exit(2)
    sys.exit(commands[sys.argv[1]]())
