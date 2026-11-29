"""Find notes that repeat the source word for word, before the source is deleted."""

import re

WORDS_IN_A_RUN = 12
LINES_IN_A_CODE_RUN = 4

_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.S)
_MATHS = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$", re.S)


def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def _runs(items, size):
    return {tuple(items[i : i + size]) for i in range(len(items) - size + 1)}


def _code_lines(text):
    return [stripped for line in text.split("\n") if len(stripped := "".join(line.split())) > 3]


class Source:
    def __init__(self, text):
        self.word_runs = _runs(_words(text), WORDS_IN_A_RUN)
        self.word_runs |= _runs(_words(_MATHS.sub(" ", text)), WORDS_IN_A_RUN)
        self.line_runs = _runs(_code_lines(text), LINES_IN_A_CODE_RUN)

    def is_copied_by(self, passage):
        prose = _FENCE.sub(" ", passage)
        # An equation is a fact, not wording, and its LaTeX alone can be a dozen "words".
        if _runs(_words(_MATHS.sub(" ", prose)), WORDS_IN_A_RUN) & self.word_runs:
            return True
        return any(_runs(_code_lines(code), LINES_IN_A_CODE_RUN) & self.line_runs
                   for code in _FENCE.findall(passage))
