# SPDX-License-Identifier: Apache-2.0
"""What a model object says when code uses a name it does not have.

A paragraph, run, table or cell is a plain Python object, so ``table.numberingType = "NONE"`` used
to make a new Python attribute and change nothing in the file, without a word. Code written from
the XML (``numberingType``) instead of the public name (``numbering_type``) therefore ran, saved and
looked done. The two functions here are the ``__getattr__`` and ``__setattr__`` of those objects:

- reading a name that does not exist raises the usual :class:`AttributeError`, with the public
  name it most likely meant added to the message;
- assigning to a name that does not exist still makes the attribute (7.x does not change what
  running code does) and gives an :class:`~hwpx.errors.UnknownNameWarning` that says the file is
  not changed and names the public name.

Names that start with ``_`` and names the package's own code assigns are never reported.
"""

from __future__ import annotations

import difflib
import re
import sys
import warnings
from typing import Any

__all__ = ["guarded_setattr", "suggest", "unknown_getattr"]

_INDEX_HINT = '찾기: hwpx.capabilities.find_names("낱말"), 전체 목록: hwpx.capabilities.contract_document("api-index")'

# Per class: the names an assignment may use without a report (class attributes, annotated fields
# and whatever the package's own code has assigned).
_KNOWN: dict[type, set[str]] = {}
_PUBLIC: dict[type, tuple[str, ...]] = {}

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _snake(name: str) -> str:
    return _CAMEL.sub("_", name).replace("-", "_").lower()


def _public_names(cls: type) -> tuple[str, ...]:
    names = _PUBLIC.get(cls)
    if names is None:
        names = _PUBLIC[cls] = tuple(name for name in dir(cls) if not name.startswith("_"))
    return names


def suggest(cls: type, name: str) -> list[str]:
    """Public names of *cls* that *name* most likely meant, best first (at most three)."""

    public = _public_names(cls)
    snake = _snake(name)
    if snake != name and snake in public:
        return [snake]
    found = difflib.get_close_matches(snake, public, n=3, cutoff=0.6)
    if not found:
        # ``borderFillIDRef`` → ``border_fill_id_ref``; ``width`` → ``set_width`` style names.
        tokens = [token for token in snake.split("_") if len(token) > 2]
        found = [candidate for candidate in public if tokens and all(token in candidate for token in tokens)][:3]
    return found


def _hint(cls: type, name: str) -> str:
    found = suggest(cls, name)
    if found:
        return "이 이름은 없습니다. 비슷한 공개 이름: " + ", ".join(found) + ". " + _INDEX_HINT
    return "이 이름은 없습니다. " + _INDEX_HINT


class _UnknownName(AttributeError):
    """The usual message plus the hint, worked out only when the message is read: ``hasattr`` and
    ``getattr(obj, name, default)`` on a missing name stay as cheap as before."""

    def __init__(self, cls: type, name: str) -> None:
        super().__init__()
        self._cls = cls
        self.name = name

    def __str__(self) -> str:
        return f"{self._cls.__name__!r} object has no attribute {self.name!r}. {_hint(self._cls, self.name)}"


# Shown as the builtin it is: ``except AttributeError`` and the traceback read as before.
_UnknownName.__name__ = _UnknownName.__qualname__ = "AttributeError"
_UnknownName.__module__ = "builtins"


def unknown_getattr(self: Any, name: str) -> Any:
    """``__getattr__`` of a model object: called only when the name was not found."""

    if name.startswith("__"):
        raise AttributeError(name)
    raise _UnknownName(type(self), name)


def _known(cls: type) -> set[str]:
    known: set[str] = set(dir(cls))
    for base in cls.__mro__:
        known.update(vars(base).get("__annotations__", ()))
    _KNOWN[cls] = known
    return known


def guarded_setattr(self: Any, name: str, value: Any) -> None:
    """``__setattr__`` of a model object: assign as always, and report a name that does not exist."""

    cls = type(self)
    known = _KNOWN.get(cls)
    if known is None:
        known = _known(cls)
    if name not in known and name[:1] != "_":
        caller = sys._getframe(1).f_globals.get("__name__", "")
        if caller == "hwpx" or caller.startswith("hwpx."):
            known.add(name)  # the package's own field
        else:
            from ..errors import UnknownNameWarning

            warnings.warn(
                f"{cls.__name__}.{name} 에 값을 넣었지만 문서는 바뀌지 않습니다. {_hint(cls, name)}",
                UnknownNameWarning,
                stacklevel=2,
            )
    object.__setattr__(self, name, value)
