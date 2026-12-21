#!/usr/bin/env python3
"""
casio_calc.py - emulator of a non-programmable Casio scientific calculator
(fx-82 / fx-991 "ES" family behaviour).  Python 3.8+, no dependencies.

Emulated behaviour
  * 15-digit internal precision, 10-digit display, range +-9.999999999e99
  * Casio operator priority (implicit multiplication binds tighter than x / ÷,
    so 1/2π = 1/(2π), 6÷2(1+2) = 1;  -2^2 = -4;  2^3^2 = 2^9)
  * DEG / RAD / GRA with exact values for multiples of 90 deg (sin 180 = 0 ...)
  * Norm1 / Norm2 / Fix n / Sci n display modes
  * Math ERROR / Syntax ERROR, Ans, memories A-F, M, X, Y, STO, M+, M-
  * sin cos tan (and inverses), hyperbolics, log, ln, sqrt, cbrt, root, x!, nPr,
    nCr, Pol, Rec, Abs, Int, Intg, Rnd, GCD, LCM, Ran#, RanInt, %, °, S<=>D, DMS
"""
import math
import random
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction



# Errors and numeric helpers

class CalcError(Exception):
    pass


def math_error():
    return CalcError("Math ERROR")


def syntax_error():
    return CalcError("Syntax ERROR")


def r15(x):
    """Round to 15 significant digits (the calculator's internal precision)."""
    if x == 0 or x != x or math.isinf(x):
        return x
    return float(f"{x:.14e}")


def chk(x):
    """Validate a result: 15 digits, range check, underflow to 0."""
    x = float(x)
    if x != x or math.isinf(x):
        raise math_error()
    x = r15(x)
    if abs(x) >= 1e100:
        raise math_error()
    if abs(x) < 1e-99:
        return 0.0
    return x + 0.0  # turns -0.0 into 0.0



# Display formatting

def _strip(s):
    return s.rstrip("0").rstrip(".") if "." in s else s


def _sig(x, n):
    """Round x to n significant digits (half up) -> (mantissa Decimal, exponent)."""
    q = Decimal(1).scaleb(-(n - 1))
    d = Decimal(f"{x:.15g}")
    if d == 0:
        return Decimal(0).quantize(q), 0
    e = d.adjusted()
    m = d.scaleb(-e).quantize(q, rounding=ROUND_HALF_UP)
    if abs(m) >= 10:
        m = m.scaleb(-1)
        e += 1
    return m, e


def fmt_norm(x, lo):
    m, e = _sig(x, 10)
    if lo <= e <= 9:
        return _strip(format(m.scaleb(e), "f"))
    return f"{_strip(format(m, 'f'))}×10^{e}"


def fmt_fix(x, n):
    if abs(x) >= 1e10:
        return fmt_norm(x, -2)
    q = Decimal(f"{x:.15g}").quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP)
    s = format(q, "f")
    return s.lstrip("-") if q == 0 else s


def fmt_sci(x, n):
    m, e = _sig(x, n)
    return f"{format(m, 'f')}×10^{e}"


# Tokenizer

ARITY = {
    "sin": (1,), "cos": (1,), "tan": (1,), "asin": (1,), "acos": (1,), "atan": (1,),
    "sinh": (1,), "cosh": (1,), "tanh": (1,), "asinh": (1,), "acosh": (1,), "atanh": (1,),
    "log": (1, 2), "ln": (1,), "sqrt": (1,), "cbrt": (1,), "abs": (1,),
    "int": (1,), "intg": (1,), "rnd": (1,), "root": (2,), "gcd": (2,), "lcm": (2,),
    "pol": (2,), "rec": (2,), "ranint": (2,), "dms": (3,),
}
VARS = "ABCDEFMXY"
CONSTS = ("pi", "ans", "ran#", "npr", "ncr")

TOKEN_RE = re.compile(
    r"""\s*(?:
          (?P<num>(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d+)?)
         |(?P<id>[A-Za-z]+\#?)
         |(?P<op>[-+*/^(),!%°²³×÷√π])
        )""",
    re.X,
)


