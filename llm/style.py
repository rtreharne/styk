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
    "\\le \\ge \\ne \\approx \\propto \\ll \\to \\circ \\degree \\infty \\sum \\int \\binom, \\sin and "
    "other function names, \\mathbb{R} and the other number sets, \\cup \\cap \\in \\notin \\subset "
    "\\implies \\iff, and \\, \\quad. A cases or pmatrix table may have up to 10 rows and 6 columns "
    "(columns separated by &, rows by \\\\). Other matrices and aligned environments cannot be shown. "
    "Write \\$ for money."
)

# For a course whose material is American but whose students sit UK A level Mathematics.
UK_MATHS = (
    "The students are preparing for UK A level Mathematics. The material may be American: put the "
    "objectives and notes in UK terms, such as gradient (not slope), surds (not radicals), index and "
    "indices (not exponent), brackets (not parentheses), factorising (not factoring), expanding "
    "brackets (not FOIL), highest common factor, lowest common denominator, simplest form (not lowest "
    "terms), algebraic fractions (not rational expressions), modulus (not absolute value), roots of an "
    "equation or polynomial (not zeros), Pythagoras' theorem and BIDMAS. Aim the objectives at what an "
    "A level student is asked to do, and leave out what is beyond A level Mathematics, such as complex "
    "numbers, synthetic division, the rational zeros theorem, Descartes' rule of signs, the mean value "
    "theorem and related rates in context. Never mention the book or its authors."
)

# For a course whose material is American but whose students sit OCR A level Physics.
UK_PHYSICS = (
    "The students are preparing for UK A level Physics. The material may be American: put the objectives "
    "and notes in UK terms, such as resultant force (not net force), normal contact force, earthed (not "
    "grounded), refractive index (not index of refraction), specific heat capacity (not specific heat), "
    "potential difference, e.m.f., metres and litres, and SI units throughout (never feet, miles, pounds, "
    "calories or Fahrenheit). Aim the objectives at what an A level student is asked to do: define, state, "
    "describe, explain and calculate with the equations an A level course uses, in SI units with sensible "
    "significant figures. Leave out what is beyond A level Physics, such as moment of inertia and "
    "rotational dynamics, angular momentum, special relativity, lenses and mirrors, Maxwell's equations "
    "and calculus-based derivations. In A level Physics, distance (or distance travelled) is the length of "
    "the path taken, never the magnitude of displacement. A section often recaps earlier ideas: write "
    "objectives only for what it is mainly about, each covering a different idea, and fewer if there are "
    "fewer ideas. Do not include programming code. Never mention the book or its authors."
)
