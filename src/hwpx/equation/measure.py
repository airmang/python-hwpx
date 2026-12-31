# SPDX-License-Identifier: Apache-2.0
"""Measure an EqEdit script the way Hancom sizes an equation box.

Hancom stores an equation's box as ``<hp:sz>`` and its baseline as
``baseLine`` (the share of the box height above the baseline, in percent).
A reader that lays the page out from the file uses the stored box, so a box
that is too wide leaves a gap after the equation and one that is too narrow
lets the next characters overlap it. Hancom itself was observed (on macOS)
to lay the equation out again and rewrite ``<hp:sz>`` when it saves the
document, whatever size was stored; the stored box still matters until then
and for every other reader. On Windows Hancom keeps the stored box and
``baseLine`` when it saves, and lays the page out with them.

The width is the one Hangul 2024 itself saves, wherever that is known: Hangul adds up a fixed advance for
each glyph and a few gaps, and ``_stored_width`` adds up the same numbers (1,805 scripts saved by Hangul 2024
at base sizes 1000, 1100 and 1200 in ``HancomEQN`` and ``HYhwpEQ``, and again at 800 and 900, plus a few
one-line HYhwpEQ glyphs at ten further sizes; see the second half of this module and
``tests/data/equation_hancom_2024_saved_widths.json``). ``measure_equation`` takes no font and gives the
``HancomEQN`` box, the font ``add_equation`` writes unless told otherwise. A script, size or font that was not
checked against Hangul -- another base size, a matrix, ``cases``, a line break, ``root ... of`` and so on --
keeps the estimate described below.

The height and the baseline are Hangul 2024's as well where the width is: the same boxes were read for how
high each part stands (``_SavedBox._script_box`` and its neighbours; 8,421 boxes checked, see
``tests/test_equation_height_hancom_2024_saved.py``). Elsewhere they are estimated -- except that an equation
of one line gets the height and baseline Hangul 2024 saves for one line at its size, at any size
(``_line_height``, ``_line_above``; ``tests/data/equation_hancom_2024_followup_boxes.json``).

The estimate lays the script out as boxes (width, ascent, descent) by its
structure -- characters by glyph, ``over`` and ``atop`` fractions, ``choose``/
``binom`` binomials (two rows in stretched parentheses), ``^``/``_`` scripts,
``sqrt``/``root``, decorations such as ``vec`` and ``dyad``, big operators
with their limits, ``lim`` with the limit below, matrices and ``pile``, and
``#`` line breaks. Keyword names that stand
for one symbol (Greek letters, ``lbrace``, ``prime``, ``DEG``, ...) count as
that symbol, not as their letters. ``rm`` sets the letters after it upright
until ``it`` or the end of the group, and a ``+`` or ``-`` with nothing before
it is a sign, with space only after it.

The estimate's widths are in em of the base size for the ``HYhwpEQ`` equation font,
at base size 1100. Since 2026-11 they are fitted to what
desktop Hangul 2024 on Windows needs, because that is the reader that lays the
line out with the stored box: synthetic scripts (1,800 measurements, in the two
equation fonts ``HYhwpEQ`` and ``HancomEQN``; a glyph gets the wider of the two) were each set alone in
a box far wider than itself, the page drawn, and the distance from the start
of the box to the right edge of the ink taken as the needed width (see
``tests/data/equation_windows_needed_widths.json``). The estimate is meant
never to fall below that, so it runs a little wide (about 9% at the median).
Windows needs a few percent more than the boxes macOS saved
(``tests/data/equation_hancom_boxes.json``), which the tables were fitted to
before; heights and baselines still come from those.

The width does not grow in step with ``baseUnit``: Hangul draws a 1100
equation 2% wider than a 1000 one and a 1150 one 13% wider. ``_SIZE_FACTORS``
holds the correction seen at fourteen sizes from 800 to 2000; between two
measured sizes the wider neighbour is used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple

from ..errors import HwpxValueError
from .eqedit import (
    _ATOM_END,
    _FONT_SWITCHES,
    MAX_GROUP_DEPTH,
    MAX_SOURCE_LENGTH,
    EquationConversionError,
    _keyword,
    _tokenize,
)
from .tokens import (
    ACCENTS,
    BIG_OPERATORS,
    FUNCTIONS,
    GREEK,
    LEFT_SCRIPTS,
    MATRIX_ENVIRONMENTS,
    OPERATORS,
    SYMBOL_OPERATORS,
)

__all__ = ["EquationSize", "measure_equation"]

#: The font ``add_equation`` writes unless told otherwise, and the one ``measure_equation`` measures for.
_DEFAULT_FONT = "HancomEQN"

# Widths and gaps in em of the base size.
_DIGIT = 0.48
_LOWER = 0.57  # italic lowercase letters not listed in _LETTER_WIDTHS
_UPPER = 0.81  # italic capitals not listed in _LETTER_WIDTHS
_UPRIGHT_LOWER = 0.54  # upright lowercase (function names, ``rm``) not listed in _UPRIGHT_WIDTHS
_UPRIGHT_UPPER = 0.74
_GREEK = 0.57  # lowercase Greek letters not listed in _GREEK_WIDTHS
_GREEK_UPPER = 0.78
_HANGUL = 0.96
_PUNCT = 0.18
# ``%``: Hangul saved ``95%`` 1650 wide at baseUnit 900 where it saved ``95`` 900 wide (36 public equations).
_PERCENT = 0.8
_COMMA_SPACE = 0.17  # after a comma
_BRACKET = 0.35  # ( ) and a stretched delimiter not listed in _STRETCHED
_SQUARE_BRACKET = 0.26  # [ ]
_SAFETY = 0.05  # added once to every box: the widths were read off page images, a pixel or two coarse
_ALONE_TRIM = 0.2  # a relation or symbol with nothing on either side loses its spacing
_ALONE = {"circ": 0.58}  # the degree sign written as ^{circ}
_BRACE = 0.56  # { } drawn by lbrace / rbrace
_BAR = 0.45  # | drawn by LINE / vert
_DOUBLE_BAR = 1.3  # VERT: the double bar with a space on each side
_PRIME = 0.2  # ' and prime
_DEGREE = 0.47  # DEG
_OPERATOR_GLYPH = 1.03  # an operator or relation not listed in _OPERATOR_GLYPHS
_OPERATOR_SPACE = 0.18  # on each side of an operator or relation
_FUNCTION_PAD = 0.16
_LIMIT_WORD_PAD = 0.40  # after max, min: Hangul 2024 saved ``max _{x} y`` 3075 and ``min _{x} y`` 2775 at 1100
_CALL_GAP = 0.1  # before a ( that follows an operand: f ( x )
_ACCENT_PAD = 0.06  # a bar, arrow or arc reaches a little past what it covers
_CAPITAL_BASE_SCRIPT = 0.12  # a script after an italic capital stands clear of its slant
_CAPITAL_SCRIPT = 0.06  # a script that starts with a capital
_AFTER_SCRIPT = 0.19  # between a script and what follows it on the line
_BEFORE_FUNCTION = 0.08  # between an operand and a function name: ab sin C
_EMPTY_BASE = 0.12  # the room of an empty base that only carries scripts: {} _{n}
_SPACE = 0.5  # ~
_THIN_SPACE = 0.125  # `
_OTHER = 0.36
_SYMBOL = 1.05
_SCRIPT_SCALE = 0.55
_SCRIPT_WIDTH = 0.75  # a script's glyphs are drawn this wide, relative to the base size
_SCRIPT_RAISE = 0.48
_SUBSCRIPT_DROP = -0.2
_FRACTION_PAD = 0.25
_FRACTION_GAP = 0.34
_FRACTION_AXIS = 0.37
_ATOP_GAP = 0.14  # atop stacks like over without the rule
_ROOT_SIGN = 1.21
_ROOT_INDEX_ROOM = 0.41  # a root's index sits in the sign's left notch up to this width
_ROOT_TOP = 0.14
_BIG_OPERATOR = 1.24
_BIG_OPERATOR_HEIGHT = 1.25
_INTEGRAL_SIGN = 0.88
_INTEGRAL_SPACE = 0.36
_INTEGRAL_HEIGHT = 2.27
_INTEGRAL_LIMIT_EXTRA = 0.2
_LIMIT_SCALE = 0.75
_LIMIT_WIDTH = 0.67  # a limit's glyphs are drawn this wide, relative to the base size
_LIMIT_GAP = 0.035
_ACCENT_TOP = 0.25
_COLUMN_GAP = 0.2
_ROW_GAP = 0.25
_LINE_GAP = 0.3
_ASCENT = 0.85
_DESCENT = 0.14

_MATRICES = frozenset(MATRIX_ENVIRONMENTS) | {"pile", "lpile", "rpile"}
_INTEGRALS = {"int": 1, "oint": 1, "dint": 2, "tint": 3}
#: Delimiters a matrix environment draws around its cells, as the opening delimiter and how many.
_MATRIX_DELIMITERS = {
    "pmatrix": ("(", 2), "bmatrix": ("[", 2), "Bmatrix": ("{", 2), "vmatrix": ("|", 2),
    "Vmatrix": ("|", 2), "dmatrix": ("|", 2), "cases": ("{", 1),
}
#: Italic Latin letters whose glyph is narrower or wider than the default for their case. None is narrower than
#: Hangul 2024 saved the letter alone at 1100 (HancomEQN, all 52 letters, italic and upright; #957).
_LETTER_WIDTHS = {
    "a": 0.48, "b": 0.41, "c": 0.41, "d": 0.55, "e": 0.46, "f": 0.55, "g": 0.41, "h": 0.54, "i": 0.35,
    "j": 0.41, "k": 0.48, "l": 0.36, "m": 0.82, "n": 0.55, "o": 0.48, "p": 0.48, "q": 0.42, "r": 0.41,
    "s": 0.46, "t": 0.35, "u": 0.55, "v": 0.48, "w": 0.69, "x": 0.55, "y": 0.48, "z": 0.48, "A": 0.75,
    "B": 0.71, "C": 0.74, "D": 0.77, "E": 0.72, "F": 0.66, "G": 0.69, "H": 0.80, "I": 0.39, "J": 0.53,
    "K": 0.80, "L": 0.62, "M": 0.94, "N": 0.80, "O": 0.78, "P": 0.71, "Q": 0.78, "R": 0.70, "S": 0.58,
    "T": 0.79, "U": 0.79, "V": 0.80, "W": 1.02, "X": 0.79, "Y": 0.80, "Z": 0.65,
}
#: Upright lowercase letters whose glyph is narrower or wider than ``_UPRIGHT_LOWER``.
_UPRIGHT_WIDTHS = {
    "a": 0.48, "b": 0.55, "c": 0.48, "d": 0.55, "e": 0.52, "f": 0.41, "g": 0.55, "h": 0.55, "i": 0.28,
    "j": 0.25, "k": 0.55, "l": 0.28, "m": 0.82, "n": 0.55, "o": 0.52, "p": 0.55, "q": 0.55, "r": 0.41,
    "s": 0.46, "t": 0.35, "u": 0.55, "v": 0.55, "w": 0.75, "x": 0.62, "y": 0.55, "z": 0.48, "A": 0.75,
    "B": 0.69, "C": 0.62, "D": 0.69, "E": 0.69, "F": 0.62, "G": 0.69, "H": 0.75, "I": 0.35, "J": 0.41,
    "K": 0.75, "L": 0.62, "M": 0.89, "N": 0.75, "O": 0.69, "P": 0.62, "Q": 0.69, "R": 0.69, "S": 0.60,
    "T": 0.75, "U": 0.75, "V": 0.75, "W": 0.96, "X": 0.75, "Y": 0.75, "Z": 0.62,
}
#: Delimiters that ``LEFT``/``RIGHT`` and matrices stretch, by the opening or closing glyph.
_STRETCHED = {"(": 0.39, ")": 0.39, "[": 0.44, "]": 0.44, "|": 0.44, "{": 0.58, "}": 0.58}
_STRETCHED_NAMES = {"lbrace": "{", "rbrace": "}", "langle": "(", "rangle": ")", "lfloor": "[", "rfloor": "]",
                    "lceil": "[", "rceil": "]", "line": "|", "vert": "|"}
#: Operator and relation glyphs; each also gets ``_OPERATOR_SPACE`` on both sides.
_OPERATOR_GLYPHS = {"+": 0.65, "-": 0.69, "=": 0.71, "<": 0.8, ">": 0.8, "times": 0.61}
#: The room an operator, relation, symbol or punctuation mark takes between two operands, spacing
#: included: what desktop Hangul needed for ``a T b`` beyond ``ab``.
_TOKEN_ROOM = {
    "pm": 1.30, "mp": 1.30, "times": 1.04, "TIMES": 1.04, "cdot": 1.02, "div": 1.04,
    "ast": 1.24, "star": 1.24, "circ": 1.30, "bullet": 1.24, "oplus": 0.97, "otimes": 0.97,
    "leq": 1.39, "LEQ": 1.39, "geq": 1.39, "GEQ": 1.39, "neq": 1.24, "NEQ": 1.24,
    "equiv": 1.24, "approx": 1.24, "sim": 1.24, "simeq": 1.24, "cong": 1.24, "propto": 0.97,
    "prop": 1.85, "ll": 0.56, "gg": 0.97, "in": 0.97, "notin": 1.24, "subset": 1.39,
    "subseteq": 1.39, "supset": 1.39, "supseteq": 1.39, "cup": 0.97, "cap": 0.97, "emptyset": 0.97,
    "FORALL": 0.97, "exists": 0.97, "neg": 0.63, "land": 0.97, "lor": 0.97, "infty": 0.97,
    "inf": 0.97, "infinity": 0.97, "partial": 0.49, "nabla": 0.97, "angle": 0.97, "triangle": 0.97,
    "TRIANGLE": 0.97, "therefore": 0.97, "THEREFORE": 0.97, "because": 0.97, "cdots": 1.39, "ldots": 1.39,
    "vdots": 1.39, "ddots": 1.39, "dots": 0.49, "rightarrow": 0.97, "leftarrow": 0.97, "leftrightarrow": 0.97,
    "Rightarrow": 0.97, "Leftarrow": 0.97, "mapsto": 0.97, "LRARROW": 0.97, "uparrow": 0.97, "downarrow": 0.97,
    "UPARROW": 0.97, "EXARROW": 0.49, "BOT": 0.97, "bot": 0.97, "parallel": 0.49, "PARALLEL": 0.49,
    "+-": 1.04, "-+": 1.24, "<=": 1.39, ">=": 1.39, "!=": 1.24, "==": 1.24,
    "->": 0.97, "<-": 0.97, "<->": 0.97, "=>": 2.00, "~=": 1.67, "~|~": 1.21,
    "+": 1.04, "-": 1.04, "=": 1.19, "<": 1.26, ">": 1.26, ":": 0.71,
    ",": 0.36, ";": 0.28, "!": 0.28, "/": 0.49, "|": 0.21, "LINE": 0.21,
    "VERT": 0.49, "vert": 0.21,
}
#: Signs that, with nothing before them, mark the sign of what follows.
_SIGNS = frozenset({"+", "-", "+-", "-+", "pm", "mp"})
#: Greek letters whose glyph is narrower or wider than the default for their case.
_GREEK_WIDTHS = {
    "alpha": 0.61, "beta": 0.55, "gamma": 0.49, "delta": 0.42, "epsilon": 0.40, "varepsilon": 0.48,
    "zeta": 0.42, "eta": 0.48, "theta": 0.48, "vartheta": 0.61, "iota": 0.33, "kappa": 0.54,
    "lambda": 0.54, "mu": 0.55, "nu": 0.49, "xi": 0.48, "omicron": 0.48, "pi": 0.55,
    "varpi": 0.82, "rho": 0.49, "varrho": 0.27, "sigma": 0.55, "varsigma": 0.40, "tau": 0.43,
    "upsilon": 0.54, "phi": 0.55, "varphi": 0.61, "chi": 0.60, "psi": 0.62, "omega": 0.61,
    "GAMMA": 0.64, "DELTA": 0.81, "THETA": 0.74, "LAMBDA": 0.74, "XI": 0.70, "PI": 0.83,
    "SIGMA": 0.76, "UPSILON": 0.60, "PHI": 0.62, "PSI": 0.63, "OMEGA": 0.75,
}
#: Keyword names (any case) drawn as one glyph of the given width.
_KEYWORD_GLYPHS = {
    "lbrace": _BRACE, "rbrace": _BRACE, "langle": _BRACKET, "rangle": _BRACKET, "lfloor": _BRACKET,
    "rfloor": _BRACKET, "lceil": _BRACKET, "rceil": _BRACKET, "prime": _PRIME, "deg": _DEGREE,
}
#: Keyword names whose case picks the glyph: ``LINE``/``vert`` draw |, ``VERT`` draws a double bar.
_CASED_KEYWORD_GLYPHS = {"LINE": _BAR, "vert": _BAR, "VERT": _DOUBLE_BAR}
_LIMIT_WORDS = frozenset({"lim", "Lim", "limsup", "liminf", "max", "min"})
#: ``lim`` and the wider ``Lim`` as Hangul 2024 saved them alone at 1100 (1950 and 2475; #957).
_LIMIT_WORD_WIDTHS = {"lim": 1.78, "Lim": 2.25}
_RELATIONS = frozenset({"=", "<", ">", "+", "-", "×", "÷"}) | frozenset(SYMBOL_OPERATORS)
#: Hancom symbol names (any case) drawn with operator spacing.
_SYMBOL_RELATIONS = frozenset({
    "sim", "simeq", "approx", "cong", "equiv", "in", "ni", "notin", "subset", "supset", "nsubset",
    "nsupset", "subseteq", "supseteq", "cup", "cap", "smallinter", "smallunion", "perp", "parallel",
    "propto", "prop", "le", "ge", "leq", "geq", "ne", "neq", "times", "div", "divide", "pm", "mp",
    "cdot", "circ", "bullet", "rarrow", "larrow", "lrarrow", "rightarrow", "leftarrow", "therefore",
    "because", "vee", "wedge", "oplus", "otimes", "ll", "gg", "lsub", "rsub",
})
#: Hancom symbol names (any case) drawn as one symbol.
_SYMBOL_ORDINARY = frozenset({
    "inf", "infinity", "angle", "triangle", "partial", "nabla", "hbar", "emptyset",
    "aleph", "forall", "exists", "neg", "cdots", "ldots", "vdots", "ddots", "dagger", "box", "diamond",
    "centigrade",
})


#: Desktop Hangul does not widen an equation in step with its base size: the width climbs in stairs
#: (a 1100 equation is 2% wider than a 1000 one, a 1150 one 13%). The glyph tables above are for 1100;
#: this is the widest ``needed width / (table width scaled to the size)`` seen at each measured size.
_SIZE_FACTORS = (
    (800, 1.05), (900, 1.06), (950, 1.03), (1000, 1.08), (1050, 1.05), (1100, 1.0), (1150, 1.09),
    (1200, 1.06), (1250, 1.04), (1300, 1.09), (1400, 1.04), (1500, 1.09), (1600, 1.11), (2000, 1.08),
)
_SIZE_FACTOR_OUTSIDE = 1.11


def _size_factor(base_unit: int) -> float:
    """How much wider than the 1100 tables say an equation at *base_unit* has to be."""
    if base_unit < _SIZE_FACTORS[0][0] or base_unit > _SIZE_FACTORS[-1][0]:
        return _SIZE_FACTOR_OUTSIDE
    for (low, low_factor), (high, high_factor) in zip(_SIZE_FACTORS, _SIZE_FACTORS[1:]):
        if low <= base_unit <= high:
            if base_unit in (low, high):
                return low_factor if base_unit == low else high_factor
            # Between two measured sizes the stairs are unknown: take the wider neighbour.
            return max(low_factor, high_factor)
    return _SIZE_FACTOR_OUTSIDE


class EquationSize(NamedTuple):
    """An equation box in HWPUNIT and its ``baseLine`` (percent of the height).

    :attr:`fallback` is ``None`` when the box was measured from the script's structure; otherwise the
    measurer could not follow the script and the box is an estimate from its visible length, one line
    high (#830): ``"too-long"`` (longer than ``MAX_SOURCE_LENGTH``), ``"too-deep"`` (groups nested deeper
    than ``MAX_GROUP_DEPTH``) or ``"unreadable"``. The tuple itself is the same three numbers either way.
    """

    width: int
    height: int
    base_line: int

    @property
    def fallback(self) -> str | None:
        """Why the box is an estimate from the script's length, or ``None`` when it was measured."""

        return None

    @property
    def estimated(self) -> bool:
        """True when the box is an estimate from the script's length (:attr:`fallback`)."""

        return self.fallback is not None


class _FallbackEquationSize(EquationSize):
    """An :class:`EquationSize` estimated from the script's length; reads and compares as one."""

    __slots__ = ()
    _reason: str = "unreadable"

    @property
    def fallback(self) -> str | None:
        return self._reason

    def __repr__(self) -> str:
        return "EquationSize" + super().__repr__()[len(type(self).__name__):]

    def __reduce__(self) -> tuple[object, ...]:  # a copy or a pickle keeps the reason (#944)
        return (type(self), tuple(self))