def tokenize(s):
    s = s.strip()
    tokens, pos = [], 0
    while pos < len(s):
        m = TOKEN_RE.match(s, pos)
        if not m:
            raise syntax_error()
        pos = m.end()
        if m.group("num") is not None:
            tokens.append(("NUM", float(m.group("num"))))
        elif m.group("op") is not None:
            op = m.group("op")
            if op == "×":
                op = "*"
            elif op == "÷":
                op = "/"
            if op == "π":
                tokens.append(("ID", "pi"))
            elif op == "√":
                tokens.append(("ID", "sqrt"))
            else:
                tokens.append(("OP", op))
        else:
            name = m.group("id")
            low = name.lower()
            if name == "e":
                tokens.append(("ID", "e"))
            elif low in ARITY or low in CONSTS:
                tokens.append(("ID", low))
            elif name.isupper() and all(c in VARS for c in name):
                tokens.extend(("ID", c) for c in name)  # AB = A x B
            else:
                raise syntax_error()
    return tokens


# Parser / evaluator (Casio priority order)

class Parser:
    def __init__(self, calc, tokens):
        self.c, self.t, self.i = calc, tokens, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def next(self):
        tok = self.peek()
        self.i += 1
        return tok

    def accept(self, *ops):
        k, v = self.peek()
        if k == "OP" and v in ops:
            self.i += 1
            return v
        return None

    def close_paren(self):
        # a missing ")" is allowed only at the very end (Casio auto-closes)
        if not self.accept(")") and self.i < len(self.t):
            raise syntax_error()

    def parse(self):
        v = self.expr()
        if self.i != len(self.t):
            raise syntax_error()
        return v

    def expr(self):                       # + -
        v = self.term()
        while True:
            op = self.accept("+", "-")
            if not op:
                return v
            r = self.term()
            v = chk(v + r if op == "+" else v - r)

    def term(self):                       # x ÷
        v = self.perm()
        while True:
            op = self.accept("*", "/")
            if not op:
                return v
            r = self.perm()
            if op == "*":
                v = chk(v * r)
            else:
                if r == 0:
                    raise math_error()
                v = chk(v / r)

    def perm(self):                       # nPr nCr
        v = self.implicit()
        while self.peek() in (("ID", "npr"), ("ID", "ncr")):
            name = self.next()[1]
            r = self.implicit()
            v = chk(self.c.nPr(v, r) if name == "npr" else self.c.nCr(v, r))
        return v

    def implicit(self):                   # 2π, 3(4+1), 2sin30 ...
        v = self.unary()
        while self.starts_operand():
            v = chk(v * self.unary())
        return v

    def starts_operand(self):
        k, v = self.peek()
        if k == "NUM":
            return self.t[self.i - 1][0] != "NUM"
        if k == "OP":
            return v == "("
        if k == "ID":
            return v not in ("npr", "ncr")
        return False

    def unary(self):                      # (-)  lower than ^
        op = self.accept("+", "-")
        if op == "-":
            return chk(-self.unary())
        if op == "+":
            return self.unary()
        return self.power()

    def power(self):                      # ^  (right associative)
        base = self.postfix()
        if self.accept("^"):
            return chk(self.c.pow(base, self.signed_power()))
        return base

    def signed_power(self):
        op = self.accept("+", "-")
        if op == "-":
            return chk(-self.signed_power())
        if op == "+":
            return self.signed_power()
        return self.power()

    def postfix(self):                    # ! x² x³ % °
        v = self.primary()
        while True:
            op = self.accept("!", "²", "³", "%", "°")
            if op is None:
                return v
            if op == "!":
                v = chk(self.c.fact(v))
            elif op == "²":
                v = chk(v * v)
            elif op == "³":
                v = chk(v * v * v)
            elif op == "%":
                v = chk(v / 100)
            else:
                v = chk(self.c.from_deg(v))

    def primary(self):
        kind, val = self.next()
        if kind == "NUM":
            return val
        if kind == "OP" and val == "(":
            v = self.expr()
            self.close_paren()
            return v
        if kind == "ID":
            if val in ARITY:
                return self.function(val)
            if val == "pi":
                return r15(math.pi)
            if val == "e":
                return r15(math.e)
            if val == "ans":
                return self.c.ans
            if val == "ran#":
                return random.randint(0, 999) / 1000
            if val in VARS:
                return self.c.mem[val]
        raise syntax_error()

    def function(self, name):
        if self.accept("("):
            args = [self.expr()]
            while self.accept(","):
                args.append(self.expr())
            self.close_paren()
        else:
            if ARITY[name] != (1,):
                raise syntax_error()
            args = [self.bare_operand()]
        if len(args) not in ARITY[name]:
            raise syntax_error()
        return chk(getattr(self.c, "f_" + name)(*args))

    def bare_operand(self):               # e.g.  sin 30,  sqrt 9
        op = self.accept("+", "-")
        if op == "-":
            return -self.bare_operand()
        if op == "+":
            return self.bare_operand()
        return self.postfix()



