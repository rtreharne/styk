"""Whether drafted text is in the words, and at the level, of UK A level Mathematics or Physics.

Asked for in the prompt (`llm.style.UK_MATHS`, `UK_PHYSICS`), and then checked here, because a model
drafting from American material only half follows the instruction. Passages in American wording are
rewritten once; passages beyond A level, or that stay American, are left out.
"""

import re
from dataclasses import dataclass

from llm.style import UK_MATHS, UK_PHYSICS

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


# Physics. Units are matched by name, so "voltmeter" and "parameter" are not caught.
AMERICAN_PHYSICS = re.compile(
    r"\b(?:kilo|centi|milli|micro|nano)?(?:meter|liter)s?\b|\bnet (?:external )?forces?\b|\bnormal forces?\b|"
    r"\bgrounded\b|\bgrounding\b|\bground wires?\b|\bindex of refraction\b|\bspecific heat\b(?! capacity)|"
    r"\b(?:feet|foot|inch|inches|miles?|mph|pounds?|ounces?|gallons?|yards?|Fahrenheit|horsepower|BTU)\b|"
    r"\b(?:kilo)?calories?\b|\bslopes?\b|\brise over run\b|"
    r"\b(?:ioni|quanti|polari|magneti|crystalli|vapori|neutrali|normali|standardi|analy|summari|recogni|"
    r"organi|characteri|minimi|maximi|utili|ideali|visuali|capitali)z(?:e|es|ed|ing|ation|ations)\b",
    re.IGNORECASE,
)
# Not in A level Physics.
BEYOND_PHYSICS = re.compile(
    r"\bmoments? of inertia\b|\brotational (?:kinetic energy|inertia|dynamics)\b|"
    r"\bangular (?:momentum|acceleration)\b|\bspecial relativity\b|\bLorentz\b|\btime dilation\b|"
    r"\blength contraction\b|\brelativistic\b|\bSchr(?:ö|o)dinger\b|\bquantum numbers?\b|\bHeisenberg\b|"
    r"\bMaxwell'?s equations\b|\bGauss'?s law\b|\bAmp(?:è|e)re'?s law\b|\bBiot\b|\bself-inductance\b|"
    r"\bmutual inductance\b|\b(?:electrical|AC|circuit|complex) impedance\b|\breactance\b|\bRLC\b|\bBernoulli\b|\bPoiseuille\b|"
    r"\bReynolds\b|\bentropy\b|\bCarnot\b|\bheat engines?\b|\b(?:thin|converging|diverging) lens(?:es)?\b|"
    r"\b(?:concave|convex) mirrors?\b|\bray tracing\b|\blens equation\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Subject:
    """What a drafted course is held to: its name, the prompt, and the two checks."""

    name: str
    prompt: str
    american: re.Pattern
    beyond: re.Pattern

    def american_wording(self, text):
        match = self.american.search(text)
        return match.group(0) if match else None

    def beyond_a_level(self, text):
        match = self.beyond.search(text)
        return match.group(0) if match else None


MATHS = Subject("Mathematics", UK_MATHS, AMERICAN, BEYOND)
PHYSICS = Subject("Physics", UK_PHYSICS, AMERICAN_PHYSICS, BEYOND_PHYSICS)

american_wording = MATHS.american_wording
beyond_a_level = MATHS.beyond_a_level
