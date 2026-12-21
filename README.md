# My First Repo - Calculator Project

# Casio Calculator in Python

A command-line emulator of a **non-programmable Casio scientific calculator** (fx-82 / fx-991 style). It follows the same operator priority, 15-digit internal precision, 10-digit display and error behaviour as the real thing, so the answers match what you would see on the calculator.

Single file, pure Python, no dependencies.

## Features

- **Casio-style accuracy:** 15-digit internal rounding, 10-digit display (`0.1+0.2` gives `0.3`)
- **Casio operator priority:** `1/2π` is `1/(2π)`, `6÷2(1+2)` is `1`, `-2^2` is `-4`
- **Angle modes:** DEG, RAD, GRA, with exact results at multiples of 90° (`sin(180)` is exactly `0`)
- **Display modes:** Norm1, Norm2, Fix, Sci
- **Errors:** `Math ERROR` and `Syntax ERROR`, as on the calculator
- **Memory:** `Ans`, variables `A`–`F`, `M`, `X`, `Y`, plus `STO`, `M+`, `M-`
- **Conversions:** fraction (S⇔D) and degrees-minutes-seconds

## Requirements

Python 3.8 or newer.

## Quick start

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
python casio_calc.py
```

You get an interactive prompt that shows the current angle mode:

```
[DEG] sin(30)
0.5
[DEG] 1/3
0.3333333333
[DEG] 2π
6.283185307
[DEG] 10nCr3
120
```

Run a single calculation without the prompt:

```bash
python casio_calc.py "sqrt(2)^2"
```

Type `help` inside the calculator for the command list and `quit` to exit.

## Supported functions and operators

| Category | Available |
|---|---|
| Arithmetic | `+` `-` `*` `/` `×` `÷` `^` `x²` `x³` `x!` `%` |
| Trigonometry | `sin` `cos` `tan` `asin` `acos` `atan` |
| Hyperbolic | `sinh` `cosh` `tanh` `asinh` `acosh` `atanh` |
| Logs and roots | `log(x)` `log(base,x)` `ln` `sqrt` `√` `cbrt` `root(n,x)` |
| Combinatorics | `nPr` `nCr` |
| Rounding | `Int` `Intg` `Rnd` `Abs` |
| Number theory | `GCD` `LCM` |
| Coordinates | `Pol(x,y)` `Rec(r,θ)` |
| Random | `Ran#` `RanInt(a,b)` |
| Constants | `pi` `π` `e` |
| Angle and time | `°` postfix, `dms(d,m,s)` |

Functions work with or without brackets (`sin30` and `sin(30)` are the same). A missing closing bracket at the end of an expression is accepted.

## Commands

| Command | What it does |
|---|---|
| `deg` / `rad` / `gra` | Set the angle unit |
| `norm1` / `norm2` | Normal display (switches to scientific notation outside 10⁻² / 10⁻⁹ to 10¹⁰) |
| `fix N` | Fixed number of decimal places (0–9) |
| `sci N` | Scientific notation with N significant digits (0 means 10) |
| `frac` | Show the last answer as a fraction |
| `dms` | Show the last answer as degrees, minutes, seconds |
| `mem` | Show all memory variables |
| `clr` | Clear memory and `Ans` |
| `help` | Show help |
| `quit` | Exit |

## Memory and Ans

```
[DEG] 5*3 -> A       store 15 in A
15   → A
[DEG] A+1
16
[DEG] 3*4 M+         add 12 to memory M
12   M = 12
[DEG] +5             starts with an operator, so it uses Ans
```

A line that starts with `+`, `*`, `/` or `^` automatically uses the previous answer, as on the calculator.

## Using it in your own code

```python
from casio_calc import Calculator

calc = Calculator()
print(calc.process("sin(30)"))   # '0.5'  (formatted text, as the calculator shows it)
print(calc.evaluate("2pi"))      # 6.28318530717959  (the number itself)

calc.process("rad")              # switch to radians
```

Errors from `evaluate` are raised as `CalcError("Math ERROR")` or `CalcError("Syntax ERROR")`. `process` catches them and returns the message instead.

## Good to know

- Use capital `E` for ×10ⁿ: `1E3` is 1000. A lowercase `e` is Euler's number, as on a Casio.
- Results are plain text (`1×10^10`), not Casio's natural textbook layout.
- Not included: complex numbers, matrices, statistics, equation solver, base-n modes.

## Contributing

Issues and pull requests are welcome. If you find an input where the output differs from a real Casio, please open an issue with the expression, the calculator model and the result it shows.

## License

MIT. Add a `LICENSE` file to the repo, or swap this line for the license you prefer.