# The calculator

STORE_RE = re.compile(r"^(.*?)\s*(?:->|→|(?i:sto))\s*([A-FMXY])\s*$")
MEM_RE = re.compile(r"^(.*?)\s*M([+-])\s*$")


class Calculator:
    def __init__(self):
        self.angle = "DEG"
        self.disp = ("norm", 1)           # norm 1|2, fix 0-9, sci 1-10
        self.ans = 0.0
        self.mem = {k: 0.0 for k in VARS}
        self.extra = None

    # ---- angle handling ---------------------------------------------------
    def to_rad(self, x):
        return {"DEG": x * math.pi / 180, "RAD": x, "GRA": x * math.pi / 200}[self.angle]

    def from_rad(self, x):
        return {"DEG": x * 180 / math.pi, "RAD": x, "GRA": x * 200 / math.pi}[self.angle]

    def from_deg(self, x):                # the ° postfix
        return {"DEG": x, "RAD": x * math.pi / 180, "GRA": x * 10 / 9}[self.angle]

    def _quad(self, x):
        """Number of exact quarter turns in x, or None."""
        unit = {"DEG": 90.0, "RAD": math.pi / 2, "GRA": 100.0}[self.angle]
        if abs(x) / unit * 90 >= 1e10:    # |x| >= 1e10 degrees
            raise math_error()
        q = x / unit
        k = round(q)
        if k == 0:
            return 0 if q == 0 else None
        return k if abs(q - k) <= 1e-13 * abs(q) else None

    # ---- functions ---------------------------------------------------------
    def f_sin(self, x):
        k = self._quad(x)
        return (0, 1, 0, -1)[k % 4] if k is not None else math.sin(self.to_rad(x))

    def f_cos(self, x):
        k = self._quad(x)
        return (1, 0, -1, 0)[k % 4] if k is not None else math.cos(self.to_rad(x))

    def f_tan(self, x):
        k = self._quad(x)
        if k is not None:
            if k % 2:
                raise math_error()
            return 0.0
        return math.tan(self.to_rad(x))

    def f_asin(self, x):
        if abs(x) > 1:
            raise math_error()
        return self.from_rad(math.asin(x))

    def f_acos(self, x):
        if abs(x) > 1:
            raise math_error()
        return self.from_rad(math.acos(x))

    def f_atan(self, x):
        return self.from_rad(math.atan(x))

    def f_sinh(self, x):
        return math.sinh(x)

    def f_cosh(self, x):
        return math.cosh(x)

    def f_tanh(self, x):
        return math.tanh(x)

    def f_asinh(self, x):
        return math.asinh(x)

    def f_acosh(self, x):
        if x < 1:
            raise math_error()
        return math.acosh(x)

    def f_atanh(self, x):
        if abs(x) >= 1:
            raise math_error()
        return math.atanh(x)

    def f_log(self, a, b=None):
        if b is None:                     # log(x): base 10
            if a <= 0:
                raise math_error()
            return math.log10(a)
        if a <= 0 or a == 1 or b <= 0:    # log(base, x)
            raise math_error()
        return math.log(b) / math.log(a)

    def f_ln(self, x):
        if x <= 0:
            raise math_error()
        return math.log(x)

    def f_sqrt(self, x):
        if x < 0:
            raise math_error()
        return math.sqrt(x)

    def f_cbrt(self, x):
        return math.copysign(abs(x) ** (1 / 3), x)

    def f_root(self, n, x):               # n-th root of x
        if n == 0:
            raise math_error()
        return self.pow(x, 1 / n)

    def f_abs(self, x):
        return abs(x)

    def f_int(self, x):
        return float(math.trunc(x))

    def f_intg(self, x):
        return float(math.floor(x))

    def f_rnd(self, x):
        mode, n = self.disp
        if mode == "fix":
            return float(Decimal(f"{x:.15g}").quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP))
        m, e = _sig(x, 10 if mode == "norm" else n)
        return float(m.scaleb(e))

    def f_gcd(self, a, b):
        self._ints(a, b)
        return math.gcd(int(a), int(b))

    def f_lcm(self, a, b):
        self._ints(a, b)
        a, b = int(a), int(b)
        return 0 if a == 0 or b == 0 else abs(a * b) // math.gcd(a, b)

    def f_ranint(self, a, b):
        self._ints(a, b)
        if a > b:
            raise math_error()
        return random.randint(int(a), int(b))

    def f_dms(self, d, m, s):             # degrees, minutes, seconds -> decimal
        return d + m / 60 + s / 3600

    def f_pol(self, x, y):
        r = chk(math.hypot(x, y))
        th = chk(self.from_rad(math.atan2(y, x)))
        self.mem["X"], self.mem["Y"] = r, th
        self.extra = [("r", r), ("θ", th)]
        return r

    def f_rec(self, r, th):
        x = chk(r * self.f_cos(th))
        y = chk(r * self.f_sin(th))
        self.mem["X"], self.mem["Y"] = x, y
        self.extra = [("X", x), ("Y", y)]
        return x

    # ---- helpers for operators --------------------------------------------
    @staticmethod
    def _ints(*vals):
        for v in vals:
            if v != int(v) or v < 0 or v >= 1e10:
                raise math_error()

    def pow(self, a, b):
        if a == 0:
            if b <= 0:
                raise math_error()
            return 0.0
        if a < 0 and b != int(b):         # only odd roots allowed, e.g. (-8)^(1/3)
            fr = Fraction(b).limit_denominator(999)
            if abs(float(fr) - b) <= 1e-12 * abs(b) and fr.denominator % 2 == 1:
                mag = math.pow(-a, b)
                return -mag if fr.numerator % 2 else mag
            raise math_error()
        return math.pow(a, b)

    def fact(self, x):
        if x != int(x) or x < 0 or x > 69:
            raise math_error()
        return float(math.factorial(int(x)))

    def nPr(self, n, r):
        self._ints(n, r)
        n, r = int(n), int(r)
        if r > n or math.lgamma(n + 1) - math.lgamma(n - r + 1) > 230:
            raise math_error()
        return float(math.perm(n, r))

    def nCr(self, n, r):
        self._ints(n, r)
        n, r = int(n), int(r)
        if r > n or (math.lgamma(n + 1) - math.lgamma(r + 1) - math.lgamma(n - r + 1)) > 230:
            raise math_error()
        return float(math.comb(n, r))

    # ---- evaluation & display ---------------------------------------------
    def evaluate(self, text):
        text = text.strip()
        self.extra = None
        if text and text[0] in "+*/^×÷²³!%":      # operator first -> use Ans
            text = "Ans" + text
        try:
            v = Parser(self, tokenize(text)).parse()
        except (ArithmeticError, ValueError):
            raise math_error()
        except RecursionError:
            raise syntax_error()
        self.ans = v
        return v

    def fmt(self, x):
        mode, n = self.disp
        if mode == "norm":
            return fmt_norm(x, -2 if n == 1 else -9)
        if mode == "fix":
            return fmt_fix(x, n)
        return fmt_sci(x, n)

    def show(self, v):
        lines = [self.fmt(v)]
        if self.extra:
            lines = [f"{k} = {self.fmt(val)}" for k, val in self.extra]
        return "\n".join(lines)

    def to_fraction(self):
        x = self.ans
        if x == int(x):
            return self.fmt(x)
        f = Fraction(x).limit_denominator(99999)
        if abs(float(f) - x) > 1e-12 * abs(x):
            return "Can't convert to a fraction"
        n, d = abs(f.numerator), f.denominator
        whole, rem = divmod(n, d)
        sign = "-" if f < 0 else ""
        if len(str(whole)) + len(str(rem)) + len(str(d)) > 10:
            return "Can't convert to a fraction"
        mixed = f"{sign}{whole} {rem}/{d}" if whole else f"{sign}{rem}/{d}"
        return f"{sign}{n}/{d}" + (f"   ({mixed})" if whole else "")

    def to_dms(self):
        x = self.ans
        total = (Decimal(f"{abs(x):.15g}") * 3600).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        d, rem = divmod(total, 3600)
        m, s = divmod(rem, 60)
        return f"{'-' if x < 0 else ''}{int(d)}°{int(m)}′{_strip(format(s, 'f'))}″"

    # ---- command line front-end -------------------------------------------
    def command(self, line):
        w = line.lower().split()
        if not w:
            return None
        if w[0] == "mode" and len(w) > 1:
            w = w[1:]
        c = w[0]
        if c in ("deg", "rad", "gra") and len(w) == 1:
            self.angle = c.upper()
            return f"Angle unit: {self.angle}"
        if c in ("norm1", "norm2") and len(w) == 1:
            self.disp = ("norm", int(c[-1]))
            return f"Display: Norm {c[-1]}"
        if c == "norm" and len(w) == 2 and w[1] in ("1", "2"):
            self.disp = ("norm", int(w[1]))
            return f"Display: Norm {w[1]}"
        if c in ("fix", "sci") and len(w) == 2 and w[1].isdigit():
            n = int(w[1])
            if c == "fix" and 0 <= n <= 9:
                self.disp = ("fix", n)
                return f"Display: Fix {n}"
            if c == "sci" and 0 <= n <= 10:
                self.disp = ("sci", n or 10)
                return f"Display: Sci {n}"
            return "Syntax ERROR"
        if c in ("frac", "s<>d", "s<=>d") and len(w) == 1:
            return self.to_fraction()
        if c == "dms" and len(w) == 1:
            return self.to_dms()
        if c in ("clr", "clear") and len(w) == 1:
            self.mem = {k: 0.0 for k in VARS}
            self.ans = 0.0
            return "Memory cleared"
        if c == "mem" and len(w) == 1:
            return "  ".join(f"{k}={self.fmt(v)}" for k, v in self.mem.items())
        if c in ("help", "?") and len(w) == 1:
            return HELP
        return None

    def process(self, line):
        """Handle one line of input and return the text the calculator shows."""
        line = line.strip()
        try:
            out = self.command(line)
            if out is not None:
                return out
            m = STORE_RE.match(line)
            if m:
                v = self.evaluate(m.group(1)) if m.group(1) else self.ans
                self.ans = self.mem[m.group(2)] = v
                return f"{self.show(v)}   → {m.group(2)}"
            m = MEM_RE.match(line)
            if m:
                v = self.evaluate(m.group(1)) if m.group(1) else self.ans
                self.mem["M"] = chk(self.mem["M"] + v if m.group(2) == "+" else self.mem["M"] - v)
                self.ans = v
                return f"{self.show(v)}   M = {self.fmt(self.mem['M'])}"
            return self.show(self.evaluate(line))
        except CalcError as e:
            return str(e)


