"""How everything the model writes for people should read."""

# Code keeps its own spelling: `color` in CSS or `summarize` in R must not be "corrected".
BRITISH = (
    "Write in British English spelling. Never change the spelling of code, of names from a "
    "programming language or library, or of titles."
)

# Asked for plainly, or subject terms such as sugar names get set as code too.
CODE_IN_BACKTICKS = (
    "Use backticks only for programming code: function names, variables, operators and code "
    "expressions. Never use them for subject terms such as chemicals, genes, species, units or formulae."
)

# Added only for material that has maths in it, so that other subjects read as before.
MATHS = (
    "Write every symbol, equation, and number with a unit as LaTeX between single dollar signs, "
    "such as $v = f\\lambda$ or $3.0\\times10^{8}\\,\\mathrm{m\\,s^{-1}}$, with units upright "
    "inside \\mathrm{}. Never use Unicode superscripts, subscripts or Greek letters, and never put "
    "maths in backticks. Only these commands can be shown: Greek letters, \\frac \\dfrac \\sqrt "
    "\\left \\right \\mathrm \\text \\vec \\bar \\hat \\overline \\dot, \\times \\cdot \\pm "
    "\\le \\ge \\ne \\approx \\propto \\ll \\to \\circ \\degree \\infty \\sum \\int, \\sin and "
    "other function names, and \\, \\quad. No matrices or aligned environments. Write \\$ for money."
)
