#!/usr/bin/env python3
"""Set one value in clipforge.config.yaml without losing its comments.

    python tools/config_set.py transcription.whisper_device cuda
    echo "$KEY" | python tools/config_set.py llm.gemini.api_key --stdin
    python tools/config_set.py --get processing.clip_workers

The installers use it (windows/, clipforge.sh): a YAML round-trip would drop
every comment that documents the file. Only keys that already exist in the
file can be set (the example file lists them all), so a typo fails loudly
instead of adding a key nothing reads. Secrets are never printed.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = ROOT / "clipforge.config.yaml"
SECRET_HINTS = ("key", "secret", "token", "password", "cookies")

_LINE = re.compile(r"^(?P<indent>[ ]*)(?P<key>[A-Za-z0-9_]+):(?P<rest>.*)$")


class ConfigEditError(ValueError):
    pass


def _split_value_comment(rest: str) -> tuple[str, str]:
    """' value   # note' -> ('value', '   # note'); quotes protect a '#'."""
    quote = None
    for i, ch in enumerate(rest):
        if ch in ("'", '"'):
            if quote is None:
                quote = ch
            elif quote == ch:
                quote = None
        elif ch == "#" and quote is None and (i == 0 or rest[i - 1] in " \t"):
            value = rest[:i]
            return value.strip(), rest[len(value.rstrip()):]
    return rest.strip(), ""


def _find(lines: list[str], dotted: str) -> int:
    """Index of the line holding ``dotted`` (a.b.c), by indentation."""
    want = dotted.split(".")
    stack: list[tuple[int, str]] = []   # (indent, key) of the open mappings
    for i, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _LINE.match(line)
        if not m:
            continue
        indent = len(m.group("indent"))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = [k for _, k in stack] + [m.group("key")]
        if path == want:
            return i
        value, _ = _split_value_comment(m.group("rest"))
        if value == "":
            stack.append((indent, m.group("key")))
    raise ConfigEditError(f"{dotted}: not in the config file (check the spelling)")


def _render(value: str) -> str:
    """A scalar as YAML: numbers/booleans bare, everything else double-quoted."""
    v = value.strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", v) or v in ("true", "false"):
        return v
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def set_value(text: str, dotted: str, value: str) -> str:
    lines = text.split("\n")
    i = _find(lines, dotted)
    m = _LINE.match(lines[i])
    _, comment = _split_value_comment(m.group("rest"))
    lines[i] = f"{m.group('indent')}{m.group('key')}: {_render(value)}{comment}"
    return "\n".join(lines)


def get_value(text: str, dotted: str) -> str:
    lines = text.split("\n")
    m = _LINE.match(lines[_find(lines, dotted)])
    value, _ = _split_value_comment(m.group("rest"))
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return value


def _secret(dotted: str) -> bool:
    return any(h in dotted.lower() for h in SECRET_HINTS)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("key", help="dotted path, e.g. transcription.whisper_device")
    ap.add_argument("value", nargs="?", help="new value (or use --stdin)")
    ap.add_argument("--stdin", action="store_true", help="read the value from stdin")
    ap.add_argument("--get", action="store_true", help="print the current value")
    ap.add_argument("--file", default=str(DEFAULT_FILE))
    args = ap.parse_args(argv)
    path = Path(args.file)
    if not path.exists():
        print(f"config file not found: {path}", file=sys.stderr)
        return 2
    text = path.read_text(encoding="utf-8")
    try:
        if args.get:
            value = get_value(text, args.key)
            print("(set)" if _secret(args.key) and value else value)
            return 0
        value = sys.stdin.read().strip() if args.stdin else args.value
        if value is None:
            ap.error("give a value or --stdin")
        new = set_value(text, args.key, value)
    except ConfigEditError as e:
        print(str(e), file=sys.stderr)
        return 1
    path.write_text(new, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    shown = "(hidden)" if _secret(args.key) else value
    print(f"set {args.key} = {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