HELP = """\
Type an expression, e.g.  sin(30)   2π   6÷2(1+2)   10nCr3   5!   √(2)   1E3
Functions : sin cos tan asin acos atan sinh cosh tanh asinh acosh atanh
            log(x) log(base,x) ln sqrt cbrt root(n,x) abs int intg rnd gcd lcm
            Pol(x,y) Rec(r,θ) RanInt(a,b) Ran#  dms(d,m,s)
Operators : + - * / ^  ! ² ³ % °  nPr nCr    constants: pi e    Ans
Memory    : 5*3 -> A   (or 'sto A')   A..F X Y M   |  expr M+  /  expr M-  |  mem  clr
Settings  : deg | rad | gra     norm1 | norm2 | fix N | sci N
Convert   : frac (last answer as a fraction)     dms (last answer as ° ′ ″)
An expression that starts with an operator uses Ans:  +5   *2   ^2
Use E for x10^n (1E3 = 1000); lowercase e is Euler's number.    quit to exit."""


def main():
    calc = Calculator()
    if len(sys.argv) > 1:
        print(calc.process(" ".join(sys.argv[1:])))
        return
    print("Casio-style scientific calculator  -  type 'help' for help, 'quit' to exit")
    while True:
        try:
            line = input(f"[{calc.angle}] ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line.lower() in ("quit", "exit", "q"):
            break
        if line:
            print(calc.process(line))


if __name__ == "__main__":
    main()
