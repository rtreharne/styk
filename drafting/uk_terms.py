"""Whether drafted text is in the words, and at the level, of UK A level Mathematics.

Asked for in the prompt (`llm.style.UK_MATHS`), and then checked here, because a model drafting from
American material only half follows the instruction. Passages in American wording are rewritten once;
passages beyond A level, or that stay American, are left out.
"""

import re

# American words with a plain UK equivalent. Plurals and endings are matched; "exponential" is not.
AMERICAN = re.compile(
    r"\bslopes?\b|\bradicals?\b|\bexponents?\b|\bparenthes[ie]s\b|\bfactoring\b|\bFOIL\b|"
    r"\babsolute values?\b|\brational expressions?\b|\blowest terms\b|\bgreatest common (?:factor|divisor)\b|"
    r"\bleast common (?:denominator|multiple)\b|\bPythagorean\b|\bpoint-slope\b|"
    r"\bcritical (?:numbers?|points?|values?)\b|\babsolute (?:maxim|minim|extrem)\w*|\b[a-z] prime\b|\bprime of\b",
    re.IGNORECASE,
)
# Taught after A level, or only in further mathematics.
BEYOND = re.compile(
    r"\bsynthetic division\b|\bcomplex (?:numbers?|conjugates?|zeros?|roots?|solutions?|plane|coefficients?)\b|"
    r"\bDescartes|\brational (?:zeros?|roots?) theorem\b|\bfundamental theorem of algebra\b|"
    r"\blinear factori[sz]ation theorem\b|\bmean value theorem\b|\bimaginary\b|\bi\^2\b|"
    r"\bFermat\b|\bextreme value theorem\b|\bRolle",
    re.IGNORECASE,
)


def american_wording(text):
    match = AMERICAN.search(text)
    return match.group(0) if match else None


def beyond_a_level(text):
    match = BEYOND.search(text)
    return match.group(0) if match else None
