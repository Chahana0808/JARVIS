"""Arithmetic, done by code so the answer is always right.

The language model is never asked to do sums (small models get them wrong).
Understands things like:
    "5 x 5"   "five times five"   "12 plus 30"   "100 divided by 4"   "5 into 5"
    "20 percent of 150"   "9 squared"   "square root of 144"   "2 to the power of 8"
"""
import ast
import math
import operator
import re

_UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
          "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}
_LEAD_IN = re.compile(r"^(?:calculate|compute|work out|solve|tell me|what(?:'s| is)|whats|how much is)\s+")
_TRAILING = re.compile(r"\s*(?:for me|equals?|equal to|is)?\s*$")

# Longest phrases first, so "divided by" wins over "by".
_PHRASES = [
    (r"\bsquare root of\s+(\d+(?:\.\d+)?)", r"sqrt(\1)"),
    (r"\bto the power of\b|\bto the power\b|\braised to\b", "**"),
    (r"\bpercent of\b|% of\b", "/100*"),
    (r"\bmultiplied by\b|\btimes\b|\binto\b|(?<=\d)\s*[x×]\s*(?=\d)", "*"),
    (r"\bdivided by\b|\bover\b|÷", "/"),
    (r"\bplus\b|\band\b", "+"),
    (r"\bminus\b|\bless\b", "-"),
    (r"\bsquared\b", "**2"),
    (r"\bcubed\b", "**3"),
]
_SAFE_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.Pow: operator.pow}
_SPOKEN_OPS = [("**", "to the power of"), ("*", "times"), ("/", "divided by"), ("+", "plus"), ("-", "minus")]


def _words_to_digits(text: str) -> str:
    """'twenty five times two' -> '25 times 2'"""
    text = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text)      # "twenty-five" -> "twenty five" (minus signs are left alone)
    out, tokens, i = [], text.split(), 0
    while i < len(tokens):
        word = tokens[i]
        if word in _TENS:
            value = _TENS[word]
            if i + 1 < len(tokens) and tokens[i + 1] in _UNITS and _UNITS[tokens[i + 1]] < 10:
                value += _UNITS[tokens[i + 1]]
                i += 1
            out.append(str(value))
        elif word in _UNITS:
            out.append(str(_UNITS[word]))
        else:
            out.append(word)
        i += 1
    return " ".join(out)


def to_expression(text: str) -> str | None:
    """Turn a spoken sum into something like '5*5', or None if it isn't arithmetic."""
    t = text.lower().replace(",", "").replace("?", "").strip()
    t = _TRAILING.sub("", _LEAD_IN.sub("", t))
    if re.search(r"[a-z]", t):                        # "five times five" -> "5 times 5"
        t = _words_to_digits(t)
    for pattern, symbol in _PHRASES:
        t = re.sub(pattern, f" {symbol} " if not symbol.startswith("sqrt") else symbol, t)
    t = re.sub(r"\s+", "", t)
    if not re.fullmatch(r"(?:sqrt\(\d+(?:\.\d+)?\)|[\d.+\-*/()])+", t):
        return None
    if not (re.search(r"[+\-*/]", t) or "sqrt" in t) or not re.search(r"\d", t):
        return None
    return t


def _evaluate(node):
    """Work out a parsed sum, allowing only numbers and + - * / ** and sqrt."""
    if isinstance(node, ast.Expression):
        return _evaluate(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 12 or abs(left) > 1e6):
            raise ValueError("too large")
        return _SAFE_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _evaluate(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "sqrt" and len(node.args) == 1:
        return math.sqrt(_evaluate(node.args[0]))
    raise ValueError("not arithmetic")


def _tidy(number: float) -> str:
    """25.0 -> '25',  3.14159265 -> '3.1416',  1234567 -> '1,234,567'"""
    if abs(number - round(number)) < 1e-9:
        return f"{round(number):,}"
    return f"{number:,.4f}".rstrip("0").rstrip(".")


def _spoken(expression: str) -> str:
    """'20/100*150' is awkward to say, so rebuild the question in words."""
    text = re.sub(r"sqrt\(([\d.]+)\)", r"the square root of \1", expression)
    text = text.replace("/100*", " percent of ")
    for symbol, word in _SPOKEN_OPS:
        text = text.replace(symbol, f" {word} ")
    return re.sub(r"\s+", " ", text).strip()


def solve(text: str) -> dict | None:
    """{'question': '5 times 5', 'answer': '25'}, {'error': 'zero'|'other'}, or None if not a sum."""
    expression = to_expression(text)
    if expression is None:
        return None
    try:
        value = _evaluate(ast.parse(expression, mode="eval"))
    except ZeroDivisionError:
        return {"error": "zero"}
    except (ValueError, SyntaxError, OverflowError, TypeError):
        return {"error": "other"}
    return {"question": _spoken(expression), "answer": _tidy(value)}
