"""Algebra for "Work it out" questions: reading what a student types, and judging it in code.

Our own small parser and arithmetic over an allowed list. Nothing typed is ever executed, and no
text goes to SymPy or `eval`. The model never supplies the number or expression a student is marked
against: code computes it, or checks the model's by the inverse operation.
"""
