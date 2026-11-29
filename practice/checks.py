"""What a question must satisfy before it is allowed into the bank."""

import re

from courses.templatetags.richtext import maths_problem

SHAPES = {"mcq": (4, range(1, 2)), "maq": (5, range(2, 4))}  # options, how many correct
MAX_OPTION_CHARS = 300
# The student has only the question: it must not lean on something they cannot see.
UNSEEN = re.compile(r"\b(the (notes|material|lecture|passage|slides?|chapter)|mentioned (above|earlier))\b", re.I)
REFERS_TO_CODE = re.compile(
    r"\b(following (code|function|snippet|loop|script)|(code|function|snippet|loop|script) (below|above|shown))\b",
    re.I,
)
# Where the notes have maths, it is LaTeX in the questions too.
_UNSET_MATHS = re.compile(r"[α-ωΔΘΛΣΦΨΩµ²³⁰¹⁴-⁹⁻₀-₉×°√≈≤≥±∝]")
_NOT_PROSE = re.compile(r"```.*?```|`[^`\n]*`|\$\$.+?\$\$|\$[^$\n]+\$", re.S)
# "Which two statements...", "Select 3": the student must not be told how many to choose.
SAYS_HOW_MANY = re.compile(
    r"\b(which|select|choose|identify|pick|name)\s+(the\s+)?(two|three|2|3)\b"
    r"|\b(two|three|2|3)\s+(of\s+(the|these)\s+(following\s+)?)?(statements|options|answers|choices)\b",
    re.I,
)
# Our own field names, which mean nothing to a student.
FIELD_NAMES = re.compile(r"\bcode (field|_language)\b|\bcode_language\b", re.I)
CATCH_ALL = re.compile(r"\b(all|none|both|neither) of (the )?(above|these)\b", re.I)


def normalise(text):
    return " ".join(re.findall(r"[a-z0-9_]+|[<>=!+\-*/%]+", text.lower()))


def structure_problem(kind, stem, options):
    """The rules that hold for every question, whoever wrote it. None means fine."""
    count, correct = SHAPES[kind]
    if not stem.strip():
        return "The question is empty."
    if len(options) != count:
        return f"There must be {count} options."
    texts = [o["text"].strip() for o in options]
    if not all(texts) or any("\n" in t or len(t) > MAX_OPTION_CHARS for t in texts):
        return "Every option needs a single line of text."
    # Maths is compared as written: x^2 and x_2 differ only in what normalising throws away.
    if len({t if "$" in t else normalise(t) or t for t in texts}) != count:
        return "Two options say the same thing."
    right = sum(bool(o["correct"]) for o in options)
    if right not in correct:
        return "Mark exactly one option correct." if kind == "mcq" else "Mark two or three options correct."
    return None


def generated_problem(kind, stem, options, existing_stems, maths=False):
    """Further rules for questions written by the model."""
    if problem := structure_problem(kind, stem, options):
        return problem
    if maths_problem(stem, *(o["text"] for o in options)):
        return "has maths that cannot be shown"
    if maths and any(_UNSET_MATHS.search(_NOT_PROSE.sub(" ", t)) for t in (stem, *(o["text"] for o in options))):
        return "has maths that is not written as LaTeX"
    if UNSEEN.search(stem):
        return "refers to material the student cannot see"
    if REFERS_TO_CODE.search(stem) and "```" not in stem:
        return "refers to code it does not show"
    if kind == "maq" and SAYS_HOW_MANY.search(stem):
        return "says how many options are correct"
    if FIELD_NAMES.search(stem):
        return "mentions the code field"
    if any(CATCH_ALL.search(o["text"]) for o in options):
        return "has a catch-all option"
    if _length_gives_it_away(options):
        return "the correct answer stands out by length"
    if _is_duplicate(stem, existing_stems):
        return "duplicate"
    return None


def open_problem(stem, existing_stems):
    if maths_problem(stem):
        return "has maths that cannot be shown"
    if UNSEEN.search(stem):
        return "refers to material the student cannot see"
    if REFERS_TO_CODE.search(stem) and "```" not in stem:
        return "refers to code it does not show"
    if _is_duplicate(stem, existing_stems):
        return "duplicate"
    return None


def _seen_length(text):
    """Roughly what a student sees: LaTeX commands are far longer than their symbols."""
    if "$" not in text:
        return len(text)
    text = re.sub(r"\\(mathrm|text|dfrac|frac|left|right)(?![A-Za-z])|\\[,;]", "", text)
    return len(re.sub(r"[{}$^_]", "", re.sub(r"\\[A-Za-z]+", "x", text)))


def _length_gives_it_away(options):
    right = [_seen_length(o["text"]) for o in options if o["correct"]]
    wrong = [_seen_length(o["text"]) for o in options if not o["correct"]]
    mean_right, mean_wrong = sum(right) / len(right), sum(wrong) / len(wrong)
    # Short answers such as numbers vary by a few characters without meaning anything.
    return abs(mean_right - mean_wrong) > 20 and mean_right > 1.6 * mean_wrong


def _is_duplicate(stem, existing_stems):
    words = set(normalise(stem).split())
    for other in existing_stems:
        theirs = set(normalise(other).split())
        if words and len(words & theirs) / len(words | theirs) > 0.85:
            return True
    return False
