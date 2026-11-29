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