class _TooLongEquationSize(_FallbackEquationSize):
    __slots__ = ()
    _reason = "too-long"


class _TooDeepEquationSize(_FallbackEquationSize):
    __slots__ = ()
    _reason = "too-deep"


@dataclass
class _Box:
    width: float
    ascent: float
    descent: float

    @property
    def height(self) -> float:
        return self.ascent + self.descent

    def scaled(self, factor: float) -> "_Box":
        return _Box(self.width * factor, self.ascent * factor, self.descent * factor)


def _row(boxes: list[_Box]) -> _Box:
    row = _Box(0.0, _ASCENT, _DESCENT)
    for box in boxes:
        row = _Box(row.width + box.width, max(row.ascent, box.ascent), max(row.descent, box.descent))
    return row


def _stack(lines: list[_Box], gap: float) -> _Box:
    height = sum(line.height for line in lines) + gap * (len(lines) - 1)
    return _Box(max(line.width for line in lines), lines[0].ascent, height - lines[0].ascent)


def _fraction(numerator: _Box, denominator: _Box, gap: float = _FRACTION_GAP) -> _Box:
    return _Box(
        max(numerator.width, denominator.width) + 2 * _FRACTION_PAD,
        numerator.height + gap / 2 + _FRACTION_AXIS,
        denominator.height + gap / 2 - _FRACTION_AXIS,
    )


def _grid(rows: list[list[_Box]]) -> _Box:
    """Rows of cells in columns, centred on the fraction axis."""
    if not rows:
        return _row([])
    columns = max(len(row) for row in rows)
    widths = [max((row[c].width for row in rows if c < len(row)), default=0.0) for c in range(columns)]
    height = sum(max(cell.height for cell in row) for row in rows) + _ROW_GAP * (len(rows) - 1)
    return _Box(sum(widths) + _COLUMN_GAP * (columns - 1), height / 2 + _FRACTION_AXIS, height / 2 - _FRACTION_AXIS)


def _binomial(top: _Box, bottom: _Box) -> _Box:
    """``{n} choose {r}`` and ``binom {n} {r}``: Hancom draws them as ``pmatrix {n # r}``."""
    box = _grid([[top], [bottom]])
    return _Box(box.width + 2 * _STRETCHED["("], box.ascent, box.descent)


def _script(box: _Box) -> _Box:
    """*box* set as a script or an integral's limit.

    Hancom draws a script's glyphs ``_SCRIPT_WIDTH`` as wide as at full size;
    the height keeps ``_SCRIPT_SCALE``, which the raise and drop are set for.
    """
    return _Box(box.width * _SCRIPT_WIDTH, box.ascent * _SCRIPT_SCALE, box.descent * _SCRIPT_SCALE)


def _limit(box: _Box) -> _Box:
    """*box* set as the limit under ``lim`` or on a big operator."""
    return _Box(box.width * _LIMIT_WIDTH, box.ascent * _LIMIT_SCALE, box.descent * _LIMIT_SCALE)


def _char_width(ch: str, upright: bool = False) -> float:
    if "가" <= ch <= "힣":
        return _HANGUL
    if ch.isdigit():
        return _DIGIT
    if ch == " ":
        return _SPACE
    if ch == "%":
        return _PERCENT
    if not ch.isalnum():
        return _TOKEN_ROOM.get(ch, 0.3) if ch in ",.;:!'/|" else 0.6
    if upright:
        return _UPRIGHT_WIDTHS.get(ch, _UPRIGHT_UPPER if ch.isupper() else _UPRIGHT_LOWER)
    return _LETTER_WIDTHS.get(ch, _UPPER if ch.isupper() else _LOWER)


def _upright_word(word: str) -> float:
    return sum(_char_width(ch, upright=True) for ch in word)


def _limit_word(word: str) -> float:
    """The room of a limit word with the space after it."""
    return _LIMIT_WORD_WIDTHS.get(word) or _upright_word(word) + _LIMIT_WORD_PAD


def _is_operator(token: str) -> bool:
    return token in OPERATORS or token in _RELATIONS or token.lower() in _SYMBOL_RELATIONS


def _token_width(token: str, upright: bool = False, sign: bool = False, alone: bool = False) -> float:
    lower = token.lower()
    if token.startswith('"'):
        return sum(_char_width(ch, upright) for ch in token.strip('"'))
    if alone and token in _ALONE:
        return _ALONE[token]
    if alone and token in _TOKEN_ROOM and _is_operator(token) and token not in _SIGNS:
        return max(_TOKEN_ROOM[token] - _ALONE_TRIM, 0.3)
    if token in _TOKEN_ROOM:
        # A sign with nothing before it to operate on keeps only the space after it.
        return _TOKEN_ROOM[token] - (_OPERATOR_SPACE if sign and token in _SIGNS else 0.0)
    if token in GREEK:
        return _GREEK_WIDTHS.get(token, _GREEK_UPPER if token.isupper() else _GREEK)
    if token in _CASED_KEYWORD_GLYPHS:
        return _CASED_KEYWORD_GLYPHS[token]
    if lower in _KEYWORD_GLYPHS:
        return _KEYWORD_GLYPHS[lower]
    if _is_operator(token):
        glyph = _OPERATOR_GLYPHS.get(token, _OPERATOR_GLYPH)
        # A sign with nothing before it to operate on keeps only the space after it.
        return glyph + (1 if sign else 2) * _OPERATOR_SPACE
    if lower in _SYMBOL_ORDINARY:
        return _SYMBOL
    if token.replace(".", "").isdigit():
        return sum(_DIGIT if ch.isdigit() else _PUNCT for ch in token)
    if token.isalpha():
        return sum(_char_width(ch, upright) for ch in token)
    if token in ("(", ")"):
        return _BRACKET
    if token in ("[", "]"):
        return _SQUARE_BRACKET
    if token == "|":
        return _BAR
    if token == "'":
        return _PRIME
    if token == ",":
        return _PUNCT + _COMMA_SPACE
    if token in (".", ";", ":", "!"):
        return _PUNCT
    if token == "%":
        return _PERCENT
    return _OTHER


def _follows_operand(token: str, operand: bool) -> bool:
    """Whether a sign after *token* has an operand before it (*operand*: before *token*)."""
    if token in _FONT_SWITCHES:
        return operand
    if token == "`":
        # A space, like ``~``, though it is listed with the operators: Hancom sets the - after either one
        # as a binary operator and leaves the call gap before a ( after either one (#937).
        return True
    return not (_is_operator(token) or token in ("(", "[", ","))


def _stretched(token: str | None) -> float:
    """The width of a delimiter that ``LEFT``/``RIGHT`` stretch."""
    if token is None:
        return 0.0
    name = token if token == "VERT" else token.lower()
    return _STRETCHED.get(_STRETCHED_NAMES.get(name, token), _BRACKET)


class _Measurer:
    """Recursive descent over EqEdit tokens, mirroring the LaTeX converter's grammar."""

    def __init__(self, tokens: list[str]) -> None:
        self._tokens = tokens
        self._pos = 0
        self.too_deep = False
        self._upright = False  # after ``rm``, until ``it`` -- braces do not end it
        self._last = ""  # the token before the one being read, for spacing that depends on it
        self._alone = False  # the token being read has nothing before it and nothing after it
        self._empty_base = False

    def _peek(self) -> str | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _next(self) -> str | None:
        token = self._peek()
        if token is not None:
            self._pos += 1
        return token

    def sequence(self, depth: int, stop: str | None = None) -> _Box:
        if depth > MAX_GROUP_DEPTH:
            self.too_deep = True
            raise EquationConversionError("equation nesting depth exceeded")
        lines: list[_Box] = []
        items: list[_Box] = []
        operand = False  # whether a sign here has something before it to operate on
        while True:
            token = self._peek()
            if token is None or token == stop or (stop == "RIGHT" and token in ("RIGHT", "right")):
                break
            self._next()
            if token == "#":
                lines.append(_row(items))
                items, operand = [], False
            elif token == "&":
                operand = False
            elif not self._infix(token, items, depth):
                if token == "(" and operand:
                    items.append(_Box(_CALL_GAP, 0.0, 0.0))
                elif operand and token in FUNCTIONS:
                    items.append(_Box(_BEFORE_FUNCTION, 0.0, 0.0))
                self._alone = not items and self._peek() in (None, "}", stop)
                items.append(self._dispatch(token, depth, sign=not operand and token in _SIGNS))
                self._alone = False
                operand = _follows_operand(token, operand)
            if token not in ("^", "_"):
                self._last = token
        if not lines:
            return _row(items)
        return _stack([*lines, _row(items)], _LINE_GAP)

    def _infix(self, token: str, items: list[_Box], depth: int) -> bool:
        """Apply a script or a two-part stack to the item before it; False if *token* is neither."""
        if token in ("^", "_"):
            items.append(self._scripts(items.pop() if items else _Box(0.0, 0.0, 0.0), token, depth + 1))
        elif token in LEFT_SCRIPTS:
            # ``C LSUB {3}``: a script set before the atom takes the same room as one after it.
            items.append(self._scripts(items.pop() if items else _Box(0.0, 0.0, 0.0), LEFT_SCRIPTS[token], depth + 1))
        elif token == "over" or token.lower() == "atop":
            numerator = items.pop() if items else _row([])
            items.append(_fraction(numerator, self._operand(depth + 1), _FRACTION_GAP if token == "over" else _ATOP_GAP))
        elif token.lower() == "choose":
            top = items.pop() if items else _row([])
            items.append(_binomial(top, self._operand(depth + 1)))
        else:
            return False
        return True

    def _operand(self, depth: int) -> _Box:
        """The denominator of ``over`` with the scripts after it (``a over b^2`` is a/b²)."""
        box = self._atom(depth)
        while self._peek() in ("^", "_"):
            box = self._scripts(box, self._next() or "^", depth + 1)
        return box

    def _atom(self, depth: int) -> _Box:
        if depth > MAX_GROUP_DEPTH:
            self.too_deep = True
            raise EquationConversionError("equation nesting depth exceeded")
        # A font switch is not the atom: ``x^rmA`` scripts the ``A`` as the converter
        # reads it, so the switch applies and the next token is measured instead.
        token = self._next()
        while token in _FONT_SWITCHES:
            self._symbol(token)
            if self._peek() is None or self._peek() in _ATOM_END:
                return _Box(0.0, 0.0, 0.0)
            token = self._next()
        return _Box(0.0, 0.0, 0.0) if token is None else self._dispatch(token, depth)

    def _group(self, depth: int) -> _Box:
        if depth + 1 > MAX_GROUP_DEPTH:
            self.too_deep = True
            raise EquationConversionError("equation nesting depth exceeded")
        inner = self.sequence(depth + 1, stop="}")  # ``rm`` inside carries past the ``}`` (#944)
        if self._peek() == "}":
            self._next()
        return inner

    def _script_extra(self) -> float:
        """Room a script needs beyond its glyphs, from the base before it and its own first glyph."""
        extra = 0.0
        last = self._last.strip('"')
        if last[-1:].isupper() and last.isalpha() and not self._upright:
            extra += _CAPITAL_BASE_SCRIPT
        elif self._last in ("}", "") and self._empty_base:
            extra += _EMPTY_BASE
        first = self._peek()
        if first == "{" and self._pos + 1 < len(self._tokens):
            first = self._tokens[self._pos + 1]
        if first and first[:1].isupper() and first.isalpha() and first not in GREEK:
            extra += _CAPITAL_SCRIPT
        return extra

    def _scripts(self, base: _Box, operator: str, depth: int) -> _Box:
        self._empty_base = base.width == 0.0
        extra = self._script_extra()
        scripts = {operator: _script(self._atom(depth))}
        following = self._peek()
        if following in ("^", "_") and following != operator:
            self._next()
            scripts[following] = _script(self._atom(depth))
        upper, lower = scripts.get("^"), scripts.get("_")
        if self._peek() not in (None, "}", "&", "#", "RIGHT", "right", ")", "]", "over", "atop", "choose"):
            extra += _AFTER_SCRIPT
        width = base.width + extra + max(upper.width if upper else 0.0, lower.width if lower else 0.0)
        # Scripts sit against the base's own top and bottom, so a base taller than a
        # line (a LEFT/RIGHT group, a fraction) carries its scripts out with it.
        top, bottom = max(base.ascent - _ASCENT, 0.0), max(base.descent - _DESCENT, 0.0)
        ascent = max(base.ascent, top + _SCRIPT_RAISE + upper.height) if upper else base.ascent
        descent = max(base.descent, bottom + _SUBSCRIPT_DROP + lower.height) if lower else base.descent
        return _Box(width, ascent, descent)

    def _dispatch(self, token: str, depth: int, sign: bool = False) -> _Box:
        if depth > MAX_GROUP_DEPTH:
            self.too_deep = True
            raise EquationConversionError("equation nesting depth exceeded")
        if token == "{":
            return self._group(depth)
        if token in ("sqrt", "root"):
            return self._root(token, depth + 1)
        if token in ACCENTS:
            inner = self._atom(depth + 1)
            return _Box(inner.width + _ACCENT_PAD, inner.ascent + _ACCENT_TOP, inner.descent)
        if token.lower() == "binom":
            top = self._atom(depth + 1)
            return _binomial(top, self._atom(depth + 1))
        if token in _MATRICES:
            box = self._matrix(depth + 1)
            delimiter, count = _MATRIX_DELIMITERS.get(token, ("", 0))
            return _Box(box.width + count * _STRETCHED.get(delimiter, _BRACKET), box.ascent, box.descent)
        if token in ("LEFT", "left"):
            return self._delimited(depth + 1)
        if token in ("RIGHT", "right"):
            return _Box(_stretched(self._next()), _ASCENT, _DESCENT)
        if token in _INTEGRALS:
            return self._integral(token, depth + 1)
        if token in _LIMIT_WORDS and self._peek() in ("_", "from"):
            return self._limit(token, depth + 1)
        if token in BIG_OPERATORS and token not in _LIMIT_WORDS and token not in ("iint", "iiint"):
            return self._big_operator(depth + 1)
        return self._symbol(token, sign)

    def _symbol(self, token: str, sign: bool = False) -> _Box:
        if token in _LIMIT_WORDS:
            return _Box(_limit_word(token), _ASCENT, _DESCENT)
        if token in FUNCTIONS:
            return _Box(_upright_word(token) + _FUNCTION_PAD, _ASCENT, _DESCENT)
        if token in _FONT_SWITCHES or token in ("of", "&"):
            if token.lower() in ("rm", "it"):
                self._upright = token.lower() == "rm"
            return _Box(0.0, 0.0, 0.0)
        if token == "~":
            return _Box(_SPACE, 0.0, 0.0)
        if token == "`":
            return _Box(_THIN_SPACE, 0.0, 0.0)
        alone = self._alone
        self._alone = False
        return _Box(_token_width(token, self._upright, sign, alone), _ASCENT, _DESCENT)

    def _root(self, token: str, depth: int) -> _Box:
        index = _Box(0.0, 0.0, 0.0)
        inner = self._atom(depth)
        if token == "root" and self._peek() == "of":
            # ``root {n} of {x}``; without ``of`` Hancom draws a square root (``root3`` is √3).
            self._next()
            index, inner = inner, self._atom(depth)
        overhang = max(0.0, _script(index).width - _ROOT_INDEX_ROOM)
        return _Box(inner.width + _ROOT_SIGN + overhang, inner.ascent + _ROOT_TOP, inner.descent)

    def _delimited(self, depth: int) -> _Box:
        """``LEFT``/``RIGHT`` delimiters grow with the body but add no height of their own."""
        opening = _stretched(self._next())
        body = self.sequence(depth, stop="RIGHT")
        closing = 0.0
        if self._peek() in ("RIGHT", "right"):
            self._next()
            closing = _stretched(self._next())
        return _Box(body.width + opening + closing, body.ascent, body.descent)

    def _integral(self, token: str, depth: int) -> _Box:
        """Hancom draws an integral tall, with its limits at the sign's corners."""
        width = _INTEGRAL_SIGN * _INTEGRALS[token]
        ascent, descent = _INTEGRAL_HEIGHT * 0.6, _INTEGRAL_HEIGHT * 0.4
        limit_width = 0.0
        while self._peek() in ("_", "^", "from", "to"):
            upper = self._next() in ("^", "to")
            limit = _script(self._atom(depth))
            limit_width = max(limit_width, limit.width)
            if upper:
                ascent += _INTEGRAL_LIMIT_EXTRA
            else:
                descent += _INTEGRAL_LIMIT_EXTRA
        return _Box(width + limit_width + _INTEGRAL_SPACE, ascent, descent)

    def _limit(self, token: str, depth: int) -> _Box:
        self._next()  # _ or from
        limit = _limit(self._atom(depth))
        return _Box(max(_limit_word(token), limit.width), _ASCENT, _DESCENT + limit.height + _LIMIT_GAP)

    def _big_operator(self, depth: int) -> _Box:
        box = _Box(_BIG_OPERATOR, _BIG_OPERATOR_HEIGHT * 0.6, _BIG_OPERATOR_HEIGHT * 0.4)
        limits: list[_Box] = []
        while self._peek() in ("_", "^", "from", "to"):
            self._next()
            limits.append(_limit(self._atom(depth)))
        if not limits:
            return box
        extra = sum(limit.height for limit in limits) / 2
        return _Box(max([box.width] + [limit.width for limit in limits]), box.ascent + extra, box.descent + extra)

    def _matrix(self, depth: int) -> _Box:
        if self._peek() != "{":
            return _Box(_LOWER * 6, _ASCENT, _DESCENT)
        self._next()
        rows: list[list[_Box]] = [[]]
        while self._peek() not in (None, "}"):
            rows[-1].append(self._cell(depth))
            if self._peek() == "#":
                self._next()
                rows.append([])
            elif self._peek() == "&":
                self._next()
        if self._peek() == "}":
            self._next()
        return _grid([row for row in rows if row])

    def _cell(self, depth: int) -> _Box:
        items: list[_Box] = []
        operand = False
        while self._peek() not in (None, "}", "&", "#"):
            token = self._next() or ""
            if not self._infix(token, items, depth + 1):
                if token == "(" and operand:
                    items.append(_Box(_CALL_GAP, 0.0, 0.0))
                elif operand and token in FUNCTIONS:
                    items.append(_Box(_BEFORE_FUNCTION, 0.0, 0.0))
                items.append(self._dispatch(token, depth + 1, sign=not operand and token in _SIGNS))
                operand = _follows_operand(token, operand)
            if token not in ("^", "_"):
                self._last = token
        return _row(items)








