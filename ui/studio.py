"""Session layer between the Streamlit pages and the functional core.

The core computes every change as a new, immutable HomeState (run_command / step);
this class decides whether to save it and keeps this session's undo points.
"""
import time
from collections import deque
from threading import RLock
from functools import wraps
from dataclasses import dataclass, field

from controller.getResponseForUser import MAX_INPUT_LEN, run_command
from module.ASTUtils import DeleteRuleOp, RemoveOp
from module.utilFunction import (DomusError, Environment, Err, HomeState, Ok, extract_refs,
                                 snapshot, step)
from ui.language import canonical, display_name, friendly


# Guards an Environment that several sessions may share (DOMUS_PERSIST=1).
_lock = RLock()


def synchronized(method):
    @wraps(method)
    def call(*args, **kwargs):
        with _lock:
            return method(*args, **kwargs)
    return call


RATE_LIMIT_COUNT = 25
RATE_LIMIT_WINDOW = 10.0      # seconds
MAX_ROOMS = 15
MAX_DEVICES_PER_ROOM = 20
MAX_RULES = 30
MAX_LOG = 100                 # trace and chat entries kept per session


def over_quota(before, after):
    """A message if the change grows the home past a limit, else None."""
    checks = [(len(after.rooms), len(before.rooms), MAX_ROOMS, "rooms"),
              (len(after.rules), len(before.rules), MAX_RULES, "rules")]
    checks += [(len(devices), len(before.rooms.get(room, {})), MAX_DEVICES_PER_ROOM, "devices per room")
               for room, devices in after.rooms.items()]
    return next((f"A home is limited to {limit} {what}." for new, old, limit, what in checks
                 if new > limit and new > old), None)


SAMPLE = (
    'define sensor temp in "living room" as 20C',
    'define actuator fan in "living room" as off',
    "define sensor temp in kitchen as 22C",
    "define actuator light in kitchen as off",
    'when "living room" temp > 80F then set "living room" fan to on',
)


