"""Form identifiers and legacy aliases for controllers without Task B."""
import re

try:
    import controller.normalizer as shared
except ModuleNotFoundError as exc:
    if exc.name != "controller.normalizer":
        raise
    shared = None


def display_name(name):
    return shared.display_name(name) if shared else name.replace("_", " ").capitalize()


def friendly(text, rooms):
    """Engine text for people: living_room.fan -> Living Room Fan."""
    for room, items in rooms.items():
        for name in items:
            label = f"{display_name(room)} {display_name(name)}"
            text = re.sub(rf"\b{room}[. ]{name}\b", label, text)
        if "_" in room:
            text = re.sub(rf"\b{room}\b", display_name(room), text)
    return text


def identifier(text):
    if shared:
        name = shared.canonical_name(text)
        if not shared.is_valid_name(name):
            raise ValueError("Use a name starting with a letter or underscore.")
        return shared.to_dsl_name(name)
    name = "_".join(text.lower().split())
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
        raise ValueError("Use letters, numbers and spaces. Start with a letter or underscore.")
    return name


def canonical(text, rooms):
    # Task B needs the untouched input for quoted names, coaching and debug.
    if shared:
        return text
    text = text.lower().strip()
    text = re.sub(r'"([a-z_][a-z0-9_ ]*)"', lambda m: "_".join(m[1].split()), text)
    # A valid two-token device reference wins over a room with the same words.
    if text.split(" ", 1)[0] in {"define", "simulate", "set", "when", "what", "show", "delete"}:
        return text
    for room in sorted(rooms, key=len, reverse=True):
        if "_" in room:
            phrase = re.escape(room.replace("_", " "))
            text = re.sub(r"\b" + phrase + r"(?=\s+\w+)", room, text)
            if text == "check " + room.replace("_", " "):
                text = "check " + room
    for pattern, replacement in (
        (r"turn (on|off) (\w+) (\w+)", r"set \2 \3 to \1"),
        (r"make (\w+) (\w+) (.+)", r"simulate \1 \2 to \3"),
        (r"add sensor (\w+) in ([\w ]+) at (.+)", r"define sensor \1 in \2 as \3"),
        (r"add ([\w, ]+) in ([\w ]+)", r"define actuator \1 in \2 as off"),
        (r"if (.+) turn (on|off) (\w+) (\w+)", r"when \1 then set \3 \4 to \2"),
        (r"how hot is (.+?)\??", r"what is \1?"),
        (r"check (\w+)", r"what is status of \1?"),
        (r"list (rules|devices)", r"show \1"),
    ):
        if match := re.fullmatch(pattern, text):
            text = match.expand(replacement)
            if text.startswith("define "):
                start, room = text.split(" in ", 1)
                room, value = room.rsplit(" as ", 1)
                text = f"{start} in {'_'.join(room.split())} as {value}"
            break
    return text