# ---- The box Hangul 2024 itself saves ------------------------------------------------------------------------------
# The width of the box Hangul 2024 itself saves for an equation (``<hp:sz width>``).
#
# Hangul does not size an equation's box from the ink: it adds up a fixed advance for each glyph and a few
# gaps. The code below adds the same numbers up, so the box it gives is the one Hangul would have saved.
#
# Everything here was read off what Hangul 2024 (13.0.0.653, Windows) saved: 1,805 scripts in each of the two
# equation fonts (``HancomEQN``, ``HYhwpEQ``) at ``baseUnit`` 1000, 1100 and 1200, and every glyph alone at the
# sizes scripts are drawn at (``_SAVED_WIDTHS`` below). No font file is read. Where to look was suggested by two
# open-source projects that had measured Hangul before -- rhwp (https://github.com/edwardkim/rhwp, MIT,
# Copyright (c) 2025-2026 Edward Kim, commit c200afa5) and kordoc-equation (MIT) -- and each rule taken from
# them is marked ``[rhwp]`` or ``[kordoc]`` below; the values are the ones measured here. See ``NOTICE``.
#
# The rules, with ``bu`` the base size in HWPUNIT:
#
# * A glyph has one advance per font and size, a whole number of pixels of 75 HWPUNIT ``[rhwp]``. A script is
#   drawn at 0.68 of the size of what it is attached to ``[rhwp]``.
# * A binary operator (``+ - times``) has 0.14 ``bu`` on each side and a relation (``= < >``) 0.21 ``[rhwp]``
#   ``[kordoc]``, but only towards an operand: none at the start or end of a row, after an opening bracket,
#   after a comma or next to another operator ``[rhwp]``. After a fraction, a ``LEFT``...``RIGHT`` group
#   ``[kordoc]``, a root or a bar over something, the side towards it is 0; after something with a script it
#   is 0.2 ``bu`` (binary) or 0.3 ``bu`` (relation) ``[rhwp]``.
# * A letter, digit, prime or function name and the bracket after it, and a letter, digit or prime and the
#   closing bracket after it, stand 0.07 ``bu`` apart ``[kordoc]`` (0.1 ``bu`` after something with a script);
#   so do a comma and what follows it.
# * ````` is ``bu`` / 8 and ``~`` is ``bu`` / 2 ``[rhwp]``. A function name after a letter or another function
#   name stands ``bu`` / 8 from it.
# * A fraction is as wide as the wider of its two parts and 0.5 ``bu`` ``[rhwp]`` ``[kordoc]``, and never
#   narrower than ``bu``.
# * A function name is its upright letters with no room added ``[rhwp]``. ``Exp``, ``EXP`` and ``Ln`` are the
#   function too, drawn upright as spelled; letters set apart that start with a function name are read as it
#   (``s i n x``), and a run that does not start with one is its letters (``x s i n x``).
# * A font switch (``rm``, ``it``) stands between its neighbours as an empty item: the gap between a letter and
#   a bracket and the room before an operator go.
# * Quoted text is its characters, drawn as they would be outside the quotes.
#
# How high a box is (measured here, issue 973), each part as what it reaches above and below the baseline:
#
# * A glyph's box is its size to the whole pixel (975, 1125 and 1200 at 1000, 1100 and 1200), centred on a
#   glyph that is 0.855 of the size above the baseline. A space or a font switch has a box of the size itself.
# * A superscript's baseline is 0.605 of the script's size below the top of its base, and its bottom is never
#   below the middle of the base; a subscript's baseline is 0.155 of its size below the bottom of the base and
#   its top never above the middle. A script with such a script of its own stands further out, by the size
#   of the smallest script of the tower (three deep, issue 1014); with both scripts the superscript decides
#   for the two (see ``_script_box``).
# * A fraction's rule is 0.361 of the size above the baseline, with 0.15 of the size between it and each part.
# * A root sign reaches 0.15 of the size above what it covers; a bar, arrow, hat or dot adds a fifth of a line
#   above (``underline`` below), an arc a little below as well.
# * ``lim``, ``sum``, ``prod`` and the integral signs have boxes of their own (``_TALL_SIGNS``, and
#   ``_SCRIPT_SUMS`` for ``sum``/``prod`` in an integral's limit). Limits stand whole over and under ``sum``
#   and ``lim`` and half out of an integral sign.
# * ``LEFT``...``RIGHT`` is as high as what it holds.
#
# Left to the estimate: an empty base (``{} ^{2}``), ``x ^{2} ^{3}``, a script on ``liminf``, the tall signs
# inside a script (other than ``sum``/``prod`` in an integral's limit), and the signs HYhwpEQ borrows
# (``_BORROWED_SIGNS``).
#
# ``_stored_width`` returns ``None`` for whatever was not checked against Hangul -- another size or font,
# matrices, ``cases``, line breaks, a root with an index longer than one digit, a ``LEFT`` without its
# ``RIGHT``, a stretched brace around a fraction, a prime right before a function name, ``bold``, ``sup`` and
# ``sub``, a fourth level of scripts, a capital with a superscript or a bracket's gap three scripts in, and
# keyword names that were not measured -- and the caller keeps its own estimate for those.
#
# The table: widths Hangul 2024 saved for one glyph or sign alone in an equation, by font and size.
# Generated from measurements, not written by hand: each script below was put alone in an equation through
# Hangul 2024's (13.0.0.653, Windows) automation interface at the given ``baseUnit`` and font, the document saved
# as HWPX, and the ``width`` of the equation's ``<hp:sz>`` read back (2026-12-09). No font file was read.
#
# A size that is not a base size is what a script (0.68 of the base size) or a script of a script is drawn at:
# 680, 748 and 816 for the first level at 1000, 1100 and 1200, and 462, 509 and 555 for the second.
#
# Base sizes 800 and 900 (with 544 and 612, 370 and 416 for their scripts) were measured the same way on
# 2026-12-11, for issue 973: they are what documents use besides 1000 to 1200. At those script sizes the last
# keys were measured too.
#
# Base sizes 700 and 1600 (with 476 and 1088, 324 and 740 for their scripts), and the third level of every
# base size (220, 252, 283, 314, 346, 377, 503), were measured the same way on 2026-12-18, for issues 1014
# and 973 (tests/data/equation_hancom_2024_issue_1014_973.json). ``int_lower_at`` there is ``int`` less 0.55
# of the size, as in every row measured before.
#
# ``_SAVED_KEYS`` names the columns; a key is the script that was measured (``rm a`` is an upright ``a``), except
# the last ones, which are differences of two measurements: ``sqrt_sign`` (``sqrt {x}`` less ``x``),
# ``left_open`` and ``right_close`` (what ``left ( x right .`` and ``left . x right )`` add to ``x``),
# ``left_bar`` and ``lbrace`` (half of what ``left | x right |`` and ``left lbrace x right rbrace`` add),
# ``accent_min`` (``hat {a}``), ``int_lower_at`` (where an integral's lower limit starts), ``Lim``, ``oint``
# and ``dint`` (``Lim x`` and so on less ``x``). -1 marks a size the value was not measured at.

_SAVED_KEYS: tuple[str, ...] = (
    'a', 'rm a', 'b', 'rm b', 'c', 'rm c', 'd', 'rm d', 'e', 'rm e', 'f', 'rm f', 'g', 'rm g', 'h', 'rm h', 'i',
    'rm i', 'j', 'rm j', 'k', 'rm k', 'l', 'rm l', 'm', 'rm m', 'n', 'rm n', 'o', 'rm o', 'p', 'rm p', 'q', 'rm q',
    'r', 'rm r', 's', 'rm s', 't', 'rm t', 'u', 'rm u', 'v', 'rm v', 'w', 'rm w', 'x', 'rm x', 'y', 'rm y', 'z',
    'rm z', 'A', 'rm A', 'B', 'rm B', 'C', 'rm C', 'D', 'rm D', 'E', 'rm E', 'F', 'rm F', 'G', 'rm G', 'H', 'rm H',
    'I', 'rm I', 'J', 'rm J', 'K', 'rm K', 'L', 'rm L', 'M', 'rm M', 'N', 'rm N', 'O', 'rm O', 'P', 'rm P', 'Q',
    'rm Q', 'R', 'rm R', 'S', 'rm S', 'T', 'rm T', 'U', 'rm U', 'V', 'rm V', 'W', 'rm W', 'X', 'rm X', 'Y', 'rm Y',
    'Z', 'rm Z', '0', 'rm 0', '1', 'rm 1', '2', 'rm 2', '3', 'rm 3', '4', 'rm 4', '5', 'rm 5', '6', 'rm 6', '7',
    'rm 7', '8', 'rm 8', '9', 'rm 9', 'alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'eta', 'theta', 'iota',
    'kappa', 'lambda', 'mu', 'nu', 'xi', 'omicron', 'pi', 'rho', 'sigma', 'tau', 'upsilon', 'phi', 'chi', 'psi',
    'omega', 'ALPHA', 'BETA', 'GAMMA', 'DELTA', 'EPSILON', 'ZETA', 'ETA', 'THETA', 'IOTA', 'KAPPA', 'LAMBDA', 'MU',
    'NU', 'XI', 'OMICRON', 'PI', 'RHO', 'SIGMA', 'TAU', 'UPSILON', 'PHI', 'CHI', 'PSI', 'OMEGA', 'varepsilon',
    'vartheta', 'varphi', '!=', '+', '+-', '-', '-+', '->', ':', '<', '<<', '<=', '=', '==', '>', '>=', '>>', 'DEG',
    'GEQ', 'LARROW', 'LEQ', 'LRARROW', 'RARROW', 'angle', 'approx', 'ast', 'because', 'bot', 'bullet', 'cap', 'cdot',
    'cdots', 'circ', 'cong', 'cup', 'dagger', 'ddots', 'div', 'downarrow', 'ell', 'emptyset', 'equiv', 'exists',
    'geq', 'hbar', 'in', 'inf', 'infty', 'larrow', 'ldots', 'leq', 'lrarrow', 'nabla', 'neq', 'ni', 'notin', 'oplus',
    'otimes', 'parallel', 'partial', 'propto', 'rarrow', 'sim', 'simeq', 'star', 'subset', 'subseteq', 'supset',
    'supseteq', 'therefore', 'times', 'triangle', 'uparrow', 'vdots', '(', ')', '[', ']', '|', "'", ',', '.', ';',
    '!', '/', '%', '?', 'lbrace', 'rbrace', 'lim', 'Lim', 'sum', 'prod', 'int', 'sqrt_sign', 'left_bar', 'left_open',
    'right_close', 'accent_min', 'int_lower_at', 'oint', 'dint',
)

