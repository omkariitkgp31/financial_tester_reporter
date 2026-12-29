"""Safe arithmetic for formulas written by the model.

Only numbers, brackets and + - * / ** (or ^) are allowed. Nothing is ever executed as code.
Usage: python -m finagent.calculator "(1,223 - 1,007) / 1,007 * 100"
"""
import ast
import math
import operator
import re
import sys

MAX_LENGTH = 300
MAX_EXPONENT = 100
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.Pow: operator.pow}


class CalculatorError(ValueError):
    """The expression is not plain arithmetic, or has no usable result."""


def parse(expression):
    """The expression as a syntax tree, with commas and typed signs tidied. Nothing is run."""
    if not isinstance(expression, str) or not expression.strip():
        raise CalculatorError("empty expression")
    if len(expression) > MAX_LENGTH:
        raise CalculatorError("expression is too long")
    text = expression.strip().replace("×", "*").replace("÷", "/").replace("−", "-")
    text = text.replace("^", "**")  # the model writes powers both ways
    # Drop thousands commas, Indian (1,62,990) or Western (162,990), but not a stray "1,2".
    text = re.sub(r"(?<![\d.])\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d|,\d)", lambda m: m[0].replace(",", ""), text)
    try:
        return ast.parse(text, mode="eval").body
    except SyntaxError:
        raise CalculatorError(f"not valid arithmetic: {expression}") from None


def calculate(expression):
    """Return the result as a float, or raise CalculatorError."""
    tree = parse(expression)
    try:
        result = _value(tree)
    except ZeroDivisionError:
        raise CalculatorError("division by zero") from None
    except OverflowError:
        raise CalculatorError("result is too large") from None
    if not math.isfinite(result):
        raise CalculatorError("result is too large")
    return result


def _value(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _value(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise CalculatorError("exponent is too large")
        result = OPERATORS[type(node.op)](left, right)
        if isinstance(result, complex):
            raise CalculatorError("root of a negative number")
        return result
    raise CalculatorError("only numbers, brackets and + - * / ** are allowed")


if __name__ == "__main__":
    try:
        print(calculate(" ".join(sys.argv[1:])))
    except CalculatorError as error:
        sys.exit(f"Error: {error}")