def fields(state):
    return {f"{r}.{n}": (d.kind, d.dtype, d.value)
            for r, devices in state.rooms.items() for n, d in devices.items()} | {
        "rules": [r.to_state() for r, _ in state.rules]}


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
    history: list = field(default_factory=list)   # undo points: (before, after, label)
    log: list = field(default_factory=list)       # trace of every action (Inspector)
    chat_log: list = field(default_factory=list)  # only what was sent from Chat

    recent: deque = field(default_factory=deque)  # times of the latest commands

    def _too_fast(self):
        now = time.monotonic()
        while self.recent and now - self.recent[0] >= RATE_LIMIT_WINDOW:
            self.recent.popleft()
        if len(self.recent) >= RATE_LIMIT_COUNT:
            return True
        self.recent.append(now)
        return False

    def _record(self, raw, reply, debug, chat=False):
        entry = (raw[:MAX_INPUT_LEN], reply, debug)
        self.log.append(entry)
        del self.log[:-MAX_LOG]
        if chat:
            self.chat_log.append(entry)
            del self.chat_log[:-MAX_LOG]

    def _slow_down(self, raw, chat=False):
        reply = {"ok": False, "stage": "limit", "debug": {"limit": "rate"},
                 "message": "You're going a bit fast. Please wait a few seconds and try again."}
        self._record(raw, reply, {"limit": "rate", "changes": {}}, chat)
        return reply

    @synchronized
    def load_sample(self):
        if self._too_fast():
            return self._slow_down("Load sample home")
        history = self.env.history
        if history.current.rooms:
            return {"ok": False, "stage": "semantic", "message": "The home already has rooms."}
        for command in SAMPLE:
            history, reply = run_command(history, command)
            if not reply["ok"]:
                return reply
        reply = {"ok": True, "message": "Sample home loaded.", "debug": {"commands": list(SAMPLE)}}
        return self._finish("Load sample home", "", history.current, reply)

    @synchronized
    def latched(self, command, room, device):
        """Rules on this sensor that are true now and stay true, so they don't fire again."""
        history, _ = run_command(self.env.history, command)
        return [rule.text for (rule, before), (_, after)
                in zip(self.env.state.rules, history.current.rules)
                if before and after
                and any((r.room, r.device) == (room, device) for r in extract_refs(rule.cond))]

    @synchronized
    def preview(self, command):
        """Run a command on the current house without saving it."""
        history, reply = run_command(self.env.history, command)
        return reply, snapshot(history.current)

    @synchronized
    def run(self, raw, chat=False):
        if self._too_fast():
            return self._slow_down(raw, chat)
        command = canonical(raw, self.env.rooms)
        history, reply = run_command(self.env.history, command)
        return self._finish(raw, command, history.current, reply, chat)

    @synchronized
    def remove(self, room, device=None):
        name = " ".join(map(display_name, filter(None, (room, device))))
        if self._too_fast():
            return self._slow_down(f"Remove {name}")
        debug = {"action": "RemoveOp", "room": room, "device": device}
        match step(self.env.state, RemoveOp(room, device)):
            case Ok((state, reply)):
                rules = reply["removed_rules"]
                extra = f" and {rules} rule(s) that used it" if rules else ""
                reply = {"ok": True, "op": "RemoveOp", "message": f"Removed {name}{extra}.",
                         "debug": debug}
            case Err(error):
                state = self.env.state
                reply = {"ok": False, "stage": "semantic", "message": error.message, "debug": debug}
        return self._finish(f"Remove {name}", "", state, reply)

    @synchronized
    def remove_rule(self, index, expected):
        # The new grammar omits deleteStmt. Use the engine operation only for a
        # confirmed UI action, never by interpreting chat input.
        if self._too_fast():
            return self._slow_down(f"Delete rule {index}")
        if not 1 <= index <= len(self.env.rules) or self.env.rules[index - 1].text != expected:
            return {"ok": False, "stage": "semantic", "message": "Rules changed. Confirm removal again."}
        title = f"Delete rule {index}"
        debug = {"action": "DeleteRuleOp", "index": index}
        match step(self.env.state, DeleteRuleOp(index)):
            case Ok((state, reply)):
                reply = dict({"ok": True, "op": "DeleteRuleOp"}, **reply, debug=debug)
            case Err(error):
                state = self.env.state
                reply = {"ok": False, "stage": "semantic", "message": error.message, "debug": debug}
        return self._finish(title, title, state, reply)

    def _save(self, state):
        # Env.commit saves first, so an I/O failure leaves the current home untouched.
        self.env.commit(self.env.history.push(state))

    def _finish(self, raw, command, state, reply, chat=False):
        current = self.env.state
        if reply["ok"] and (message := over_quota(current, state)):
            state = current
            reply = {"ok": False, "stage": "limit", "message": message,
                     "debug": dict(reply.get("debug") or {}, limit="quota")}
        changes = diff(fields(current), fields(state))
        if reply["ok"] and state != current:              # latches count as a change too
            if self.history and current != self.history[-1][1]:
                self.history.clear()                      # another session changed the home
            try:
                self._save(state)
            except OSError:
                reply = {"ok": False, "stage": "storage", "message": "Could not save the change. Check file permissions."}
            else:
                self.history.append((current, state, raw[:MAX_INPUT_LEN]))
                del self.history[:-30]   # in place: the list outlives a refresh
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
        self._record(raw, reply, debug, chat)
        return reply

    @synchronized
    def undo(self, chat=False):
        before, after, label = self.history[-1]
        if self.env.state != after:
            self.history.clear()
            return "The home changed in another session. Undo history cleared."
        self._save(before)
        self.history.pop()
        message = f"Undone: {friendly(label, before.rooms)}"
        self._record("Undo", {"ok": True, "message": message},
                     {"changes": diff(fields(after), fields(before))}, chat)
        return message

    @synchronized
    def reset(self):
        self._save(HomeState())
        self.log.clear()
        self.chat_log.clear()
        self.history.clear()