#: (font, size) -> widths in HWPUNIT, in the order of ``_SAVED_KEYS``.
_SAVED_WIDTHS: dict[tuple[str, int], tuple[int, ...]] = {
    ('HancomEQN', 1000): (
        525, 525, 450, 600, 450, 525, 600, 600, 450, 525, 600, 450, 450, 600, 525, 600, 375, 300, 450, 225, 525, 600,
        300, 300, 825, 900, 600, 600, 450, 525, 525, 600, 450, 600, 450, 450, 450, 450, 375, 375, 600, 600, 450, 600,
        750, 825, 600, 675, 525, 600, 450, 525, 825, 825, 750, 750, 675, 675, 750, 750, 675, 750, 675, 675, 750, 750,
        825, 825, 375, 375, 450, 450, 825, 825, 675, 675, 975, 975, 825, 825, 750, 750, 675, 675, 750, 750, 750, 750,
        600, 600, 825, 825, 750, 825, 825, 825, 1050, 1050, 750, 825, 750, 825, 600, 675, 525, 525, 525, 525, 525, 525,
        525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 600, 600, 525, 450, 450, 450, 525, 525,
        300, 600, 525, 600, 525, 525, 450, 600, 525, 525, 450, 450, 600, 600, 675, 675, 900, 825, 675, 750, -1, -1, -1,
        750, -1, -1, 825, -1, -1, 750, -1, 825, -1, 825, -1, 600, 675, -1, 675, 750, 525, 675, 600, 1050, 825, 825, 825,
        1050, 1050, 300, 900, -1, 1050, 825, 1050, 900, 1050, -1, 825, -1, 1050, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 525, 1050, 825, 1050, 450, 1050, 1050, 1050, 1050, 600,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 525, 525, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 825, 1050, 1050, 1050, 375, 375, 300, 300, 225, 300, 300, 300, 300, 300, 525,
        825, 525, 600, 600, 1800, 2250, 1275, 1350, 1110, 845, 525, 375, 375, 600, 560, 1110, 1560,
    ),
    ('HancomEQN', 680): (
        375, 375, 300, 450, 300, 375, 450, 450, 300, 375, 375, 300, 300, 375, 375, 450, 225, 225, 300, 150, 375, 450,
        225, 225, 600, 675, 450, 450, 300, 375, 375, 450, 300, 450, 375, 375, 300, 300, 225, 300, 375, 450, 300, 450,
        525, 600, 450, 450, 375, 450, 300, 375, 600, 600, 525, 525, 450, 525, 525, 525, 525, 525, 525, 525, 525, 525,
        600, 600, 225, 225, 300, 300, 600, 600, 450, 525, 675, 750, 600, 600, 525, 525, 450, 450, 525, 525, 525, 525,
        450, 450, 600, 600, 525, 600, 600, 600, 750, 750, 525, 600, 525, 600, 450, 450, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 375, 300, 300, 300, 375, 375,
        225, 375, 375, 450, 375, 375, 300, 450, 375, 375, 300, 375, 450, 450, 525, 450, 600, 600, 450, 525, 525, 525,
        600, 525, 300, 600, 600, 675, 600, 525, 525, 600, 450, 600, 450, 450, 525, 600, 450, 525, 375, 450, 450, 750,
        600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 375, 750, 600, 750, 375, 750, 750, 750, 750, 375, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 600, 750, 750, 750, 300, 300, 225, 225, 150, 225, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1125, 1425,
        900, 900, 791, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HancomEQN', 462): (
        225, 225, 225, 225, 150, 225, 225, 225, 150, 225, 225, 150, 225, 225, 225, 300, 150, 150, 150, 75, 225, 300, 150,
        150, 375, 375, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 150, 150, 225, 225, 225, 225, 300,
        375, 225, 300, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 300, 375, 300, 300, 300, 300, 300, 300, 375,
        375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 225,
        300, 375, 375, 300, 375, 375, 375, 450, 450, 300, 375, 300, 375, 225, 300, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 375, 375, 300, 300, 300, 300, 375,
        300, 225, 375, 375, 375, 375, 300, 300, 375, 300, 375, 300, 225, 300, 375, 300, 300, 225, 300, 300, 450, 375,
        375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450, 450, 375, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 450, 375, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        375, 450, 450, 450, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675,
        675, 478, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HancomEQN', 1100): (
        525, 525, 450, 600, 450, 525, 600, 600, 450, 525, 600, 450, 450, 600, 525, 600, 375, 300, 450, 225, 525, 600,
        300, 300, 825, 900, 600, 600, 450, 525, 525, 600, 450, 600, 450, 450, 450, 450, 375, 375, 600, 600, 450, 600,
        750, 825, 600, 675, 525, 600, 450, 525, 825, 825, 750, 750, 675, 675, 750, 750, 675, 750, 675, 675, 750, 750,
        825, 825, 375, 375, 450, 450, 825, 825, 675, 675, 975, 975, 825, 825, 750, 750, 675, 675, 750, 750, 750, 750,
        600, 600, 825, 825, 750, 825, 825, 825, 1050, 1050, 750, 825, 750, 825, 600, 675, 525, 525, 525, 525, 525, 525,
        525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 600, 600, 525, 450, 450, 450, 525, 525,
        300, 600, 525, 600, 525, 525, 450, 600, 525, 525, 450, 450, 600, 600, 675, 675, 900, 825, 675, 750, -1, -1, -1,
        750, -1, -1, 825, -1, -1, 750, -1, 825, -1, 825, -1, 600, 675, -1, 675, 750, 525, 675, 600, 1050, 825, 825, 825,
        1050, 1050, 300, 900, -1, 1050, 825, 1050, 900, 1050, -1, 825, -1, 1050, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 525, 1050, 825, 1050, 450, 1050, 1050, 1050, 1050, 600,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 525, 525, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 825, 1050, 1050, 1050, 375, 375, 300, 300, 225, 300, 300, 300, 300, 300, 525,
        825, 525, 600, 600, 1950, 2475, 1425, 1500, 1266, 862, 525, 375, 375, 600, 661, 1266, 1791,
    ),
    ('HancomEQN', 748): (
        375, 375, 300, 450, 300, 375, 450, 450, 300, 375, 375, 300, 300, 525, 375, 450, 225, 225, 300, 225, 375, 450,
        225, 225, 600, 675, 450, 450, 300, 375, 375, 450, 300, 450, 375, 375, 300, 300, 225, 300, 375, 450, 300, 450,
        525, 600, 450, 450, 375, 450, 300, 375, 600, 600, 525, 525, 450, 525, 525, 525, 525, 525, 525, 525, 525, 525,
        600, 600, 225, 225, 300, 300, 600, 600, 450, 525, 675, 675, 600, 600, 525, 525, 450, 450, 525, 525, 525, 525,
        450, 450, 600, 600, 525, 600, 600, 600, 750, 750, 525, 600, 525, 600, 450, 450, 375, 375, 375, 375, 450, 450,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 375, 300, 300, 300, 375, 375,
        225, 375, 375, 450, 375, 375, 300, 450, 375, 375, 300, 375, 450, 450, 525, 450, 600, 600, 450, 525, 525, 525,
        600, 525, 300, 600, 600, 675, 600, 525, 525, 600, 450, 600, 450, 450, 525, 600, 450, 525, 375, 525, 450, 750,
        600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 675, 750, 750, 750, 375, 750, 600, 750, 375, 750, 750, 750, 750, 375, 750, 750,
        750, 750, 675, 750, 750, 750, 750, 750, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750, 825, 825,
        750, 600, 750, 750, 750, 300, 300, 225, 225, 150, 225, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1275, 1575,
        975, 1050, 869, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HancomEQN', 509): (
        225, 225, 225, 225, 150, 225, 225, 225, 150, 225, 225, 150, 225, 225, 225, 300, 150, 150, 150, 75, 225, 300, 150,
        150, 375, 375, 225, 300, 150, 225, 225, 225, 225, 225, 225, 225, 150, 225, 150, 150, 225, 225, 225, 225, 300,
        375, 225, 300, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 375,
        375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 225,
        300, 375, 375, 300, 375, 375, 375, 450, 450, 300, 375, 300, 375, 225, 300, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 375, 375, 300, 300, 300, 300, 375,
        300, 225, 375, 375, 375, 375, 300, 300, 375, 300, 375, 300, 225, 300, 375, 300, 300, 225, 300, 225, 450, 375,
        375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450, 450, 375, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 450, 375, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        375, 450, 450, 450, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675,
        675, 630, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HancomEQN', 1200): (
        600, 600, 525, 675, 450, 600, 675, 675, 525, 600, 675, 525, 525, 675, 600, 750, 375, 375, 525, 300, 600, 675,
        375, 375, 975, 1050, 675, 675, 525, 600, 600, 675, 525, 675, 525, 525, 525, 525, 375, 450, 675, 675, 525, 675,
        825, 975, 675, 750, 600, 675, 525, 525, 975, 975, 825, 825, 750, 825, 900, 900, 825, 825, 750, 825, 825, 900,
        900, 900, 375, 450, 525, 525, 900, 975, 750, 825, 1125, 1125, 900, 975, 825, 825, 750, 750, 825, 825, 825, 825,
        675, 675, 900, 975, 900, 900, 900, 975, 1200, 1200, 900, 900, 900, 900, 675, 750, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 675, 675, 600, 525, 525, 525, 600, 600,
        375, 675, 675, 675, 600, 600, 525, 675, 600, 600, 525, 525, 675, 675, 750, 750, 1050, 900, 750, 825, -1, -1, -1,
        825, -1, -1, 900, -1, -1, 900, -1, 975, -1, 900, -1, 675, 825, -1, 750, 900, 600, 750, 675, 1200, 900, 900, 900,
        1200, 1200, 300, 1050, -1, 1200, 900, 1200, 1050, 1200, -1, 900, -1, 1200, 1200, 1200, 1200, 1200, 1200, 1200,
        1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 600, 1200, 900, 1200, 525, 1200, 1200, 1200, 1200, 675,
        1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 600, 600, 1200, 1200, 1200, 1200,
        1200, 1200, 1200, 1200, 1200, 1200, 900, 1200, 1200, 1200, 450, 450, 300, 300, 225, 300, 300, 300, 300, 375, 600,
        900, 600, 675, 675, 2175, 2700, 1500, 1575, 1347, 1029, 600, 450, 525, 675, 687, 1422, 1947,
    ),
    ('HancomEQN', 816): (
        375, 375, 300, 450, 300, 375, 450, 450, 300, 375, 375, 300, 300, 375, 375, 450, 225, 225, 300, 150, 375, 450,
        225, 225, 600, 675, 450, 450, 300, 375, 375, 450, 300, 450, 375, 375, 300, 300, 225, 300, 375, 450, 300, 450,
        525, 600, 450, 450, 375, 450, 300, 375, 600, 600, 525, 525, 450, 525, 525, 525, 525, 525, 525, 525, 525, 525,
        600, 600, 225, 225, 300, 300, 600, 600, 450, 525, 675, 750, 600, 600, 525, 525, 450, 450, 525, 525, 525, 525,
        450, 450, 600, 600, 525, 600, 600, 600, 750, 750, 525, 600, 525, 600, 450, 450, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 375, 300, 300, 300, 375, 375,
        225, 375, 375, 450, 375, 375, 300, 450, 375, 375, 300, 375, 450, 450, 525, 450, 600, 600, 450, 525, 525, 525,
        600, 525, 300, 600, 600, 675, 600, 525, 525, 600, 450, 600, 450, 450, 525, 600, 450, 525, 375, 450, 450, 750,
        600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 375, 750, 600, 750, 375, 750, 750, 750, 750, 375, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 600, 750, 750, 750, 300, 300, 225, 225, 150, 225, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1500, 1875,
        1050, 1125, 949, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HancomEQN', 555): (
        300, 300, 225, 375, 225, 300, 375, 375, 225, 300, 300, 225, 300, 300, 300, 375, 225, 150, 225, 150, 300, 375,
        150, 150, 525, 525, 375, 375, 225, 300, 300, 300, 300, 300, 300, 300, 225, 300, 225, 225, 300, 375, 300, 375,
        450, 450, 375, 375, 300, 375, 225, 300, 450, 525, 450, 375, 375, 375, 450, 450, 375, 450, 375, 375, 450, 450,
        450, 450, 225, 225, 225, 300, 450, 450, 375, 375, 525, 600, 450, 450, 450, 450, 375, 375, 450, 450, 450, 450,
        375, 375, 450, 450, 450, 450, 450, 450, 600, 600, 450, 450, 450, 450, 375, 375, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 375, 300, 300, 300, 225, 300, 300,
        225, 300, 300, 375, 300, 300, 300, 375, 300, 300, 225, 300, 300, 300, 375, 375, 525, 450, 375, 450, 450, 450,
        525, 450, 300, 525, 450, 525, 450, 450, 450, 450, 375, 450, 375, 375, 375, 525, 375, 450, 300, 375, 375, 600,
        450, 450, 450, 600, 600, 150, 525, 600, 600, 450, 600, 525, 600, 600, 450, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 300, 600, 450, 600, 300, 600, 600, 600, 600, 300, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 300, 300, 600, 600, 600, 600, 600, 600, 600, 600, 600,
        600, 450, 600, 600, 600, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 300, 450, 300, 375, 375, 825, 1050,
        750, 825, 634, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HYhwpEQ', 1000): (
        525, 525, 450, 600, 450, 525, 525, 600, 525, 600, 600, 375, 525, 600, 600, 600, 375, 300, 450, 300, 525, 600,
        300, 300, 900, 900, 600, 600, 525, 600, 525, 600, 450, 600, 450, 450, 525, 525, 375, 375, 600, 600, 525, 600,
        750, 825, 600, 600, 525, 600, 525, 450, 825, 825, 750, 675, 750, 675, 825, 750, 750, 675, 675, 675, 825, 750,
        825, 825, 375, 375, 525, 450, 825, 825, 675, 675, 975, 975, 825, 825, 825, 750, 750, 675, 825, 750, 750, 675,
        600, 675, 750, 825, 825, 825, 825, 750, 1050, 975, 825, 675, 825, 675, 675, 675, 525, 525, 525, 525, 525, 525,
        525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 675, 600, 525, 450, 450, 450, 525, 525,
        375, 600, 600, 600, 525, 450, 525, 600, 525, 600, 450, 600, 600, 675, 675, 675, 825, 825, 675, 900, -1, -1, -1,
        825, -1, -1, 750, -1, -1, 750, -1, 900, -1, 825, -1, 600, 675, -1, 675, 825, 450, 600, 675, 1050, 825, 825, 825,
        1050, 1050, 300, 900, -1, 1050, 825, 1050, 900, 1050, -1, 825, -1, 1050, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 300, 1050, 825, 1050, 450, 1050, 1050, 1050, 1050, 600,
        525, 1050, 1050, 1050, 525, 1050, 1050, 1050, 1050, 525, 1050, 1050, 1050, 525, 525, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 825, 525, 1050, 1050, 375, 375, 300, 300, 225, 225, 300, 300, 300, 300, 525,
        900, 525, 600, 600, 1725, 2100, 1275, 1350, 1260, 1220, 525, 375, 375, 600, 710, 1260, 1710,
    ),
    ('HYhwpEQ', 680): (
        375, 375, 300, 375, 300, 375, 375, 375, 375, 375, 375, 300, 375, 375, 450, 375, 225, 225, 300, 225, 375, 375,
        225, 225, 675, 600, 450, 375, 375, 375, 375, 375, 300, 375, 375, 300, 375, 375, 300, 300, 450, 375, 375, 375,
        525, 600, 450, 450, 375, 450, 375, 375, 600, 600, 525, 525, 525, 525, 600, 525, 525, 525, 525, 450, 600, 525,
        600, 600, 300, 300, 375, 375, 600, 600, 450, 450, 675, 675, 600, 600, 600, 525, 525, 450, 600, 525, 525, 525,
        450, 450, 525, 600, 600, 600, 600, 525, 750, 750, 600, 525, 600, 525, 450, 450, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 450, 375, 300, 300, 300, 375, 375,
        300, 450, 450, 450, 375, 300, 375, 450, 375, 450, 300, 375, 450, 450, 525, 450, 600, 600, 450, 600, 525, 525,
        600, 600, 300, 600, 525, 750, 600, 525, 600, 600, 450, 600, 450, 450, 525, 600, 450, 600, 375, 450, 525, 750,
        600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 225, 750, 600, 750, 300, 750, 750, 750, 750, 375, 375, 750,
        750, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 600, 375, 750, 750, 300, 300, 225, 225, 150, 150, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1050, 1275,
        900, 900, 866, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HYhwpEQ', 462): (
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 150, 150, 150, 150, 225, 225,
        150, 150, 375, 375, 300, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 150, 225, 225, 225, 225,
        300, 375, 225, 300, 225, 300, 225, 225, 375, 375, 300, 300, 300, 300, 375, 300, 300, 300, 300, 300, 375, 300,
        375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 375, 300, 300, 300, 375, 300, 300, 300,
        225, 300, 300, 375, 375, 375, 375, 300, 450, 450, 375, 300, 375, 300, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 225, 225, 225, 150, 225, 225, 225,
        150, 225, 300, 300, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 300, 300, 375, 375, 300, 375, 300, 300,
        375, 375, 225, 375, 300, 450, 375, 300, 375, 375, 300, 375, 300, 225, 300, 375, 300, 375, 225, 225, 300, 450,
        375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450, 450, 375, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 150, 450, 375, 450, 225, 450, 450, 450, 450, 225, 225, 450,
        450, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450, 225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 375, 225, 450, 450, 150, 150, 150, 150, 75, 75, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675,
        675, 553, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HYhwpEQ', 1100): (
        525, 525, 450, 600, 450, 525, 525, 600, 525, 600, 600, 375, 525, 600, 600, 600, 375, 300, 450, 300, 525, 600,
        300, 300, 900, 900, 600, 600, 525, 600, 525, 600, 450, 600, 450, 450, 525, 525, 375, 375, 600, 600, 525, 600,
        750, 825, 600, 600, 525, 600, 525, 450, 825, 825, 750, 675, 750, 675, 825, 750, 750, 675, 675, 675, 825, 750,
        825, 825, 375, 375, 525, 450, 825, 825, 675, 675, 975, 975, 825, 825, 825, 750, 750, 675, 825, 750, 750, 675,
        600, 675, 750, 825, 825, 825, 825, 750, 1050, 975, 825, 675, 825, 675, 675, 675, 525, 525, 525, 525, 525, 525,
        525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 675, 600, 525, 450, 450, 450, 525, 525,
        375, 600, 600, 600, 525, 450, 525, 600, 525, 600, 450, 600, 600, 675, 675, 675, 825, 825, 675, 900, -1, -1, -1,
        825, -1, -1, 750, -1, -1, 750, -1, 900, -1, 825, -1, 600, 675, -1, 675, 825, 450, 600, 675, 1050, 825, 825, 825,
        1050, 1050, 300, 900, -1, 1050, 825, 1050, 900, 1050, -1, 825, -1, 1050, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 300, 1050, 825, 1050, 450, 1050, 1050, 1050, 1050, 600,
        525, 1050, 1050, 1050, 525, 1050, 1050, 1050, 1050, 525, 1050, 1050, 1050, 525, 525, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 825, 525, 1050, 1050, 375, 375, 300, 300, 225, 225, 300, 300, 300, 300, 525,
        900, 525, 600, 600, 1875, 2325, 1425, 1500, 1416, 1237, 525, 375, 375, 600, 811, 1416, 1941,
    ),
    ('HYhwpEQ', 748): (
        375, 375, 300, 375, 300, 375, 375, 375, 375, 375, 375, 300, 375, 375, 450, 375, 225, 225, 300, 225, 375, 375,
        225, 225, 675, 600, 450, 375, 375, 375, 375, 375, 300, 375, 375, 300, 375, 375, 300, 300, 450, 375, 375, 375,
        525, 600, 450, 450, 375, 450, 375, 375, 600, 600, 525, 525, 525, 525, 600, 525, 525, 525, 525, 450, 600, 525,
        600, 600, 300, 300, 375, 375, 600, 600, 450, 450, 675, 675, 600, 600, 600, 525, 525, 450, 600, 525, 525, 525,
        450, 450, 525, 600, 600, 600, 600, 525, 750, 750, 600, 525, 600, 525, 450, 450, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 450, 375, 300, 300, 300, 375, 375,
        300, 450, 450, 450, 375, 300, 375, 450, 375, 450, 300, 375, 450, 450, 525, 450, 600, 600, 450, 600, 525, 525,
        600, 600, 300, 675, 525, 750, 600, 525, 600, 600, 450, 600, 450, 450, 525, 600, 450, 600, 375, 450, 525, 750,
        600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 225, 750, 600, 750, 300, 750, 750, 750, 750, 375, 375, 750,
        750, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 600, 375, 750, 750, 300, 300, 225, 225, 150, 150, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1350, 1650,
        975, 1050, 944, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HYhwpEQ', 509): (
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 150, 150, 150, 150, 225, 225,
        150, 150, 375, 375, 300, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 150, 150, 225, 225, 225, 225,
        300, 375, 225, 225, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 375, 300, 300, 300, 300, 300, 375, 300,
        375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 375, 375, 375, 375, 375, 300, 300, 300, 375, 300, 300, 300,
        225, 300, 300, 375, 375, 375, 375, 300, 450, 450, 375, 300, 375, 300, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 225, 225, 225, 150, 225, 225, 225,
        150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 300, 300, 375, 375, 300, 375, 300, 300,
        375, 375, 225, 375, 300, 450, 375, 300, 375, 375, 300, 375, 300, 225, 300, 375, 300, 375, 225, 225, 300, 450,
        375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450, 450, 375, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 150, 450, 375, 450, 150, 450, 450, 450, 450, 225, 225, 450,
        450, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450, 225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 375, 225, 450, 450, 150, 150, 150, 150, 75, 75, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675,
        675, 705, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HYhwpEQ', 1200): (
        600, 600, 525, 675, 525, 600, 600, 675, 525, 675, 675, 450, 600, 675, 675, 675, 450, 375, 525, 375, 600, 675,
        375, 375, 1050, 975, 750, 675, 600, 675, 600, 675, 525, 675, 525, 525, 600, 600, 450, 450, 675, 675, 600, 675,
        825, 975, 675, 675, 600, 675, 525, 525, 900, 900, 825, 825, 900, 825, 900, 825, 825, 825, 750, 750, 975, 825,
        900, 900, 450, 450, 600, 525, 900, 900, 750, 750, 1125, 1125, 900, 900, 900, 825, 825, 750, 900, 825, 900, 825,
        675, 750, 900, 900, 900, 900, 900, 825, 1200, 1125, 900, 825, 900, 825, 750, 750, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 750, 675, 600, 525, 450, 525, 600, 600,
        450, 675, 675, 750, 600, 525, 600, 675, 600, 675, 525, 675, 750, 750, 750, 825, 900, 900, 750, 975, -1, -1, -1,
        900, -1, -1, 825, -1, -1, 900, -1, 975, -1, 900, -1, 675, 825, -1, 750, 900, 525, 675, 750, 1200, 900, 975, 900,
        1200, 1200, 300, 1050, -1, 1200, 900, 1200, 1050, 1200, -1, 900, -1, 1200, 1200, 1200, 1200, 1200, 1200, 1200,
        1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 1200, 375, 1200, 975, 1200, 525, 1200, 1200, 1200, 1200, 675,
        600, 1200, 1200, 1200, 600, 1200, 1200, 1200, 1200, 600, 1200, 1200, 1200, 600, 600, 1200, 1200, 1200, 1200,
        1200, 1200, 1200, 1200, 1200, 1200, 975, 600, 1200, 1200, 450, 450, 300, 300, 225, 225, 300, 300, 300, 300, 600,
        975, 600, 675, 675, 2175, 2700, 1500, 1575, 1572, 1404, 600, 450, 450, 675, 912, 1572, 2097,
    ),
    ('HYhwpEQ', 816): (
        375, 375, 300, 375, 300, 375, 375, 375, 375, 375, 375, 300, 375, 375, 450, 375, 225, 225, 300, 225, 375, 375,
        225, 225, 675, 600, 450, 375, 375, 375, 375, 375, 300, 375, 375, 300, 375, 375, 300, 300, 450, 375, 375, 375,
        525, 600, 450, 450, 375, 450, 375, 375, 600, 600, 525, 525, 525, 525, 600, 525, 525, 525, 525, 450, 600, 525,
        600, 600, 300, 300, 375, 375, 600, 600, 450, 450, 675, 675, 600, 600, 600, 525, 525, 450, 600, 525, 525, 525,
        450, 450, 525, 600, 600, 600, 600, 525, 750, 750, 600, 525, 600, 525, 450, 450, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 450, 375, 300, 300, 300, 375, 375,
        300, 450, 450, 450, 375, 300, 375, 450, 375, 450, 300, 375, 450, 450, 525, 450, 600, 600, 450, 600, 525, 525,
        600, 600, 300, 600, 525, 750, 600, 525, 600, 600, 450, 600, 450, 450, 525, 600, 450, 600, 375, 450, 525, 750,
        600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 225, 750, 600, 750, 300, 750, 750, 750, 750, 375, 375, 750,
        750, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 600, 375, 750, 750, 300, 300, 225, 225, 150, 150, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1500, 1875,
        1050, 1125, 1099, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HYhwpEQ', 555): (
        300, 300, 225, 300, 225, 300, 300, 300, 300, 300, 300, 225, 300, 300, 375, 300, 225, 150, 225, 150, 300, 300,
        150, 150, 525, 525, 375, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 225, 225, 375, 300, 300, 300,
        450, 450, 375, 375, 300, 375, 300, 300, 450, 450, 450, 375, 450, 375, 450, 450, 375, 375, 375, 375, 450, 450,
        450, 450, 225, 225, 300, 300, 450, 450, 375, 375, 525, 525, 450, 450, 450, 450, 375, 375, 450, 450, 450, 375,
        300, 375, 450, 450, 450, 450, 450, 450, 600, 600, 450, 375, 450, 375, 375, 375, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 375, 375, 300, 300, 225, 225, 300, 300,
        225, 375, 375, 375, 300, 225, 300, 375, 300, 375, 225, 300, 375, 375, 375, 375, 450, 450, 375, 525, 450, 375,
        525, 450, 300, 525, 450, 600, 450, 450, 450, 525, 375, 450, 375, 375, 375, 525, 375, 450, 300, 375, 375, 600,
        450, 450, 450, 600, 600, 150, 525, 600, 600, 450, 600, 525, 600, 600, 450, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 150, 600, 450, 600, 225, 600, 600, 600, 600, 300, 300, 600,
        600, 600, 300, 600, 600, 600, 600, 300, 600, 600, 600, 300, 300, 600, 600, 600, 600, 600, 600, 600, 600, 600,
        600, 450, 300, 600, 600, 225, 225, 150, 150, 150, 75, 150, 150, 150, 150, 300, 525, 300, 375, 375, 825, 1050,
        750, 825, 709, -1, -1, -1, -1, -1, -1, -1, -1,
    ),
    ('HancomEQN', 800): (
        375, 375, 300, 450, 300, 375, 450, 450, 300, 375, 375, 300, 300, 375, 375, 450, 225, 225, 300, 150,
        375, 450, 225, 225, 600, 675, 450, 450, 300, 375, 375, 450, 300, 450, 375, 375, 300, 300, 225, 300,
        375, 450, 300, 450, 525, 600, 450, 450, 375, 450, 300, 375, 600, 600, 525, 525, 450, 525, 525, 525,
        525, 525, 525, 525, 525, 525, 600, 600, 225, 225, 300, 300, 600, 600, 450, 525, 675, 750, 600, 600,
        525, 525, 450, 450, 525, 525, 525, 525, 450, 450, 600, 600, 525, 600, 600, 600, 750, 750, 525, 600,
        525, 600, 450, 450, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 375, 450, 375, 300, 300, 300, 375, 375, 225, 375, 375, 450, 375, 375, 300, 450,
        375, 375, 300, 375, 450, 450, 525, 450, 600, 600, 450, 525, 525, 525, 600, 525, 300, 600, 600, 675,
        600, 525, 525, 600, 450, 600, 450, 450, 525, 600, 450, 525, 375, 450, 450, 750, 600, 600, 600, 750,
        750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 375, 750, 600, 750, 375, 750, 750, 750, 750, 375, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 600, 750, 750, 750, 300, 300, 225, 225, 150, 225, 225, 225, 225, 225, 375, 600, 375,
        450, 450, 1275, 1575, 1050, 1125, 948, 661, 375, 300, 300, 450, 508, 948, 1323,
    ),
    ('HancomEQN', 900): (
        450, 450, 375, 525, 375, 450, 525, 525, 375, 450, 525, 375, 375, 525, 450, 525, 300, 225, 375, 225,
        450, 525, 300, 300, 750, 750, 525, 525, 375, 450, 450, 525, 375, 525, 450, 375, 375, 375, 300, 375,
        450, 525, 375, 525, 600, 750, 525, 525, 450, 525, 375, 450, 675, 750, 600, 600, 600, 600, 675, 675,
        600, 600, 600, 600, 600, 675, 675, 675, 300, 300, 375, 375, 675, 750, 600, 600, 900, 900, 675, 750,
        600, 675, 600, 600, 600, 600, 600, 675, 525, 525, 675, 675, 675, 750, 675, 750, 900, 900, 675, 675,
        675, 675, 525, 525, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 525, 525, 450, 375, 375, 375, 450, 450, 300, 525, 450, 525, 450, 450, 375, 525,
        450, 450, 375, 450, 525, 525, 600, 525, 750, 675, 525, 675, 675, 600, 750, 600, 375, 750, 675, 825,
        750, 675, 600, 750, 600, 675, 525, 525, 600, 750, 600, 675, 450, 600, 525, 900, 675, 675, 675, 900,
        900, 225, 750, 900, 900, 675, 900, 750, 900, 900, 675, 900, 900, 900, 900, 900, 900, 900, 900, 900,
        900, 900, 900, 900, 825, 900, 900, 900, 450, 900, 675, 900, 375, 900, 900, 900, 900, 525, 900, 900,
        900, 900, 825, 900, 900, 900, 900, 900, 900, 900, 900, 450, 450, 900, 900, 900, 900, 900, 900, 900,
        900, 900, 900, 675, 900, 900, 900, 375, 375, 225, 225, 150, 225, 225, 225, 225, 225, 450, 675, 450,
        525, 525, 1500, 1875, 1200, 1275, 1029, 753, 450, 375, 375, 525, 534, 1029, 1479,
    ),
    ('HancomEQN', 544): (
        300, 300, 225, 375, 225, 300, 375, 375, 225, 300, 300, 225, 300, 300, 300, 375, 225, 150, 225, 150,
        300, 375, 150, 150, 525, 525, 375, 375, 225, 300, 300, 300, 300, 300, 300, 300, 225, 300, 225, 225,
        300, 375, 300, 375, 450, 450, 375, 375, 300, 375, 225, 300, 450, 525, 450, 375, 375, 375, 450, 450,
        375, 450, 375, 375, 450, 450, 450, 450, 225, 225, 225, 300, 450, 450, 375, 375, 525, 600, 450, 450,
        450, 450, 375, 375, 450, 450, 450, 450, 375, 375, 450, 450, 450, 450, 450, 450, 600, 600, 450, 450,
        450, 450, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 375, 300, 300, 300, 225, 300, 300, 225, 300, 300, 375, 300, 300, 300, 375,
        300, 300, 225, 300, 300, 300, 375, 375, 525, 450, 375, 450, 450, 450, 525, 450, 300, 525, 450, 525,
        450, 450, 450, 450, 375, 450, 375, 375, 375, 525, 375, 450, 300, 375, 375, 600, 450, 450, 450, 600,
        600, 150, 525, 600, 600, 450, 600, 525, 600, 600, 450, 600, 600, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 300, 600, 450, 600, 300, 600, 600, 600, 600, 300, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 300, 300, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 450, 600, 600, 600, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 300, 450, 300,
        375, 375, 825, 1050, 750, 825, 632, 467, 300, 225, 225, 375, 333, 632, 857,
    ),
    ('HancomEQN', 612): (
        300, 300, 225, 375, 225, 300, 375, 375, 225, 300, 300, 225, 300, 300, 300, 375, 225, 150, 225, 150,
        300, 375, 150, 150, 525, 525, 375, 375, 225, 300, 300, 300, 300, 300, 300, 300, 225, 300, 225, 225,
        300, 375, 300, 375, 450, 450, 375, 375, 300, 375, 225, 300, 450, 525, 450, 375, 375, 375, 450, 450,
        375, 450, 375, 375, 450, 450, 450, 450, 225, 225, 225, 300, 450, 450, 375, 375, 525, 600, 450, 450,
        450, 450, 375, 375, 450, 450, 450, 450, 375, 375, 450, 450, 450, 450, 450, 450, 600, 600, 450, 450,
        450, 450, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 375, 300, 300, 300, 300, 300, 300, 225, 300, 300, 375, 300, 300, 300, 375,
        300, 300, 225, 300, 300, 300, 375, 375, 525, 450, 375, 450, 450, 450, 525, 450, 300, 525, 450, 525,
        450, 450, 450, 450, 375, 450, 375, 375, 375, 525, 375, 450, 300, 375, 375, 600, 450, 450, 450, 600,
        600, 150, 525, 600, 600, 450, 600, 525, 600, 600, 450, 600, 600, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 300, 600, 450, 600, 300, 600, 600, 600, 600, 300, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 600, 300, 300, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 450, 600, 600, 600, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 300, 450, 300,
        375, 375, 1125, 1425, 750, 825, 712, 479, 300, 225, 225, 375, 375, 712, 937,
    ),
    ('HancomEQN', 370): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 75, 75, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 150, 150, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 225, 150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225,
        225, 225, 225, 150, 150, 225, 225, 225, 225, 150, 150, 150, 300, 225, 225, 225, 300, 300, 75, 225,
        300, 300, 225, 300, 225, 300, 300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 150, 300, 225, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 300, 300, 300, 150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        225, 300, 300, 300, 150, 150, 75, 75, 75, 75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450,
        450, 398, 288, 150, 150, 150, 150, 194, 398, 623,
    ),
    ('HancomEQN', 416): (
        225, 225, 225, 225, 150, 225, 225, 225, 150, 225, 225, 150, 225, 225, 225, 300, 150, 150, 150, 75,
        225, 300, 150, 150, 375, 375, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 150, 150,
        225, 225, 225, 225, 300, 375, 225, 300, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 300, 375,
        300, 300, 300, 300, 300, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375,
        300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 375, 375, 300, 375, 375, 375, 450, 450, 300, 375,
        300, 375, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 300, 300, 375, 375, 300, 300, 300, 300, 375, 300, 225, 375, 375, 375,
        375, 300, 300, 375, 300, 375, 300, 225, 300, 375, 300, 300, 225, 300, 300, 450, 375, 375, 375, 450,
        450, 150, 375, 450, 450, 375, 450, 375, 450, 450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 225, 450, 375, 450, 225, 450, 450, 450, 450, 225, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 225, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 375, 450, 450, 450, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 225, 375, 225,
        225, 225, 675, 825, 525, 600, 475, 371, 225, 150, 150, 300, 246, 550, 700,
    ),
    ('HYhwpEQ', 800): (
        375, 375, 300, 375, 300, 375, 375, 375, 375, 375, 375, 300, 375, 375, 450, 375, 225, 225, 300, 225,
        375, 375, 225, 225, 675, 600, 450, 375, 375, 375, 375, 375, 300, 375, 375, 300, 375, 375, 300, 300,
        450, 375, 375, 375, 525, 600, 450, 450, 375, 450, 375, 375, 600, 600, 525, 525, 525, 525, 600, 525,
        525, 525, 525, 450, 600, 525, 600, 600, 300, 300, 375, 375, 600, 600, 450, 450, 675, 675, 600, 600,
        600, 525, 525, 450, 600, 525, 525, 525, 450, 450, 525, 600, 600, 600, 600, 525, 750, 750, 600, 525,
        600, 525, 450, 450, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375,
        375, 375, 375, 375, 450, 450, 375, 300, 300, 300, 375, 375, 300, 450, 450, 450, 375, 300, 375, 450,
        375, 450, 300, 375, 450, 450, 525, 450, 600, 600, 450, 600, 525, 525, 600, 600, 300, 600, 525, 750,
        600, 525, 600, 600, 450, 600, 450, 450, 525, 600, 450, 600, 375, 450, 525, 750, 600, 600, 600, 750,
        750, 225, 600, 750, 750, 600, 750, 600, 750, 750, 600, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 750, 750, 750, 750, 750, 225, 750, 600, 750, 300, 750, 750, 750, 750, 375, 375, 750,
        750, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750, 375, 375, 750, 750, 750, 750, 750, 750, 750,
        750, 750, 750, 600, 375, 750, 750, 300, 300, 225, 225, 150, 150, 225, 225, 225, 225, 375, 600, 375,
        450, 450, 1200, 1575, 1050, 1125, 1098, 886, 375, 300, 300, 450, 658, 1098, 1398,
    ),
    ('HYhwpEQ', 900): (
        450, 450, 375, 525, 375, 450, 450, 525, 450, 525, 450, 375, 450, 525, 525, 525, 300, 300, 375, 300,
        450, 525, 300, 300, 825, 750, 525, 525, 450, 525, 450, 525, 375, 525, 375, 375, 450, 450, 300, 375,
        525, 525, 450, 525, 675, 750, 525, 525, 450, 525, 450, 450, 675, 675, 675, 600, 675, 600, 675, 675,
        600, 600, 600, 600, 675, 675, 675, 675, 300, 375, 450, 450, 675, 675, 600, 600, 825, 825, 675, 675,
        675, 675, 600, 600, 675, 675, 675, 600, 525, 600, 675, 675, 675, 675, 675, 675, 900, 900, 675, 600,
        675, 600, 525, 600, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 600, 525, 450, 375, 375, 375, 450, 450, 300, 525, 525, 525, 450, 375, 450, 525,
        450, 525, 375, 450, 525, 600, 600, 525, 675, 675, 525, 750, 675, 600, 750, 675, 375, 750, 600, 900,
        750, 675, 675, 750, 600, 675, 525, 525, 600, 750, 525, 675, 375, 525, 600, 900, 675, 750, 675, 900,
        900, 225, 750, 900, 900, 675, 900, 750, 900, 900, 675, 900, 900, 900, 900, 900, 900, 900, 900, 900,
        900, 900, 900, 900, 900, 900, 900, 900, 300, 900, 750, 900, 375, 900, 900, 900, 900, 450, 450, 900,
        900, 900, 450, 900, 900, 900, 900, 450, 900, 900, 900, 450, 450, 900, 900, 900, 900, 900, 900, 900,
        900, 900, 900, 750, 450, 900, 900, 375, 375, 225, 225, 150, 150, 225, 225, 225, 225, 450, 750, 450,
        525, 525, 1500, 1875, 1200, 1275, 1179, 1053, 450, 375, 375, 525, 684, 1179, 1554,
    ),
    ('HYhwpEQ', 544): (
        300, 300, 225, 300, 225, 300, 300, 300, 300, 300, 300, 225, 300, 300, 375, 300, 225, 150, 225, 150,
        300, 300, 150, 150, 525, 525, 375, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 225, 225,
        375, 300, 300, 300, 450, 450, 375, 375, 300, 375, 300, 300, 450, 450, 450, 375, 450, 375, 450, 450,
        375, 375, 375, 375, 450, 450, 450, 450, 225, 225, 300, 300, 450, 450, 375, 375, 525, 525, 450, 450,
        450, 450, 375, 375, 450, 450, 450, 375, 300, 375, 450, 450, 450, 450, 450, 450, 600, 600, 450, 375,
        450, 375, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 375, 375, 300, 300, 225, 225, 300, 300, 225, 375, 375, 375, 300, 225, 300, 375,
        300, 375, 225, 300, 375, 375, 375, 375, 450, 450, 375, 525, 450, 375, 525, 450, 300, 525, 450, 600,
        450, 450, 450, 525, 375, 450, 375, 375, 375, 525, 375, 450, 300, 375, 375, 600, 450, 450, 450, 600,
        600, 150, 525, 600, 600, 450, 600, 525, 600, 600, 450, 600, 600, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 150, 600, 450, 600, 225, 600, 600, 600, 600, 300, 300, 600,
        600, 600, 300, 600, 600, 600, 600, 300, 600, 600, 600, 300, 300, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 450, 300, 600, 600, 225, 225, 150, 150, 150, 75, 150, 150, 150, 150, 300, 525, 300,
        375, 375, 825, 1050, 750, 825, 707, 692, 300, 225, 225, 375, 408, 707, 932,
    ),
    ('HYhwpEQ', 612): (
        300, 300, 225, 300, 225, 300, 300, 300, 300, 300, 300, 225, 300, 300, 375, 300, 225, 150, 225, 150,
        300, 300, 150, 150, 525, 525, 375, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 225, 225,
        375, 300, 300, 300, 450, 450, 375, 375, 300, 375, 300, 300, 450, 450, 450, 375, 450, 375, 450, 450,
        375, 375, 375, 375, 450, 450, 450, 450, 225, 225, 300, 300, 450, 450, 375, 375, 525, 525, 450, 450,
        450, 450, 375, 375, 450, 450, 450, 375, 300, 375, 450, 450, 450, 450, 450, 450, 600, 600, 450, 375,
        450, 375, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 375, 375, 300, 300, 225, 300, 300, 300, 225, 375, 375, 375, 300, 300, 300, 375,
        300, 375, 300, 300, 375, 375, 375, 375, 450, 450, 375, 525, 450, 375, 525, 450, 300, 525, 450, 600,
        450, 450, 450, 525, 375, 450, 375, 375, 375, 525, 375, 450, 300, 375, 375, 600, 450, 525, 450, 600,
        600, 150, 525, 600, 600, 450, 600, 525, 600, 600, 450, 600, 600, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 600, 600, 600, 600, 600, 150, 600, 525, 600, 225, 600, 600, 600, 600, 300, 300, 600,
        600, 600, 300, 600, 600, 600, 600, 300, 600, 600, 600, 300, 300, 600, 600, 600, 600, 600, 600, 600,
        600, 600, 600, 525, 300, 600, 600, 225, 225, 150, 150, 150, 75, 150, 150, 150, 150, 300, 525, 300,
        375, 375, 1050, 1275, 750, 825, 787, 704, 300, 225, 225, 375, 450, 787, 1012,
    ),
    ('HYhwpEQ', 370): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 300, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 75, 150, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225,
        150, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 225, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 225, 225, 150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225,
        225, 225, 225, 225, 150, 150, 225, 225, 150, 225, 150, 150, 225, 300, 225, 225, 225, 300, 300, 75,
        225, 300, 300, 225, 300, 225, 300, 300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 300, 300, 300, 75, 300, 225, 300, 150, 300, 300, 300, 300, 150, 150, 300, 300, 300,
        150, 300, 300, 300, 300, 150, 300, 300, 300, 150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 225, 150, 300, 300, 150, 150, 75, 75, 75, 75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825,
        450, 450, 473, 363, 150, 150, 150, 150, 269, 473, 623,
    ),
    ('HYhwpEQ', 416): (
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 150, 150, 150, 150,
        225, 225, 150, 150, 375, 375, 300, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 225, 225, 300, 375, 225, 300, 225, 300, 225, 225, 375, 375, 300, 300, 300, 300, 375, 300,
        300, 300, 300, 300, 375, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375,
        375, 300, 300, 300, 375, 300, 300, 300, 225, 300, 300, 375, 375, 375, 375, 300, 450, 450, 375, 300,
        375, 300, 300, 300, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 300, 225, 225, 225, 150, 225, 225, 225, 150, 225, 300, 300, 225, 225, 225, 225,
        225, 225, 225, 225, 300, 300, 300, 300, 375, 375, 300, 375, 300, 300, 375, 375, 225, 375, 300, 450,
        375, 300, 375, 375, 300, 375, 300, 225, 300, 375, 300, 375, 225, 225, 300, 450, 375, 375, 375, 450,
        450, 150, 375, 450, 450, 375, 450, 375, 450, 450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 450, 450, 450, 450, 450, 150, 450, 375, 450, 225, 450, 450, 450, 450, 225, 225, 450,
        450, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450, 225, 225, 450, 450, 450, 450, 450, 450, 450,
        450, 450, 450, 375, 225, 450, 450, 150, 150, 150, 150, 75, 75, 150, 150, 150, 150, 225, 375, 225, 225,
        225, 675, 825, 525, 600, 550, 521, 225, 150, 150, 300, 321, 550, 775,
    ),
    ('HancomEQN', 1600): (
        825, 825, 675, 975, 675, 825, 900, 975, 675, 825, 900, 675, 750, 900, 825, 975, 525, 450, 675, 375, 825,
        975, 525, 525, 1350, 1425, 900, 975, 675, 825, 825, 900, 750, 900, 750, 750, 675, 750, 525, 600, 900,
        975, 750, 975, 1125, 1350, 900, 975, 825, 975, 675, 750, 1275, 1350, 1125, 1125, 1050, 1125, 1200, 1200,
        1125, 1125, 1050, 1125, 1200, 1200, 1275, 1275, 525, 600, 675, 750, 1275, 1350, 1050, 1125, 1500, 1575,
        1275, 1275, 1125, 1200, 1050, 1050, 1125, 1200, 1125, 1200, 900, 975, 1275, 1275, 1200, 1275, 1275,
        1275, 1650, 1650, 1200, 1275, 1200, 1275, 975, 1050, 825, 825, 825, 825, 825, 825, 825, 825, 825, 825,
        825, 825, 825, 825, 825, 825, 825, 825, 825, 825, 900, 900, 825, 750, 750, 750, 750, 825, 525, 900, 825,
        975, 825, 750, 750, 975, 825, 825, 675, 750, 900, 900, 1050, 975, 1425, 1275, 1050, 1200, 1200, 1125,
        1425, 1125, 750, 1350, 1275, 1500, 1350, 1200, 1125, 1350, 1050, 1275, 975, 975, 1125, 1425, 1050, 1200,
        825, 1050, 975, 1650, 1275, 1275, 1275, 1650, 1650, 450, 1425, 1650, 1650, 1275, 1650, 1425, 1650, 1650,
        1275, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650,
        1650, 825, 1650, 1275, 1650, 750, 1650, 1650, 1650, 1650, 900, 1650, 1650, 1650, 1650, 1650, 1650, 1650,
        1650, 1650, 1650, 1650, 1650, 1650, 825, 900, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650,
        1650, 1275, 1650, 1650, 1650, 675, 675, 450, 450, 300, 450, 450, 450, 450, 450, 825, 1275, 750, 975,
        975, 2850, 3525, 2025, 2175, 1821, 1322, 825, 600, 600, 975, 941, 1821, 2496,
    ),
    ('HancomEQN', 1088): (
        525, 525, 450, 600, 450, 525, 600, 600, 450, 525, 600, 450, 450, 600, 525, 600, 375, 300, 450, 225, 525,
        600, 300, 300, 825, 900, 600, 600, 450, 525, 525, 600, 450, 600, 450, 450, 450, 450, 375, 375, 600, 600,
        450, 600, 750, 825, 600, 675, 525, 600, 450, 525, 825, 825, 750, 750, 675, 675, 750, 750, 675, 750, 675,
        675, 750, 750, 825, 825, 375, 375, 450, 450, 825, 825, 675, 675, 975, 975, 825, 825, 750, 750, 675, 675,
        750, 750, 750, 750, 600, 600, 825, 825, 750, 825, 825, 825, 1050, 1050, 750, 825, 750, 825, 600, 675,
        525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 600,
        600, 525, 450, 450, 450, 525, 525, 300, 600, 525, 600, 525, 525, 450, 600, 525, 525, 450, 450, 600, 600,
        675, 675, 900, 825, 675, 750, 750, 750, 900, 750, 450, 900, 825, 975, 825, 750, 750, 825, 675, 825, 600,
        600, 675, 900, 675, 750, 525, 675, 600, 1050, 825, 825, 825, 1050, 1050, 300, 900, 1050, 1050, 825,
        1050, 900, 1050, 1050, 825, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 525, 1050, 825, 1050, 450, 1050, 1050, 1050, 1050, 600, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 525, 525, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 825, 1050, 1050, 1050, 375, 375, 300, 300, 225, 300, 300, 300, 300, 300,
        525, 825, 525, 600, 600, 1950, 2475, 1425, 1500, 1265, -1, -1, -1, -1, -1, 667, 1265, 1790,
    ),
    ('HancomEQN', 740): (
        375, 375, 300, 450, 300, 375, 450, 450, 300, 375, 375, 300, 300, 525, 375, 450, 225, 225, 300, 225, 375,
        450, 225, 225, 600, 675, 450, 450, 300, 375, 375, 450, 300, 450, 375, 375, 300, 300, 225, 300, 375, 450,
        300, 450, 525, 600, 450, 450, 375, 450, 300, 375, 600, 600, 525, 525, 450, 525, 525, 525, 525, 525, 525,
        525, 525, 525, 600, 600, 225, 225, 300, 300, 600, 600, 450, 525, 675, 675, 600, 600, 525, 525, 450, 450,
        525, 525, 525, 525, 450, 450, 600, 600, 525, 600, 600, 600, 750, 750, 525, 600, 525, 600, 450, 450, 375,
        375, 375, 375, 450, 450, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450,
        375, 300, 300, 300, 375, 375, 225, 375, 375, 450, 375, 375, 300, 450, 375, 375, 300, 375, 450, 450, 525,
        450, 600, 600, 450, 525, 525, 525, 600, 525, 300, 600, 600, 675, 600, 525, 525, 600, 450, 600, 450, 450,
        525, 600, 450, 525, 375, 525, 450, 750, 600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750,
        750, 600, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 675, 750, 750, 750, 375, 750,
        600, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750, 750, 675, 750, 750, 750, 750, 750, 750, 750, 750,
        375, 375, 750, 750, 750, 750, 750, 750, 750, 825, 825, 750, 600, 750, 750, 750, 300, 300, 225, 225, 150,
        225, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1275, 1575, 975, 1050, 869, -1, -1, -1, -1, -1, 462,
        869, 1169,
    ),
    ('HancomEQN', 700): (
        375, 375, 300, 450, 300, 375, 450, 450, 300, 375, 375, 300, 300, 375, 375, 450, 225, 225, 300, 150, 375,
        450, 225, 225, 600, 675, 450, 450, 300, 375, 375, 450, 300, 450, 375, 375, 300, 300, 225, 300, 375, 450,
        300, 450, 525, 600, 450, 450, 375, 450, 300, 375, 600, 600, 525, 525, 450, 525, 525, 525, 525, 525, 525,
        525, 525, 525, 600, 600, 225, 225, 300, 300, 600, 600, 450, 525, 675, 750, 600, 600, 525, 525, 450, 450,
        525, 525, 525, 525, 450, 450, 600, 600, 525, 600, 600, 600, 750, 750, 525, 600, 525, 600, 450, 450, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450,
        375, 300, 300, 300, 375, 375, 225, 375, 375, 450, 375, 375, 300, 450, 375, 375, 300, 375, 450, 450, 525,
        450, 600, 600, 450, 525, 525, 525, 600, 525, 300, 600, 600, 675, 600, 525, 525, 600, 450, 600, 450, 450,
        525, 600, 450, 525, 375, 450, 450, 750, 600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750,
        750, 600, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 375, 750,
        600, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750,
        375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 600, 750, 750, 750, 300, 300, 225, 225, 150,
        225, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1275, 1575, 900, 900, 792, 644, 375, 300, 300, 450,
        407, 792, 1092,
    ),
    ('HancomEQN', 503): (
        225, 225, 225, 225, 150, 225, 225, 225, 150, 225, 225, 150, 225, 225, 225, 300, 150, 150, 150, 75, 225,
        300, 150, 150, 375, 375, 225, 300, 150, 225, 225, 225, 225, 225, 225, 225, 150, 225, 150, 150, 225, 225,
        225, 225, 300, 375, 225, 300, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 300, 300, 300, 300,
        300, 300, 300, 300, 225, 300, 375, 375, 300, 375, 375, 375, 450, 450, 300, 375, 300, 375, 225, 300, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300,
        300, 375, 375, 300, 300, 300, 300, 375, 300, 225, 375, 375, 375, 375, 300, 300, 375, 300, 375, 300, 225,
        300, 375, 300, 300, 225, 300, 225, 450, 375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450,
        450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 450,
        375, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 375, 450, 450, 450, 150, 150, 150, 150, 75,
        150, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675, 675, 630, -1, -1, -1, -1, -1, 353,
        630, 855,
    ),
    ('HancomEQN', 476): (
        225, 225, 225, 225, 150, 225, 225, 225, 150, 225, 225, 150, 225, 225, 225, 300, 150, 150, 150, 75, 225,
        300, 150, 150, 375, 375, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 150, 150, 225, 225,
        225, 225, 300, 375, 225, 300, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 300, 375, 300, 300, 300,
        300, 300, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 300, 300, 300, 300,
        300, 300, 300, 300, 225, 300, 375, 375, 300, 375, 375, 375, 450, 450, 300, 375, 300, 375, 225, 300, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300,
        300, 375, 375, 300, 300, 300, 300, 375, 300, 225, 375, 375, 375, 375, 300, 300, 375, 300, 375, 300, 225,
        300, 375, 300, 300, 225, 300, 300, 450, 375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450,
        450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 450,
        375, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 375, 450, 450, 450, 150, 150, 150, 150, 75,
        150, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675, 675, 479, -1, -1, -1, -1, -1, 217,
        554, 704,
    ),
    ('HancomEQN', 377): (
        225, 225, 225, 225, 150, 225, 225, 225, 150, 225, 225, 150, 225, 225, 225, 300, 150, 150, 150, 75, 225,
        300, 150, 150, 375, 375, 225, 300, 150, 225, 225, 225, 225, 225, 225, 225, 150, 225, 150, 150, 225, 225,
        225, 225, 300, 375, 225, 300, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        300, 300, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 300, 300, 300, 300,
        300, 300, 300, 300, 225, 300, 375, 375, 300, 375, 375, 375, 450, 450, 300, 375, 300, 375, 225, 300, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300,
        300, 375, 375, 300, 300, 300, 300, 375, 300, 225, 375, 375, 375, 375, 300, 300, 375, 300, 375, 300, 225,
        300, 375, 300, 300, 225, 300, 225, 450, 375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450,
        450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 225, 450,
        375, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450,
        225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 375, 450, 450, 450, 150, 150, 150, 150, 75,
        150, 150, 150, 150, 150, 225, 375, 225, 225, 225, 675, 825, 525, 600, 398, -1, -1, -1, -1, -1, 191, 398,
        623,
    ),
    ('HancomEQN', 346): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 75, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 150, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 225, 225, 150, 150, 150, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 150, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450, 450, 395, -1, -1, -1, -1, -1, 205, 395, 620,
    ),
    ('HancomEQN', 324): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 75, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 150, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 225, 225, 150, 150, 150, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 150, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450, 450, 319, -1, -1, -1, -1, -1, 141, 319, 469,
    ),
    ('HancomEQN', 314): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 75, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 150, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 225, 225, 150, 150, 150, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 150, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450, 450, 319, -1, -1, -1, -1, -1, 146, 319, 469,
    ),
    ('HancomEQN', 283): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 75, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 150, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 225, 225, 150, 150, 150, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 150, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 375, 525, 300, 375, 317, -1, -1, -1, -1, -1, 161, 317, 467,
    ),
    ('HancomEQN', 252): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 225, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 75, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 150, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 225, 225, 150, 150, 150, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 150, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 300, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 375, 525, 300, 375, 241, -1, -1, -1, -1, -1, 102, 241, 391,
    ),
    ('HancomEQN', 220): (
        75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 1, 75, 75, 75, 75, 150, 150,
        75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 150, 75, 75, 75, 75, 75, 75,
        150, 150, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 150, 150, 75, 75, 75, 75, 150, 150, 75, 75,
        150, 150, 150, 150, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 150, 150, 75, 150, 150, 150, 150, 150, 75,
        150, 75, 150, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75,
        75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 150,
        150, 75, 75, 75, 75, 150, 75, 75, 150, 150, 150, 150, 75, 75, 150, 75, 150, 75, 75, 75, 150, 75, 75, 75,
        75, 75, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 75, 150, 150,
        150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 75, 75, 1, 75, 75, 75, 75, 75, 75, 150,
        75, 75, 75, 375, 525, 300, 375, 238, -1, -1, -1, -1, -1, 117, 238, 388,
    ),
    ('HYhwpEQ', 1600): (
        900, 825, 675, 900, 675, 825, 825, 900, 750, 900, 900, 600, 750, 900, 975, 900, 600, 450, 675, 450, 825,
        900, 525, 450, 1425, 1350, 975, 900, 825, 900, 825, 900, 750, 900, 750, 675, 750, 825, 600, 600, 975,
        900, 825, 900, 1200, 1275, 975, 975, 825, 975, 750, 750, 1275, 1275, 1200, 1125, 1200, 1125, 1275, 1200,
        1125, 1125, 1050, 1050, 1275, 1200, 1275, 1275, 600, 600, 825, 750, 1275, 1275, 1050, 1050, 1500, 1500,
        1275, 1275, 1275, 1200, 1125, 1050, 1275, 1200, 1200, 1125, 900, 1050, 1200, 1275, 1275, 1275, 1275,
        1200, 1725, 1575, 1275, 1125, 1275, 1125, 975, 1050, 825, 825, 825, 825, 825, 825, 825, 825, 825, 825,
        825, 825, 825, 825, 825, 825, 825, 825, 825, 825, 1050, 900, 825, 750, 675, 750, 825, 750, 600, 975,
        975, 975, 825, 750, 825, 975, 825, 975, 750, 900, 975, 1050, 1050, 975, 1275, 1275, 1050, 1350, 1200,
        1125, 1350, 1275, 750, 1425, 1125, 1575, 1350, 1200, 1275, 1350, 1050, 1275, 975, 975, 1125, 1350, 975,
        1275, 750, 975, 1050, 1650, 1275, 1350, 1275, 1650, 1650, 450, 1425, 1650, 1650, 1275, 1650, 1425, 1650,
        1650, 1275, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650,
        1650, 1650, 525, 1650, 1350, 1650, 675, 1650, 1650, 1650, 1650, 900, 825, 1650, 1650, 1650, 825, 1650,
        1650, 1650, 1650, 825, 1650, 1650, 1650, 825, 900, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650, 1650,
        1650, 1350, 825, 1650, 1650, 675, 675, 450, 450, 300, 300, 450, 450, 450, 450, 825, 1350, 750, 975, 975,
        2850, 3450, 2025, 2175, 2046, 1922, 825, 600, 600, 975, 1166, 2046, 2721,
    ),
    ('HYhwpEQ', 1088): (
        525, 525, 450, 600, 450, 525, 525, 600, 525, 600, 600, 375, 525, 600, 600, 600, 375, 300, 450, 300, 525,
        600, 300, 300, 900, 900, 600, 600, 525, 600, 525, 600, 450, 600, 450, 450, 525, 525, 375, 375, 600, 600,
        525, 600, 750, 825, 600, 600, 525, 600, 525, 450, 825, 825, 750, 675, 750, 675, 825, 750, 750, 675, 675,
        675, 825, 750, 825, 825, 375, 375, 525, 450, 825, 825, 675, 675, 975, 975, 825, 825, 825, 750, 750, 675,
        825, 750, 750, 675, 600, 675, 750, 825, 825, 825, 825, 750, 1050, 975, 825, 675, 825, 675, 675, 675,
        525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 525, 675,
        600, 525, 450, 450, 450, 525, 525, 375, 600, 600, 600, 525, 450, 525, 600, 525, 600, 450, 600, 600, 675,
        675, 675, 825, 825, 675, 900, 750, 750, 900, 825, 450, 900, 750, 1050, 825, 750, 825, 900, 675, 825,
        600, 600, 675, 900, 675, 825, 450, 600, 675, 1050, 825, 825, 825, 1050, 1050, 300, 900, 1050, 1050, 825,
        1050, 900, 1050, 1050, 825, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 1050, 300, 1050, 825, 1050, 450, 1050, 1050, 1050, 1050, 600, 525, 1050, 1050,
        1050, 525, 1050, 1050, 1050, 1050, 525, 1050, 1050, 1050, 525, 525, 1050, 1050, 1050, 1050, 1050, 1050,
        1050, 1050, 1050, 1050, 825, 525, 1050, 1050, 375, 375, 300, 300, 225, 225, 300, 300, 300, 300, 525,
        900, 525, 600, 600, 1875, 2325, 1425, 1500, 1415, -1, -1, -1, -1, -1, 817, 1415, 1940,
    ),
    ('HYhwpEQ', 740): (
        375, 375, 300, 375, 300, 375, 375, 375, 375, 375, 375, 300, 375, 375, 450, 375, 225, 225, 300, 225, 375,
        375, 225, 225, 675, 600, 450, 375, 375, 375, 375, 375, 300, 375, 375, 300, 375, 375, 300, 300, 450, 375,
        375, 375, 525, 600, 450, 450, 375, 450, 375, 375, 600, 600, 525, 525, 525, 525, 600, 525, 525, 525, 525,
        450, 600, 525, 600, 600, 300, 300, 375, 375, 600, 600, 450, 450, 675, 675, 600, 600, 600, 525, 525, 450,
        600, 525, 525, 525, 450, 450, 525, 600, 600, 600, 600, 525, 750, 750, 600, 525, 600, 525, 450, 450, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 450,
        375, 300, 300, 300, 375, 375, 300, 450, 450, 450, 375, 300, 375, 450, 375, 450, 300, 375, 450, 450, 525,
        450, 600, 600, 450, 600, 525, 525, 600, 600, 300, 675, 525, 750, 600, 525, 600, 600, 450, 600, 450, 450,
        525, 600, 450, 600, 375, 450, 525, 750, 600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750,
        750, 600, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 225, 750,
        600, 750, 300, 750, 750, 750, 750, 375, 375, 750, 750, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750,
        375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 600, 375, 750, 750, 300, 300, 225, 225, 150,
        150, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1350, 1650, 975, 1050, 944, -1, -1, -1, -1, -1, 537,
        944, 1319,
    ),
    ('HYhwpEQ', 700): (
        375, 375, 300, 375, 300, 375, 375, 375, 375, 375, 375, 300, 375, 375, 450, 375, 225, 225, 300, 225, 375,
        375, 225, 225, 675, 600, 450, 375, 375, 375, 375, 375, 300, 375, 375, 300, 375, 375, 300, 300, 450, 375,
        375, 375, 525, 600, 450, 450, 375, 450, 375, 375, 600, 600, 525, 525, 525, 525, 600, 525, 525, 525, 525,
        450, 600, 525, 600, 600, 300, 300, 375, 375, 600, 600, 450, 450, 675, 675, 600, 600, 600, 525, 525, 450,
        600, 525, 525, 525, 450, 450, 525, 600, 600, 600, 600, 525, 750, 750, 600, 525, 600, 525, 450, 450, 375,
        375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 375, 450, 450,
        375, 300, 300, 300, 375, 375, 300, 450, 450, 450, 375, 300, 375, 450, 375, 450, 300, 375, 450, 450, 525,
        450, 600, 600, 450, 600, 525, 525, 600, 600, 300, 600, 525, 750, 600, 525, 600, 600, 450, 600, 450, 450,
        525, 600, 450, 600, 375, 450, 525, 750, 600, 600, 600, 750, 750, 225, 600, 750, 750, 600, 750, 600, 750,
        750, 600, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 225, 750,
        600, 750, 300, 750, 750, 750, 750, 375, 375, 750, 750, 750, 375, 750, 750, 750, 750, 375, 750, 750, 750,
        375, 375, 750, 750, 750, 750, 750, 750, 750, 750, 750, 750, 600, 375, 750, 750, 300, 300, 225, 225, 150,
        150, 225, 225, 225, 225, 375, 600, 375, 450, 450, 1200, 1575, 900, 900, 867, 869, 375, 300, 300, 450,
        482, 867, 1167,
    ),
    ('HYhwpEQ', 503): (
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 150, 150, 150, 150, 225,
        225, 150, 150, 375, 375, 300, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 150, 150, 225, 225,
        225, 225, 300, 375, 225, 225, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 375, 300, 300, 300, 300,
        300, 375, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 375, 375, 375, 375, 375, 300, 300, 300,
        375, 300, 300, 300, 225, 300, 300, 375, 375, 375, 375, 300, 450, 450, 375, 300, 375, 300, 300, 300, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 225,
        225, 225, 150, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 300,
        300, 375, 375, 300, 375, 300, 300, 375, 375, 225, 375, 300, 450, 375, 300, 375, 375, 300, 375, 300, 225,
        300, 375, 300, 375, 225, 225, 300, 450, 375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450,
        450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 150, 450,
        375, 450, 150, 450, 450, 450, 450, 225, 225, 450, 450, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450,
        225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 375, 225, 450, 450, 150, 150, 150, 150, 75,
        75, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675, 675, 705, -1, -1, -1, -1, -1, 428, 705,
        930,
    ),
    ('HYhwpEQ', 476): (
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 150, 150, 150, 150, 225,
        225, 150, 150, 375, 375, 300, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 150, 225, 225,
        225, 225, 300, 375, 225, 300, 225, 300, 225, 225, 375, 375, 300, 300, 300, 300, 375, 300, 300, 300, 300,
        300, 375, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 450, 450, 375, 375, 375, 300, 300, 300,
        375, 300, 300, 300, 225, 300, 300, 375, 375, 375, 375, 300, 450, 450, 375, 300, 375, 300, 300, 300, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 225,
        225, 225, 150, 225, 225, 225, 150, 225, 300, 300, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 300,
        300, 375, 375, 300, 375, 300, 300, 375, 375, 225, 375, 300, 450, 375, 300, 375, 375, 300, 375, 300, 225,
        300, 375, 300, 375, 225, 225, 300, 450, 375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450,
        450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 150, 450,
        375, 450, 225, 450, 450, 450, 450, 225, 225, 450, 450, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450,
        225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 375, 225, 450, 450, 150, 150, 150, 150, 75,
        75, 150, 150, 150, 150, 225, 375, 225, 225, 225, 825, 1050, 675, 675, 554, -1, -1, -1, -1, -1, 292, 554,
        779,
    ),
    ('HYhwpEQ', 377): (
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 225, 225, 150, 150, 150, 150, 225,
        225, 150, 150, 375, 375, 300, 225, 225, 225, 225, 225, 225, 225, 225, 150, 225, 225, 150, 150, 225, 225,
        225, 225, 300, 375, 225, 225, 225, 225, 225, 225, 375, 375, 300, 300, 300, 300, 375, 300, 300, 300, 300,
        300, 375, 300, 375, 375, 150, 150, 225, 225, 375, 375, 300, 300, 375, 375, 375, 375, 375, 300, 300, 300,
        375, 300, 300, 300, 225, 300, 300, 375, 375, 375, 375, 300, 450, 450, 375, 300, 375, 300, 300, 300, 225,
        225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 300, 225,
        225, 225, 150, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 225, 225, 300, 300, 300,
        300, 375, 375, 300, 375, 300, 300, 375, 375, 225, 375, 300, 450, 375, 300, 375, 375, 300, 375, 300, 225,
        300, 375, 300, 375, 225, 225, 300, 450, 375, 375, 375, 450, 450, 150, 375, 450, 450, 375, 450, 375, 450,
        450, 375, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 150, 450,
        375, 450, 150, 450, 450, 450, 450, 225, 225, 450, 450, 450, 225, 450, 450, 450, 450, 225, 450, 450, 450,
        225, 225, 450, 450, 450, 450, 450, 450, 450, 450, 450, 450, 375, 225, 450, 450, 150, 150, 150, 150, 75,
        75, 150, 150, 150, 150, 225, 375, 225, 225, 225, 675, 825, 525, 600, 473, -1, -1, -1, -1, -1, 266, 473,
        623,
    ),
    ('HYhwpEQ', 346): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 300, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 150, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 150, 225, 150, 150, 225, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 75, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 150, 300, 300, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 150, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450, 450, 470, -1, -1, -1, -1, -1, 280, 470, 620,
    ),
    ('HYhwpEQ', 324): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 300, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 150, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 150, 225, 150, 150, 225, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 75, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 150, 300, 300, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 150, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450, 450, 394, -1, -1, -1, -1, -1, 216, 394, 544,
    ),
    ('HYhwpEQ', 314): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 300, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 150, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 150, 225, 150, 150, 225, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 75, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 150, 300, 300, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 150, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 675, 825, 450, 450, 394, -1, -1, -1, -1, -1, 221, 394, 544,
    ),
    ('HYhwpEQ', 283): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 300, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 150, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 150, 225, 150, 150, 225, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 75, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 150, 300, 300, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 150, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 375, 525, 300, 375, 392, -1, -1, -1, -1, -1, 236, 392, 542,
    ),
    ('HYhwpEQ', 252): (
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 75, 150, 75, 150,
        150, 75, 75, 300, 225, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150,
        150, 150, 225, 225, 150, 150, 150, 150, 150, 150, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 225, 75, 150, 150, 150, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 225, 225,
        225, 225, 225, 225, 150, 225, 225, 225, 225, 225, 225, 225, 300, 300, 225, 225, 225, 225, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 150,
        150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 225, 225,
        150, 225, 225, 150, 225, 225, 225, 225, 225, 150, 225, 225, 300, 225, 225, 225, 225, 225, 225, 150, 150,
        225, 225, 150, 225, 150, 150, 225, 300, 225, 225, 225, 300, 300, 75, 225, 300, 300, 225, 300, 225, 300,
        300, 225, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 75, 300,
        225, 300, 150, 300, 300, 300, 300, 150, 150, 300, 300, 300, 150, 300, 300, 300, 300, 150, 300, 300, 300,
        150, 150, 300, 300, 300, 300, 300, 300, 300, 300, 300, 300, 225, 150, 300, 300, 150, 150, 75, 75, 75,
        75, 75, 75, 75, 75, 150, 225, 150, 150, 150, 375, 525, 300, 375, 316, -1, -1, -1, -1, -1, 177, 316, 391,
    ),
    ('HYhwpEQ', 220): (
        75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 150,
        150, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 150, 75, 75, 75, 75,
        75, 75, 150, 150, 75, 75, 75, 75, 150, 75, 75, 75, 75, 75, 150, 75, 150, 150, 75, 75, 75, 75, 150, 150,
        75, 75, 150, 150, 150, 150, 150, 75, 75, 75, 150, 75, 75, 75, 75, 75, 75, 150, 150, 150, 150, 75, 150,
        150, 150, 75, 150, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75,
        75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75, 75,
        150, 150, 75, 150, 75, 75, 150, 150, 75, 150, 75, 150, 150, 75, 150, 150, 75, 150, 75, 75, 75, 150, 75,
        150, 75, 75, 75, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 150, 75,
        150, 150, 150, 150, 75, 75, 150, 150, 150, 75, 150, 150, 150, 150, 75, 150, 150, 150, 75, 75, 150, 150,
        150, 150, 150, 150, 150, 150, 150, 150, 150, 75, 150, 150, 75, 75, 75, 75, 1, 1, 75, 75, 75, 75, 75,
        150, 75, 75, 75, 375, 525, 300, 375, 313, -1, -1, -1, -1, -1, 192, 313, 388,
    ),
}

