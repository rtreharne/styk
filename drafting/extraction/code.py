"""Shared rules for spotting code by its font and writing it out."""

import re

MONO_FONT = re.compile(r"mono|courier|consol|menlo|code", re.I)
CODE_MARKS = re.compile(r"[(){}\[\]=;<>#$|\\]|<-|->")


def is_mono_font(name):
    return bool(name) and bool(MONO_FONT.search(name))


def fence(lines):
    """A fenced block, or inline code for a lone name such as a file label."""
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    if not lines:
        return ""
    if len(lines) == 1 and not CODE_MARKS.search(lines[0]) and len(lines[0].split()) <= 3:
        return f"`{lines[0].strip()}`"
    return "```\n" + "\n".join(lines) + "\n```"


class Writer:
    """Collects prose lines and groups consecutive code lines into one block."""

    def __init__(self):
        self.parts, self.code = [], []

    def add_code(self, line):
        self.code.append(line.rstrip())

    def add_text(self, line):
        self.end_code()
        if line.strip():
            self.parts.append(line.rstrip())

    def end_code(self):
        if self.code:
            self.parts.append(fence(self.code))
            self.code = []

    def result(self):
        self.end_code()
        return "\n".join(p for p in self.parts if p)
