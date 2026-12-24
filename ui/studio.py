"""Compatibility layer for the current mutable DOMUS controller."""
from copy import deepcopy
from threading import RLock
from functools import wraps
from dataclasses import dataclass, field

from controller.getResponseForUser import get_response_for_user
from module.ASTUtils import DeleteRuleOp
from module.Database import Database
from module.utilFunction import DomusError, Environment
from ui.language import canonical


# Streamlit shares the v1 environment across sessions in this process.
_lock = RLock()


def synchronized(method):
    @wraps(method)
    def call(*args, **kwargs):
        with _lock:
            return method(*args, **kwargs)
    return call


def detached(env):
    clone = deepcopy(env)
    clone.db = Database(None)
    return clone


def fields(env):
    return {f"{r}.{n}": (d.kind, d.dtype, d.value)
            for r, devices in env.rooms.items() for n, d in devices.items()} | {
        "rules": [r.to_state() for r in env.rules]}


def diff(before, after):
    return {k: {"before": before.get(k), "after": after.get(k)}
            for k in sorted(before.keys() | after.keys()) if before.get(k) != after.get(k)}


def inspect_command(command, env):
    from controller.getResponseForUser import build_ast, parse

    try:
        op = build_ast(parse(command))
    except DomusError as error:
        return {"syntax": str(error)}
    ast = {"node": type(op).__name__}
    for key, value in vars(op).items():
        if key != "result":
            ast[key] = value.to_dict() if hasattr(value, "to_dict") else value

    def bindings(node):
        if not isinstance(node, dict):
            return {}
        room = node.get("room")
        names = node.get("names") or [node.get("device")]
        result = {}
        for name in names:
            if room and name:
                device = env.rooms.get(room, {}).get(name)
                result[f"{room}.{name}"] = (f"{device.kind} / {device.dtype}"
                                            if device else "unresolved")
        for child in node.values():
            result.update(bindings(child))
        return result

    return {"ast": ast, "scope": bindings(ast)}


@dataclass
class Studio:
    env: Environment
    history: list = field(default_factory=list)
    log: list = field(default_factory=list)

    @synchronized
    def preview(self, command):
        trial = detached(self.env)
        reply = get_response_for_user(command, trial)
        return reply, trial.snapshot()

    def commit(self, candidate):
        # Persist first so an I/O failure leaves the current home untouched.
        candidate.db = self.env.db
        candidate._save()
        self.env.rooms = candidate.rooms
        self.env.rules = candidate.rules
        self.env._latched = candidate._latched

    @synchronized
    def run(self, raw):
        command = canonical(raw, self.env.rooms)
        trial = detached(self.env)
        reply = get_response_for_user(command, trial)
        return self._finish(raw, command, trial, reply)

    @synchronized
    def remove_rule(self, index, expected):
        # The new grammar omits deleteStmt. Use the existing engine operation
        # only for a confirmed UI action, never by interpreting chat input.
        if not 1 <= index <= len(self.env.rules) or self.env.rules[index - 1].text != expected:
            return {"ok": False, "stage": "semantic", "message": "Rules changed. Confirm removal again."}
        trial = detached(self.env)
        op = DeleteRuleOp(index)
        op.action(trial)
        reply = dict(op.to_dict(), debug={"action": "DeleteRuleOp", "index": index})
        title = f"Delete rule {index}"
        return self._finish(title, title, trial, reply)

    def _finish(self, raw, command, trial, reply):
        before = fields(self.env)
        changes = diff(before, fields(trial))
        if reply["ok"] and (changes or trial._latched != self.env._latched):
            if self.history and before != self.history[-1][1]:
                self.history.clear()
            old = detached(self.env)
            try:
                self.commit(trial)
            except OSError:
                reply = {"ok": False, "stage": "storage", "message": "Could not save the change. Check file permissions."}
            else:
                self.history.append((old, fields(self.env)))
                self.history = self.history[-30:]
        if reply.get("debug") is None:
            debug = inspect_command(command, self.env)
            debug["command"] = command
        else:
            debug = dict(reply["debug"])
            # Task B returns a printable AST, not structured name bindings.
            if "scope" not in debug and debug.get("ast_repr") and debug.get("canonical_dsl"):
                trace = inspect_command(debug["canonical_dsl"], self.env)
                debug["scope"] = trace.get("scope", {})
        debug.setdefault("changes", changes if reply["ok"] else {})
        self.log.append((raw, reply, debug))
        return reply

    @synchronized
    def undo(self):
        old, expected = self.history[-1]
        if fields(self.env) != expected:
            self.history.clear()
            return "The home changed in another session. Undo history cleared."
        self.commit(old)
        self.history.pop()
        self.log.append(("Undo", {"ok": True, "message": "Restored the previous home."},
                         {"changes": diff(expected, fields(old))}))
        return "Restored the previous home."

    @synchronized
    def reset(self):
        self.commit(Environment())
        self.log.clear()
        self.history.clear()