#: The equation fonts whose glyph advances were measured.
_SAVED_FONTS = ("HancomEQN", "HYhwpEQ")

_PIXEL = 75
_SCRIPT_PERCENT = 68
_SCRIPT = _SCRIPT_PERCENT / 100
_COLUMN = {key: index for index, key in enumerate(_SAVED_KEYS)}
_SAVED_SIZES = (700, 800, 900, 1000, 1100, 1200, 1600)

# Advances in pixels at base sizes with no row in _SAVED_WIDTHS, for the few glyphs measured there (#973):
# HYhwpEQ from equation_hancom_2024_followup_boxes.json, HancomEQN (and ``alpha``) from
# equation_hancom_2024_issue_1014_973.json. In every row of _SAVED_WIDTHS from 700 up, circ takes the logical
# size and each digit half of it, and the sweeps confirm the digit advance with 12345. Subtract circ and the
# two binary gaps from f circ f and divide by two for f.
_LINE_PIXELS: dict[str, dict[int, dict[str, int]]] = {
    "HYhwpEQ": {
        500: {"a": 3, "f": 3, "W": 6, "omega": 4, "alpha": 4},
        600: {"a": 4, "f": 4, "W": 8, "omega": 5, "alpha": 5},
        1300: {"a": 10, "f": 10, "W": 18, "omega": 11, "alpha": 12},
        1400: {"a": 10, "f": 10, "W": 18, "omega": 11, "alpha": 12},
        1500: {"a": 11, "f": 11, "W": 21, "omega": 12, "alpha": 13},
        1800: {"a": 13, "f": 13, "W": 25, "omega": 15, "alpha": 15},
        2000: {"a": 14, "f": 14, "W": 27, "omega": 16, "alpha": 17},
        2400: {"a": 17, "f": 17, "W": 33, "omega": 20, "alpha": 20},
    },
    "HancomEQN": {
        500: {"a": 3, "f": 3, "W": 6, "omega": 4, "alpha": 3},
        600: {"a": 4, "f": 4, "W": 8, "omega": 5, "alpha": 4},
        1300: {"a": 9, "f": 10, "W": 18, "omega": 11, "alpha": 10},
        1400: {"a": 9, "f": 10, "W": 18, "omega": 11, "alpha": 10},
        1500: {"a": 10, "f": 11, "W": 20, "omega": 12, "alpha": 11},
        1800: {"a": 12, "f": 13, "W": 24, "omega": 15, "alpha": 13},
        2000: {"a": 13, "f": 14, "W": 26, "omega": 16, "alpha": 14},
        2400: {"a": 16, "f": 17, "W": 32, "omega": 20, "alpha": 17},
    },
}

