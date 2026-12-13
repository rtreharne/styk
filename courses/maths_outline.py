"""The pilot of the A level Mathematics course: which OpenStax sections make each block.

Titles are ours, in UK terms. The sections are only addresses: drafting reads each page, writes new
objectives and notes, and keeps nothing of the page.
"""

TITLE = "OCR A Level Mathematics (H230)"
GROUP_WORD = "Module"
DEFAULTS = {"calculation_kind": "algebra"}
DESCRIPTION = (
    "Practice for A level Mathematics, one module at a time. Objectives and notes are written in new "
    "words from OpenStax books (Algebra and Trigonometry 2e, by Jay Abramson and contributing authors; "
    "Calculus Volume 1, by Gilbert Strang, Edwin Herman and contributing authors; Precalculus 2e), which "
    "are licensed CC BY-NC-SA 4.0: https://openstax.org. This course is not endorsed by OpenStax or by OCR."
)

ALGEBRA = "https://openstax.org/books/algebra-and-trigonometry-2e/pages/"
CALCULUS = "https://openstax.org/books/calculus-volume-1/pages/"
PRECALCULUS = "https://openstax.org/books/precalculus-2e/pages/"

# (module number, module title, [(block title, address)])
MODULES = [
    (1, "Algebra and functions", [
        ("Indices", ALGEBRA + "1-2-exponents-and-scientific-notation"),
        ("Surds and fractional indices", ALGEBRA + "1-3-radicals-and-rational-exponents"),
        ("Expanding brackets and polynomials", ALGEBRA + "1-4-polynomials"),
        ("Factorising", ALGEBRA + "1-5-factoring-polynomials"),
        ("Algebraic fractions", ALGEBRA + "1-6-rational-expressions"),
        ("Quadratic equations", ALGEBRA + "2-5-quadratic-equations"),
        ("Quadratic functions and their graphs", ALGEBRA + "5-1-quadratic-functions"),
        ("Inequalities and the modulus", ALGEBRA + "2-7-linear-inequalities-and-absolute-value-inequalities"),
        ("Simultaneous equations", ALGEBRA + "11-1-systems-of-linear-equations-two-variables"),
        ("Simultaneous equations with a quadratic", ALGEBRA
         + "11-3-systems-of-nonlinear-equations-and-inequalities-two-variables"),
        ("Dividing polynomials", ALGEBRA + "5-4-dividing-polynomials"),
        ("The factor and remainder theorems", ALGEBRA + "5-5-zeros-of-polynomial-functions"),
        ("Partial fractions", ALGEBRA + "11-4-partial-fractions"),
        ("Composite functions", ALGEBRA + "3-4-composition-of-functions"),
        ("Inverse functions", ALGEBRA + "3-7-inverse-functions"),
        ("Transformations of graphs", ALGEBRA + "3-5-transformation-of-functions"),
        ("Modulus functions", ALGEBRA + "3-6-absolute-value-functions"),
    ]),
    (2, "Differentiation", [
        ("Differentiating from first principles", CALCULUS + "3-1-defining-the-derivative"),
        ("Rules of differentiation", CALCULUS + "3-3-differentiation-rules"),
        ("Rates of change", CALCULUS + "3-4-derivatives-as-rates-of-change"),
        ("Differentiating trigonometric functions", CALCULUS + "3-5-derivatives-of-trigonometric-functions"),
        ("The chain rule", CALCULUS + "3-6-the-chain-rule"),
        ("Implicit differentiation", CALCULUS + "3-8-implicit-differentiation"),
        ("Differentiating exponentials and logarithms",
         CALCULUS + "3-9-derivatives-of-exponential-and-logarithmic-functions"),
        # Not 4.3 (maxima and minima): it is mostly extreme-value theory, beyond A level, and drafting
        # leaves almost nothing of it. This section has the A level content on stationary points.
        ("Stationary points and curvature", CALCULUS + "4-5-derivatives-and-the-shape-of-a-graph"),
    ]),
    (3, "Coordinate geometry in the (x, y) plane", [
        ("Straight lines", ALGEBRA + "4-1-linear-functions"),
        ("Distance and midpoint", ALGEBRA + "2-1-the-rectangular-coordinate-systems-and-graphs"),
        ("Parametric equations", PRECALCULUS + "8-6-parametric-equations"),
    ]),
]
