#!/usr/bin/env python3
"""Enumerate the runtime input directory and dump case.json / task.md text.

Usage:
    python list_inputs.py [INPUT_DIR]

Defaults to /input at evaluation time. Prints a file tree plus the full text of
case.json and task.md so the agent can read the actual task and contract in one
shot, without guessing content from directory labels.
"""
import json
import os
import sys


def _walk(base, prefix=""):
    lines = []
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return lines
    for name in entries:
        path = os.path.join(base, name)
        if os.path.isdir(path):
            lines.append(prefix + name + "/")
            lines.extend(_walk(path, prefix + "  "))
        else:
            size = os.path.getsize(path)
            lines.append("{} {} ({} bytes)".format(prefix, name, size))
    return lines


def main(argv):
    base = argv[1] if len(argv) > 1 else "/input"
    if not os.path.isdir(base):
        print("input dir not found: {}".format(base))
        return 2
    print("== FILES under {} ==".format(base))
    for line in _walk(base):
        print(line)

    for name in ("case.json", "task.md"):
        path = os.path.join(base, name)
        if not os.path.isfile(path):
            print("\n== {} (missing) ==".format(name))
            continue
        print("\n== {} ==".format(path))
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            content = fh.read()
        if name.endswith(".json"):
            try:
                content = json.dumps(json.loads(content), ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                pass
        print(content)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