#: Upright function names, as spelled (``Sin`` and ``SIN`` are italic letters).
_SAVED_FUNCTIONS = ("arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "sin", "cos", "tan", "cot", "sec", "csc",
              "log", "ln", "lg", "exp", "det", "dim", "gcd", "max", "min", "mod")
_FUNCTION_SET = frozenset(_SAVED_FUNCTIONS)
#: The only spellings with a capital that are still the function, drawn upright as spelled.
_CASED_FUNCTIONS = frozenset({"Exp", "EXP", "Ln"})
_BINARY = frozenset({"+", "-", "times", "div", "+-", "-+", "!=", "neq", "ne", "approx", "sim", "simeq", "equiv", "cong",
                     "notin", "circ", "bullet", "ast", "star", "=="})
_SAVED_RELATIONS = frozenset({"=", "<", ">", "<=", ">=", "leq", "geq", "LEQ", "GEQ", "le", "ge", "subset", "supset", "subseteq",
                        "supseteq", "cdots", "ldots", "vdots", "ddots", ":"})
#: Signs drawn with no room of their own on either side.
_SAVED_SIGNS = frozenset({"->", "cdot", "in", "ni", "exists", "nabla", "inf", "rarrow", "larrow", "lrarrow", "RARROW",
                    "LARROW", "LRARROW", "therefore", "because", "angle", "triangle", "bot", "emptyset", "uparrow",
                    "downarrow", "propto", "oplus", "otimes", "partial", "hbar", "ell", "cap", "cup", "deg",
                    "dagger", "parallel", "infty", "LINE", "vert", "|", ".", ";", "!", "/", "%", "?"})
#: A token and the key its width is stored under, where they differ.
_KEY = {"<=": "leq", ">=": "geq", "LEQ": "leq", "GEQ": "geq", "le": "leq", "ge": "geq", "ne": "neq", "!=": "neq", "prime": "'", "deg": "DEG",
        "LINE": "|", "vert": "|", "LBRACE": "lbrace", "RBRACE": "rbrace"}
_BAR_ACCENTS = frozenset({"overline", "bar", "vec", "dyad", "underline", "under"})
_PLAIN_ACCENTS = frozenset({"hat", "tilde", "dot", "ddot", "check", "acute", "grave", "arch"})
#: The accents no wider than a dot: over a narrow letter their box was not measured.
_DOT_ACCENTS = frozenset({"dot", "ddot", "acute", "grave"})
_SAVED_GREEK_LOWER = ("alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda",
                "mu", "nu", "xi", "omicron", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega")
_SAVED_GREEK_UPPER = frozenset(name.upper() for name in _SAVED_GREEK_LOWER)
_SAVED_GREEK = frozenset(_SAVED_GREEK_LOWER) | _SAVED_GREEK_UPPER | {"varepsilon", "vartheta", "varphi"}
_LIMITS = frozenset({"lim", "Lim"})
_FONT_UPRIGHT = frozenset({"rm", "Rm", "RM"})
_FONT_ITALIC = frozenset({"it", "It", "IT"})
#: Names Hangul 2024 drew as their letters although python-hwpx reads them as a symbol.
_LETTER_WORDS = frozenset({"pm", "mp", "perp"})
#: Names python-hwpx's reader takes for letters although Hangul draws a sign for them.
_OTHER_NAMES = frozenset({"line", "diamond", "divide", "nsubset", "nsupset", "rsub", "lsub", "iint", "iiint", "forall"})
#: What a ``^`` or ``_`` may be attached to.
#: The deepest script the saved box follows: a script of a script of a script (#1014).
_DEEPEST_SCRIPT = 3
_SCRIPT_BASES = frozenset({"ord", "digit", "func", "group", "struct", "lr", "close", "lim", "bigop", "int", "thin", "space"})
_AS_SPELLED = frozenset({"Lim", "Liminf", "Limsup"})


#: Names with a width of their own here, whatever python-hwpx's reader makes of them (``ALPHA`` is one glyph).
_MODELLED = (_BINARY | _SAVED_RELATIONS | _SAVED_SIGNS | _SAVED_GREEK | _BAR_ACCENTS | _PLAIN_ACCENTS | _LIMITS
             | {"liminf", "Liminf", "limsup", "Limsup", "sum", "prod", "int", "oint", "dint", "sqrt", "root", "of", "over",
                "LEFT", "left", "RIGHT", "right", "lbrace", "rbrace", "LBRACE", "RBRACE", "prime"})


class _Unmodelled(Exception):
    """The script has something whose width was not checked against Hangul."""


class _SavedItem:
    """One thing on a row: its width, and its box as (above, below) the baseline when that is known.
    ``sup`` and ``sub`` are 0 unless it, or something in it on the same row, carries such a script: then the
    size of the smallest one of that kind standing on another (``x ^{y ^{z}}`` has the size of ``z``)."""

    __slots__ = ("kind", "name", "width", "box", "sup", "sub")

    def __init__(self, kind: str, width: float, name: str = "", box: tuple[float, float] | None = None) -> None:
        self.kind, self.width, self.name = kind, width, name
        self.box = box
        self.sup = self.sub = 0

    @property
    def tall(self) -> float:
        return self.box[0] + self.box[1] if self.box else 0.0


def _line_above(size: int, height: int) -> float:
    """How far the baseline is below the top of a glyph's box *height* high at *size*: the glyph's own
    0.855 of the size, with the box centred on the glyph (measured at 93 sizes from 300 to 2400)."""

    return (171 * size // 100 + height - size - (1 if height < size else 0)) / 2


#: By base size: the height of the box of ``lim``, of ``sum`` and ``prod`` and of an integral sign, and how
#: far a root sign over plain letters stops above the bottom of their line. Hangul 2024 saved them so; no
#: rule was found across sizes.
_TALL_SIGNS = {
    700: (824.0, 956.25, 1345.0, 2.0),
    800: (974.0, 1068.75, 1484.0, 6.0),
    900: (1050.0, 1237.5, 1698.0, 0.0),
    1000: (1200.0, 1350.0, 1911.0, 2.0),
    1100: (1350.0, 1462.5, 2050.0, 9.0),
    1200: (1424.0, 1631.25, 2264.0, 0.0),
    1600: (1950.0, 2137.5, 3043.0, 2.0),
}
#: By script size: the height of the box of ``sum`` and ``prod`` in an integral's limit, worked out from
#: the heights Hangul 2024 saved for integrals with such a limit (#1077). Like the base sizes in
#: ``_TALL_SIGNS``, each is a whole multiple of 56.25 (11, 13, 15, 16, 18, 20 and 26); no rule was found
#: across sizes.
_SCRIPT_SUMS = {
    476: 618.75,
    544: 731.25,
    612: 843.75,
    680: 900.0,
    748: 1012.5,
    816: 1125.0,
    1088: 1462.5,
}
#: Signs Hangul 2024 on Windows saved in a box higher than a line when the font is HYhwpEQ (1200, 1350 and
#: 1500 at 1000, 1100 and 1200), while a document saved elsewhere has them one line high
#: (``equation_prime_keyword.hwpx``): they seem to come from another font. Their height is left alone.
_BORROWED_SIGNS = frozenset({"'", "prime", "\u2033", "in", "ni", "dagger", "triangle", "ldots"})
#: Saved in such a higher box in HancomEQN as well (825 at 700, 1950 at 1600).
_HIGHER_SIGNS = frozenset({"parallel"})
_AXIS = 0.361  # a fraction's rule, and the middle of ``lim``, above the baseline, in sizes
_SUPERSCRIPT = 0.605  # a superscript's baseline below the top of its base, in the script's sizes
_SUBSCRIPT = 0.15505  # a subscript's baseline below the bottom of its base
_FRACTION_ROOM = 0.15  # between the rule and each part, in sizes
_INTEGRAL_AXIS = 0.305  # the middle of an integral sign above the baseline, in sizes


def _is_letter(token: str) -> bool:
    return len(token) == 1 and token.isascii() and token.isalpha()


_DOUBLE_PRIME = "\u2033"
#: What Hangul 2024 saved for a double prime alone, by font and size (#1014). It is not two primes wide.
_DOUBLE_PRIME_WIDTHS: dict[str, dict[int, int]] = {
    "HancomEQN": {
        220: 75, 252: 150, 283: 150, 314: 150, 324: 150, 346: 150, 370: 150, 377: 150, 416: 150, 462: 150,
        476: 150, 503: 150, 509: 150, 544: 225, 555: 225, 612: 225, 680: 300, 700: 300, 740: 300, 748: 300,
        800: 300, 816: 300, 900: 375, 1000: 450, 1088: 450, 1100: 450, 1200: 450, 1600: 675,
    },
    "HYhwpEQ": {
        220: 75, 252: 75, 283: 75, 314: 75, 324: 75, 346: 75, 370: 75, 377: 150, 416: 150, 462: 150,
        476: 150, 503: 150, 509: 150, 544: 150, 555: 150, 612: 150, 680: 225, 700: 225, 740: 225, 748: 225,
        800: 225, 816: 225, 900: 225, 1000: 300, 1088: 300, 1100: 300, 1200: 300, 1600: 450,
    },
}


def _with_double_primes(script: str) -> str:
    """*script* with each two primes written together as the one double prime Hangul draws for them,
    pairing from the left: three together are a double prime and a prime. Primes set apart by a space
    stay two, and so do those in quoted text (#1014)."""

    if "''" not in script:
        return script
    out: list[str] = []
    quoted = False
    index = 0
    while index < len(script):
        ch = script[index]
        if ch == '"':
            quoted = not quoted
        elif ch == "'" and not quoted and script.startswith("''", index):
            out.append(_DOUBLE_PRIME)
            index += 2
            continue
        out.append(ch)
        index += 1
    return "".join(out)


def _saved_tokens(script: str) -> list[str]:
    """*script* as tokens, with the function names Hangul reads out of letters marked by a leading NUL."""

    if "<<" in script or ">>" in script:  # one sign in Hangul, two tokens for the reader
        raise _Unmodelled("<<")
    tokens = _tokenize(_with_double_primes(script), _AS_SPELLED)
    out: list[str] = []
    index = 0
    after_word = False  # the token before was a word read as its letters
    while index < len(tokens):
        token = tokens[index]
        if index and tokens[index - 1] in ("limsup", "Limsup") and token.isascii() and token.isalnum():
            # ``limsup`` takes the whole word or number after it (``limsup WWWW``), not its first character.
            following = tokens[index + 1] if index + 1 < len(tokens) else ""
            if following.isascii() and following.isalnum() and (
                following[:1].isdigit() != token[:1].isdigit() or len(following) > 1 < len(token)
            ):
                # ``a1`` is one word to Hangul and two tokens here; a second word was saved narrower than
                # its letters (``limsup abc def``). Neither can be told apart here: left to the estimate.
                raise _Unmodelled(token)
            if len(token) > 1 and (token.isdigit() or _keyword(token, _AS_SPELLED) is None):
                out.extend(("{", *token, "}"))
                index += 1
                after_word = False
                continue
        if _is_letter(token):
            # Letters set apart that start with a function name are the function: ``s i n x`` is sin x,
            # ``E x p x`` exp x. A run that does not start with one is its letters (``x s i n x``).
            end = index
            while end < len(tokens) and _is_letter(tokens[end]):
                end += 1
            run = "".join(tokens[index:end])
            start = 0
            for name in _SAVED_FUNCTIONS:
                if run.startswith(name) or run[:len(name)] in _CASED_FUNCTIONS and run[:len(name)].lower() == name:
                    if after_word:  # not measured
                        raise _Unmodelled(run)
                    out.append("\x00" + run[:len(name)])
                    start = len(name)
                    break
            out.extend(run[start:])
            index = end
            after_word = False
            continue
        after_word = False
        if token.startswith('"'):
            out.append("\x01" + token.strip('"'))  # quoted text is drawn as its characters
        elif token in _FUNCTION_SET or token in _CASED_FUNCTIONS:
            out.append("\x00" + token)  # drawn upright in the letters as spelled
        elif token in _MODELLED or token in _FONT_SWITCHES:
            out.append(token)
        elif token[:1].isdigit() or token[:1] == ".":
            out.extend(token)
        elif token.isalpha() and not token.isascii():
            if not all("가" <= ch <= "힣" for ch in token):
                raise _Unmodelled(token)
            out.extend(token)
        elif token.isalpha() and (token in _LETTER_WORDS or _keyword(token, _AS_SPELLED) is None):
            if token[:3].lower() in ("sup", "sub") or token.lower() in _OTHER_NAMES:
                raise _Unmodelled(token)  # ``sup`` and ``sub`` are the script operators in Hangul
            if len(token) > 1 and out and out[-1] in ("^", "_"):
                # Right after a script sign the whole word is the script: ``int_lower_at`` was saved
                # as ``int _{lower} _{at}`` (#973).
                out.extend(("{", *token, "}"))
            else:
                out.extend(token)  # an ordinary word is its letters
            after_word = True
        else:
            out.append(token)
        index += 1
    return out


class _SavedBox:
    def __init__(self, font: str, base_unit: int, tokens: list[str]) -> None:
        self._font, self._bu = font, base_unit
        self._tokens, self._pos = tokens, 0
        self._upright = False
        self._fractions = 0
        #: The kind of the base-size item whose scripts are being read, "" outside them.
        self._script_base = ""
        #: Whether the row has a space or an upright letter by a font switch: a one-line box is then at
        #: least as high as the base size.
        self.full_line = False
        #: False once something stands on the row whose height was not worked out from Hangul's boxes.
        self.heights = True
        #: The whole equation as (above, below) its baseline, after :meth:`measure`.
        self.box: tuple[float, float] | None = None

    # -- heights -------------------------------------------------------------------------------------------
    def _line(self, level: int, space: bool = False) -> tuple[float, float]:
        """A glyph's box at *level* as (above, below) the baseline: the size to the pixel. A *space* or a
        font switch is as high as the size itself."""
        size = self._box_size(level)
        height = size if space else _line_height(size, False)
        above = _line_above(size, height)
        return above, height - above

    def _middle(self, level: int) -> float:
        """The middle of a glyph's box at *level*, above the baseline."""
        above, below = self._line(level)
        return (above - below) / 2

    def _unknown(self) -> tuple[float, float] | None:
        """Note that a height here was not worked out; the box of that part is ``None``."""
        self.heights = False
        return None

    def _extent(self, items: list[_SavedItem], level: int, full: bool = False) -> tuple[float, float] | None:
        boxes = [item.box for item in items if item.box is not None]
        if any(item.box is None for item in items) or not boxes:
            return self._unknown()
        if full:
            boxes.append(self._line(level, space=True))
        return max(box[0] for box in boxes), max(box[1] for box in boxes)

    def _joined(self, items: list[_SavedItem], level: int, kind: str = "row") -> _SavedItem:
        """*items* as one item: their width with the gaps, and the box around them."""
        outer, self.full_line = self.full_line, False
        width = self._join(items, level)
        spaced, self.full_line = self.full_line, outer or self.full_line
        row = _SavedItem(kind, width, box=self._extent(items, level, spaced))
        # Only what the row ends with counts: ``a ^{( b ^{2} )}`` was saved like a plain superscript.
        row.sup, row.sub = (items[-1].sup, items[-1].sub) if items else (0, 0)
        return row

    def _script_box(self, base: _SavedItem, upper: _SavedItem | None, lower: _SavedItem | None,
                    level: int) -> tuple[float, float] | None:
        """The box of *base* with its scripts.

        Measured: a superscript's baseline is 0.605 of its size below the top of the base, and its bottom
        no lower than the middle of the base. A subscript's baseline is 0.155 of its size below the bottom
        of the base, and its top no higher than the middle of the base. A script that has such a script
        itself stands further out: the middle of its row a quarter of the inner script's size below the top
        (a fifth above the bottom); of three or four standing on one another, the size of the smallest
        (#1014). Where the base has both scripts, the superscript decides for the two: under a superscript
        that has one itself the subscript stands out as far as if it had one of that size, and under a plain
        superscript a subscript with its own stays where a plain one is. Limits sit whole over and under a
        ``sum`` or ``lim``. Those of an integral sign have the middle of their row at the sign's top and bottom,
        but neither goes past the height of the base's fraction rule: a fraction in a fraction stands further
        out (#1072)."""
        if base.box is None or any(part is not None and part.box is None for part in (upper, lower)):
            return self._unknown()
        above, below = base.box
        if base.kind in ("lim", "bigop"):
            return above + (upper.tall if upper else 0.0), below + (lower.tall if lower else 0.0)
        script = self._box_size(level + 1)
        if base.kind == "int":
            script_middle, axis = self._middle(level + 1), _AXIS * self._bu
            top, bottom = above, below
            if upper is not None and upper.box is not None:
                top = max(above + upper.box[0] - script_middle - 0.25, axis + upper.tall)
            if lower is not None and lower.box is not None:
                bottom = max(below + lower.box[1] + script_middle + 0.25, lower.tall - axis)
            return top, bottom
        middle, script_middle = (above - below) / 2, self._middle(level + 1)
        top, bottom = above, below
        nested_sub = lower.sub if lower is not None else 0
        if upper is not None and lower is not None:
            nested_sub = upper.sup
        if upper is not None and upper.box is not None:
            rise = above - (0.25 * upper.sup + script_middle if upper.sup else _SUPERSCRIPT * script)
            top = max(top, max(rise, middle + upper.box[1]) + upper.box[0])
        if lower is not None and lower.box is not None:
            drop = below + (script_middle - 0.2 * nested_sub if nested_sub else _SUBSCRIPT * script)
            bottom = max(bottom, max(drop, lower.box[0] - middle) + lower.box[1])
        return top, bottom

    def _tall_sign(self, kind: str, level: int) -> tuple[float, float] | None:
        """The box of ``lim``, a ``sum`` (also at script size in an integral's limit) or an integral sign:
        higher than a line."""
        if level:
            if level == 1 and kind == "bigop" and self._script_base == "int":
                height = _SCRIPT_SUMS.get(self._box_size(level))
                if height is not None:
                    above = self._middle(level) + height / 2
                    return above, height - above
            return self._unknown()
        sizes = _TALL_SIGNS.get(self._bu)
        if sizes is None:
            return self._unknown()
        if kind == "lim":
            above = sizes[0] / 2 + _AXIS * self._bu
            return above, sizes[0] - above
        if kind == "bigop":
            above = self._middle(0) + sizes[1] / 2
            return above, sizes[1] - above
        above = sizes[2] / 2 + _INTEGRAL_AXIS * self._bu
        return above, sizes[2] - above

    # -- sizes ---------------------------------------------------------------------------------------------
    def _size(self, level: int) -> int:
        """Script size for logical pixels and spacing, truncating at each step (#973)."""
        size = self._bu
        for _ in range(level):
            size = size * _SCRIPT_PERCENT // 100
        return size

    def _box_size(self, level: int) -> int:
        """Rounded size used for the measured glyph tables and vertical geometry.

        At 1100 the second-level row was measured at 509. Using 508 for the box as well
        would put the bottom of x _ {x _ {0}} at 1560 instead of Hangul's 1559.
        """
        return round(self._bu * _SCRIPT ** level)

    def _logical(self, level: int) -> int:
        """Hangul's logical size in pixels: the size in 1.5 pt steps, doubled ``[rhwp]``."""
        # Halves go down: 525, 825 and 1125 are still 6, 10 and 14 pixels (``a`` measured at 93 sizes).
        return max(2, (self._size(level) + 74) // 150 * 2)

    def _unit(self, level: int) -> float:
        """What a gap is in proportion to: the base size, or a script's size to the half point."""
        return self._bu if level == 0 else round(self._bu * _SCRIPT ** level / 50) * 50

    def _thin(self, level: int) -> float:
        return math.floor(self._bu * _SCRIPT ** level / 8)

    def _stored(self, key: str, level: int) -> float | None:
        row = _SAVED_WIDTHS.get((self._font, self._box_size(level)))
        if row is None:
            extra = _LINE_PIXELS[self._font].get(self._bu)
            if not level and extra is not None:
                if key == "circ":
                    return self._logical(0) * _PIXEL
                if key.isascii() and key.isdigit():
                    return self._logical(0) // 2 * _PIXEL
                pixels = extra.get(key)
                if pixels is not None:
                    return pixels * _PIXEL
            if level > 2:
                return None  # no row was measured that small: scaled from the base size (see _width)
            raise _Unmodelled(f"level {level}")
        column = _COLUMN.get(key)
        if column is None or row[column] < 0:
            return None
        return row[column]

    def _width(self, key: str, level: int) -> float:
        """What Hangul saved for *key* alone at this size; a sign not measured there is scaled from the base
        size by the logical sizes."""
        key = _KEY.get(key, key)
        width = self._stored(key, level)
        if width is not None:
            return width
        base = self._stored(key, 0) if level else None
        if base is None:
            raise _Unmodelled(key)
        return math.floor(base / _PIXEL * self._logical(level) / self._logical(0) + 0.5) * _PIXEL

    def _letter(self, ch: str, level: int, upright: bool | None = None) -> float:
        return self._width("rm " + ch if (self._upright if upright is None else upright) else ch, level)

    def _character(self, ch: str, level: int) -> float:
        """One character of quoted text: drawn like the same character outside the quotes."""
        if ch.isascii() and ch.isalnum():
            return self._letter(ch, level)
        if "가" <= ch <= "힣" and level == 0:
            return self._logical(level) * _PIXEL
        if ch == "%":
            return self._width(ch, level)
        raise _Unmodelled(ch)

    # -- reading -------------------------------------------------------------------------------------------
    def _peek(self) -> str | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _next(self) -> str | None:
        token = self._peek()
        if token is not None:
            self._pos += 1
        return token

    def measure(self) -> int:
        row = self._row(0, (), 0)
        if self._peek() is not None:
            raise _Unmodelled(self._peek() or "")
        self.box = row.box if self.heights else None
        return math.floor(row.width + 0.5)

    def _row(self, level: int, stops: tuple[str, ...], depth: int) -> _SavedItem:
        return self._joined(self._items(level, stops, depth), level)

    def _items(self, level: int, stops: tuple[str, ...], depth: int) -> list[_SavedItem]:
        if depth > MAX_GROUP_DEPTH:
            raise _Unmodelled("depth")
        items: list[_SavedItem] = []
        while True:
            token = self._peek()
            if token is None or token in stops:
                break
            self._next()
            if token in ("^", "_"):
                if not items or items[-1].kind not in _SCRIPT_BASES:
                    raise _Unmodelled(token)
                items.append(self._scripts(items.pop(), token, level, depth))
            elif token == "over":
                if not items or items[-1].kind in ("bin", "rel", "open", "comma", "thin", "space", "switch"):
                    raise _Unmodelled(token)
                numerator = items.pop()
                denominator = self._operand(level, depth)
                unit = self._bu * _SCRIPT ** level
                self._fractions += 1
                # Measured: the rule is 0.361 of the size above the baseline, 0.15 from each part.
                box = None
                if numerator.box is None or denominator.box is None:
                    self._unknown()
                else:
                    box = (numerator.tall + (_FRACTION_ROOM + _AXIS) * unit,
                           denominator.tall + (_FRACTION_ROOM - _AXIS) * unit)
                # [rhwp] [kordoc]: the wider part and half an em; measured here: never narrower than an em.
                items.append(_SavedItem(
                    "frac", max(max(numerator.width, denominator.width) + 0.5 * unit, unit), box=box
                ))
            elif token == "{":
                # Braces only hold a script's base or a fraction's part together. Otherwise what is in
                # them stands in the row as if they were not there: ``a = {} - b`` is ``a = - b``,
                # ``a {+} b`` is ``a + b`` and ``{a} ( b )`` is ``a ( b )``.
                inner = self._items(level, ("}",), depth + 1)
                if self._next() != "}":
                    raise _Unmodelled("{")
                if self._peek() in ("^", "_", "over"):
                    items.append(self._joined(inner, level, "group"))
                else:
                    items.extend(inner)
            else:
                item = self._item(token, level, depth)
                if item is not None:
                    items.append(item)
        return items

    def _operand(self, level: int, depth: int) -> _SavedItem:
        """What ``over``, ``sqrt`` or an accent takes: a group or one glyph, with its scripts."""
        token = self._next()  # a font switch right here (``sqrt rmA``) was not measured
        if token is None or not (token == "{" or _is_letter(token) or token.isdigit() or token in _SAVED_GREEK):
            raise _Unmodelled(token or "end")
        item = self._item(token, level, depth)
        if item is None:
            raise _Unmodelled(token)
        while self._peek() in ("^", "_"):
            item = self._scripts(item, self._next() or "^", level, depth)
        return item

    def _group(self, level: int, depth: int) -> _SavedItem:
        row = self._row(level, ("}",), depth + 1)
        if self._next() != "}":
            raise _Unmodelled("{")
        row.kind = "group"
        return row

    def _script_argument(self, level: int, depth: int) -> _SavedItem:
        if level > _DEEPEST_SCRIPT:
            raise _Unmodelled("script")
        token = self._next()
        if token == "{":
            return self._group(level, depth)
        # Without braces the script is the next glyph: ``x^2``. After a font switch (``x^rmA``) Hangul 2024
        # saved the letter on the line, not in the script; that is left to the estimate.
        if token is None or not (_is_letter(token) or (len(token) == 1 and token.isdigit()) or token in _SAVED_GREEK):
            raise _Unmodelled("script")
        item = self._item(token, level, depth)
        return item if item is not None else _SavedItem("row", 0.0)

    def _scripts(self, base: _SavedItem, operator: str, level: int, depth: int) -> _SavedItem:
        if level == 0:
            self._script_base = base.kind
        rows = {operator: self._script_argument(level + 1, depth)}
        widths = {operator: rows[operator].width}
        following = self._peek()
        if following in ("^", "_") and following != operator:
            self._next()
            rows[following] = self._script_argument(level + 1, depth)
            widths[following] = rows[following].width
        if level == 0:
            self._script_base = ""
        while self._peek() == operator:  # ``x ^{2} ^{3}``: the second one scripts the first
            self._next()
            widths[operator] += self._script_argument(level + 2, depth).width
            self._unknown()  # how high that stands was not measured
        if self._peek() in ("^", "_"):
            raise _Unmodelled("scripts")
        upper, lower = widths.get("^"), widths.get("_")
        widest = max(upper or 0.0, lower or 0.0)
        if base.name == "liminf":  # ``liminf _{n}``: the script is the infinity sign's
            base.box = self._unknown()
        box = self._script_box(base, rows.get("^"), rows.get("_"), level)
        if base.kind == "close":  # ``( x ) ^{2}``: the bracket keeps its gap to what is before it
            item = _SavedItem("close", base.width + widest, "scripted", box)
        elif base.kind in ("lim", "bigop"):  # the limits sit under and over the word or sign
            return _SavedItem(base.kind, max(base.width, widest), box=box)
        elif base.kind == "int":
            # The upper limit starts at the sign's right edge; the lower one further in.
            return _SavedItem(
                "int", max(base.width + (upper or 0.0), self._width("int_lower_at", level) + (lower or 0.0)), box=box
            )
        else:
            extra = 0.0
            if upper is not None and base.kind == "ord" and (
                (_is_letter(base.name) and base.name.isupper()) or base.name in _SAVED_GREEK_UPPER
            ):
                if level > 1:  # ``A ^{B ^{C ^{D}}}``: saved a few units off this rule, by no rule found
                    raise _Unmodelled("capital")
                extra = 0.15 * self._unit(level)  # a capital leans into its superscript
            item = _SavedItem("scripted", base.width + extra + widest, "func" if base.kind == "func" else "", box)
        script = self._box_size(level + 1)
        item.sup = (rows["^"].sup or script) if upper is not None else 0
        item.sub = (rows["_"].sub or script) if lower is not None else 0
        return item

    def _item(self, token: str, level: int, depth: int) -> _SavedItem | None:
        """What *token* starts, with the box of a glyph where the reading below gave none."""
        item = self._read(token, level, depth)
        if item is not None and item.box is None and item.kind not in ("group", "lr", "frac", "row"):
            if item.kind in ("lim", "bigop", "int") or item.name == "lim":
                item.box = self._tall_sign("lim" if item.name == "lim" else item.kind, level)
            elif token in _HIGHER_SIGNS or (token in _BORROWED_SIGNS and self._font != _DEFAULT_FONT):
                self._unknown()
            elif item.kind not in ("struct", "scripted"):
                item.box = self._line(level, space=item.kind in ("thin", "space"))
        return item

    def _read(self, token: str, level: int, depth: int) -> _SavedItem | None:
        if token == "{":
            return self._group(level, depth)
        if token in _FONT_UPRIGHT or token in _FONT_ITALIC:
            self._upright = token in _FONT_UPRIGHT
            self.full_line = self.full_line or self._upright
            # A font switch stands between its neighbours as an empty item: the gap between a letter and a
            # bracket goes (``rm A it ( 1 , 2 )``, ``B rm )``), and so does the room before an operator
            # (``) it =``).
            # Its box is as high as the size, like a space's (``rm A`` at 1000 is 1000 high, ``A`` 975).
            return _SavedItem("switch", 0.0, box=self._line(level, space=True))
        if token in ("`", "~"):
            self.full_line = True
        if token == "`":
            return _SavedItem("thin", self._thin(level))  # [rhwp]: an eighth of the size
        if token == "~":
            return _SavedItem("space", self._bu * _SCRIPT ** level / 2)  # [rhwp]: half the size
        if token.startswith("\x00"):
            # [rhwp]: a function name is its upright letters, with no room added.
            return _SavedItem("func", sum(self._letter(ch, level, upright=True) for ch in token[1:]))
        if token in _LIMITS:
            return _SavedItem("lim", self._width(token, level))
        if token in ("liminf", "Liminf", "limsup", "Limsup"):
            # ``liminf`` is lim and the infinity sign; ``limsup`` is lim with what follows as a superscript.
            width = self._width(token[:3], level)
            if token.endswith("inf"):  # a script after it is the infinity sign's (``liminf _{n} x``)
                return _SavedItem("ord", width + self._width("inf", level), "liminf", self._tall_sign("lim", level))
            if self._peek() in ("^", "_", "from"):
                raise _Unmodelled(token)
            if self._peek() not in (None, "}", "over"):
                self._item(self._next() or "", level + 1, depth)
            return _SavedItem("ord", width, "lim")
        if token in ("sum", "prod"):
            return _SavedItem("bigop", self._width(token, level))
        if token in ("int", "oint", "dint"):
            return _SavedItem("int", self._width(token, level))
        if token in ("sqrt", "root"):
            start = self._pos
            inner = self._operand(level, depth)
            if token == "root" and self._peek() == "of":
                # ``root {3} of {x}``: one digit sits in the sign's notch and adds nothing. How far a longer
                # index widens the sign, or any index inside a script, is not known.
                index = [part for part in self._tokens[start:self._pos] if part not in ("{", "}")]
                if len(index) != 1 or not index[0].isdigit() or level:
                    raise _Unmodelled("root")
                self._next()
                inner = self._operand(level, depth)
            # Measured: the sign reaches 0.15 of the size above what it covers.
            box = None
            if inner.box is None:
                self._unknown()
            else:
                # Over plain letters the sign stops a little above the bottom of their line.
                plain = level == 0 and inner.box == self._line(0)
                short = _TALL_SIGNS[self._bu][3] if plain and self._bu in _TALL_SIGNS else 0.0
                box = (inner.box[0] + 0.15 * self._bu * _SCRIPT ** level, inner.box[1] - short)
            return _SavedItem("struct", inner.width + self._width("sqrt_sign", level), box=box)
        if token in _BAR_ACCENTS or token in _PLAIN_ACCENTS:
            inner = self._operand(level, depth)
            # Measured: a fifth of a line more, over the letters or (``underline``, ``under``) under them;
            # an arc reaches a little below as well.
            room = 0.2 * _line_height(self._box_size(level), False)
            if inner.box is None:
                box = self._unknown()
            elif token in ("underline", "under"):
                box = (inner.box[0], inner.box[1] + room)
            else:
                box = (inner.box[0] + room, inner.box[1] + (room / 3 if token == "arch" else 0.0))
            if token in _BAR_ACCENTS:
                return _SavedItem("struct", inner.width + 0.1 * self._logical(level) * _PIXEL, box=box)
            narrowest = self._width("accent_min", level)
            if inner.width < narrowest and token in _DOT_ACCENTS and not 800 <= self._bu <= 1200:
                # ``dot {x}`` at 1600 is as wide as ``x`` (900) where ``hat {x}`` is 975: a dot's own
                # narrowest box was not measured. From 800 to 1200 ``hat {x}`` is as wide as ``x``, so
                # the two cannot be told apart there and the earlier reading is kept (#973).
                raise _Unmodelled(token)
            return _SavedItem("struct", max(inner.width, narrowest), box=box)
        if token in ("LEFT", "left"):
            return self._delimited(level, depth)
        if token in _BINARY:
            return _SavedItem("bin", self._width(token, level))
        if token in _SAVED_RELATIONS:
            return _SavedItem("rel", self._width(token, level))
        if token in ("(", "[", "lbrace", "LBRACE"):
            return _SavedItem("open", self._width(token, level))
        if token in (")", "]", "rbrace", "RBRACE"):
            return _SavedItem("close", self._width(token, level))
        if token == ",":
            return _SavedItem("comma", self._width(token, level))
        if token in ("'", "prime"):
            return _SavedItem("prime", self._width("'", level))
        if token == _DOUBLE_PRIME:
            double = _DOUBLE_PRIME_WIDTHS[self._font].get(self._box_size(level))
            if double is None:
                raise _Unmodelled(token)
            return _SavedItem("prime", double)
        if token in _SAVED_SIGNS:
            return _SavedItem("sym", self._width(token, level))
        if token.startswith("\x01"):
            return _SavedItem("ord", sum(self._character(ch, level) for ch in token[1:]))
        if token in _SAVED_GREEK:
            return _SavedItem("ord", self._width(token, level), token)
        if len(token) == 1 and token.isdigit():
            return _SavedItem("digit", self._letter(token, level))
        if _is_letter(token):
            return _SavedItem("ord", self._letter(token, level), token)
        if len(token) == 1 and "가" <= token <= "힣" and level == 0:
            return _SavedItem("ord", self._logical(level) * _PIXEL)
        raise _Unmodelled(token)

    def _delimited(self, level: int, depth: int) -> _SavedItem:
        """``LEFT ( ... RIGHT )``. On one line the brackets are as wide as plain ones ``[rhwp]``."""
        fractions = self._fractions
        opening = self._next()
        row = self._row(level, ("RIGHT", "right"), depth + 1)
        if self._next() not in ("RIGHT", "right"):
            raise _Unmodelled("LEFT")
        closing = self._next()
        width = row.width
        for delimiter, side in ((opening, "left_open"), (closing, "right_close")):
            if delimiter in ("(", ")"):
                width += self._width(side, level)
            elif delimiter in ("[", "]", "|", "{", "}"):
                width += self._width("left_bar", level)
            elif delimiter in ("lbrace", "rbrace"):
                if self._fractions != fractions:  # a brace grows wider around a fraction; by how much is not known
                    raise _Unmodelled("lbrace")
                width += self._width("lbrace", level)
            elif delimiter != ".":
                raise _Unmodelled(delimiter or "end")
        return _SavedItem("lr", width, box=row.box)

    # -- gaps between neighbours ---------------------------------------------------------------------------
    def _join(self, items: list[_SavedItem], level: int) -> float:
        unit = self._unit(level)
        # [rhwp] [kordoc]: 0.14 em beside a binary operator, 0.21 em beside a relation. Measured here: inside
        # a script a relation gets 0.14 of the base size.
        # At 1600 it was saved as 231 (0.21 of the script's 1100), not 224; no size between was measured.
        pad = {"bin": 0.14 * unit, "rel": 0.21 * unit if level == 0 or self._bu > 1200 else 0.14 * self._bu}
        after_script = {"bin": 0.2 * unit, "rel": 0.3 * unit}  # [rhwp]
        # [kordoc]: 0.07 em. Inside a script it was saved as 49, 49 and 56 at 1000, 1100 and 1200.
        gap = 0.07 * (self._bu if level == 0 else round(self._size(level) / 100) * 100)
        total = 0.0
        for index, item in enumerate(items):
            before = items[index - 1] if index else None
            after = items[index + 1] if index + 1 < len(items) else None
            total += item.width
            if item.kind in ("bin", "rel"):
                if before is not None and before.kind not in ("bin", "rel", "open", "comma", "switch"):  # [rhwp]
                    if before.kind in ("frac", "lr", "struct"):  # [kordoc] for fractions and LEFT...RIGHT
                        left = 0.0
                    elif before.kind in ("bigop", "int", "lim") or before.name == "lim":
                        left = 0.0  # measured: none after a sum, an integral or a limit, with or without limits
                    elif before.kind == "scripted" or before.name == "scripted":
                        left = max(pad[item.kind], after_script[item.kind])
                    else:
                        left = pad[item.kind]
                    total += math.floor(left + 1e-6) if level == 0 else left
                if after is not None and after.kind not in ("bin", "rel", "close", "comma"):
                    total += math.floor(pad[item.kind] + 1e-6) if level == 0 else pad[item.kind]
            elif item.kind in ("open", "close") and before is not None:
                if level > 2 and before.kind not in ("open", "close", "bin", "rel", "comma", "switch"):
                    raise _Unmodelled("bracket")  # the gap that deep was saved by no rule found (#1014)
                if before.kind in ("ord", "digit", "func", "prime", "thin", "space", "sym"):
                    total += gap
                elif before.kind == "scripted" or before.name == "scripted":  # also ``( x ) ^{2} (``
                    total += 0.1 * unit
            elif (item.kind == "func" or item.name == "func") and before is not None:
                if before.kind == "prime":  # ``x ' sin x`` was saved wider than its parts; why is not known
                    raise _Unmodelled("prime")
                if before.kind in ("ord", "func"):
                    total += self._thin(level)
                    self.full_line = True
            elif item.kind == "comma" and after is not None and after.kind != "bin":
                total += gap
        return total


def _stored_width(script: str, base_unit: int, font: str) -> int | None:
    """The ``<hp:sz>`` width Hangul 2024 saves for *script* at *base_unit* in *font*, or ``None`` when the
    script, the size or the font has something that was not checked against Hangul."""

    saved = _stored_box(script, base_unit, font)
    return saved[0] if saved else None


def _stored_box(script: str, base_unit: int, font: str) -> tuple[int, bool, tuple[float, float] | None] | None:
    """:func:`_stored_width`, whether a one-line box is at least as high as the base size, and the box as
    (above, below) the baseline where its height was worked out from Hangul's boxes too."""

    if font not in _SAVED_FONTS:
        return None
    extra = _LINE_PIXELS[font].get(base_unit) if base_unit not in _SAVED_SIZES else None
    if base_unit not in _SAVED_SIZES and extra is None:
        return None
    try:
        tokens = _saved_tokens(script)
        if not tokens:
            return None
        # The extra measurements cover plain rows only. Keep the estimate for the whole
        # expression if it needs any other glyph or layout rule.
        if extra is not None and any(
            token not in extra and token not in ("circ", "{", "}") and not (token.isascii() and token.isdigit())
            for token in tokens
        ):
            return None
        box = _SavedBox(font, base_unit, tokens)
        width = box.measure()
        # Nothing drawn (``{}``, ``rm``): no box of Hangul's to give, and a box must have a width.
        return (width, box.full_line, box.box) if width > 0 else None
    except _Unmodelled:
        return None
    except RecursionError:
        return None


def _line_height(base_unit: int, full_line: bool) -> int:
    """The height Hangul 2024 saves for an equation of one line: the size to the nearest screen pixel
    (75 HWPUNIT, halves down), measured at 93 sizes from 300 to 2400. With a space or an upright letter
    by ``rm`` in it the box is never lower than the size itself."""

    height = _PIXEL * ((2 * base_unit + _PIXEL) // (2 * _PIXEL))
    return max(height, base_unit) if full_line else max(height, 1)


# ---- end of the box Hangul 2024 itself saves -----------------------------------------------------------------------


def measure_equation(script: str, *, base_unit: int = 1100) -> EquationSize:
    """Return the box and baseline Hancom gives *script* at *base_unit* (1/100 pt).

    A script the measurer cannot follow gets a box from its visible length,
    one line high; the result's ``fallback`` then says why (``estimated`` is true).

    Raises:
        HwpxValueError: *base_unit* is not a positive whole number (code ``shape-equation-base-unit-value``).
    """

    return _measure(script, base_unit, _DEFAULT_FONT)


def _measure(script: str, base_unit: int, font: str) -> EquationSize:
    """:func:`measure_equation` for an equation drawn in *font*."""

    if isinstance(base_unit, bool) or not isinstance(base_unit, int) or not 0 < base_unit < 2**31:
        raise HwpxValueError(
            f"base_unit must be a positive int (1/100 pt), got {base_unit!r}",
            code="shape-equation-base-unit-value",
            context={"base_unit": repr(base_unit)},
        )
    text = script.strip()
    box: _Box | None = None
    kind: type[EquationSize] = _TooLongEquationSize
    if len(text) <= MAX_SOURCE_LENGTH:
        measurer = _Measurer(_tokenize(text, frozenset({"Lim"})))
        kind = EquationSize
        try:
            box = measurer.sequence(0)
        except EquationConversionError:
            box, kind = None, _TooDeepEquationSize
        except RecursionError:
            box, kind = None, _FallbackEquationSize
        if measurer.too_deep:
            box, kind = None, _TooDeepEquationSize
    if box is None:
        visible = len(text.replace("{", "").replace("}", "").replace(" ", ""))
        box = _Box(max(1, visible) * _LOWER, _ASCENT, _DESCENT)
    height = max(box.height, _ASCENT + _DESCENT)
    # The box Hangul itself saves, where the script is one whose width was checked against Hangul.
    saved = _stored_box(text, base_unit, font) if kind is EquationSize else None
    base_line = max(1, min(100, round(100 * box.ascent / height)))
    if saved and saved[2]:  # the height and baseline Hangul saves, worked out from its boxes
        above, below = saved[2]
        stored_height = max(1, math.floor(above + below + 0.5))
        base_line = max(1, min(100, math.floor(100 * above / (above + below) + 0.5)))
    elif height > _ASCENT + _DESCENT + 1e-9:
        stored_height = max(1, round(height * base_unit))
    else:  # one line
        tokens = _tokenize(text, frozenset({"Lim"})) if len(text) <= MAX_SOURCE_LENGTH else []
        full_line = saved[1] if saved else any(token in ("`", "~") or token in _FONT_UPRIGHT for token in tokens)
        stored_height = _line_height(base_unit, full_line)
        base_line = max(1, min(100, math.floor(100 * _line_above(base_unit, stored_height) / stored_height + 0.5)))
    return kind(
        width=saved[0] if saved else max(1, round((box.width + _SAFETY) * base_unit * _size_factor(base_unit))),
        height=stored_height,
        base_line=base_line,
    )
