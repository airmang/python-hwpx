# SPDX-License-Identifier: Apache-2.0
"""Errors raised while reading or writing HWP 5.0 (``.hwp``) documents."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

# Defined in hwpx.errors so that ``import hwpx`` does not load this package;
# re-exported here as the same objects.
from ..errors import Hwp5ConversionWarning, Hwp5Error

__all__ = [
    "Hwp5ConversionReport",
    "Hwp5ConversionWarning",
    "Hwp5Error",
    "conversion_loss",
    "damaged",
    "limit_exceeded",
    "write_unsupported",
]


@dataclass(frozen=True)
class Hwp5ConversionReport:
    """What opening an ``.hwp`` document could not carry into the document
    model, as counts by kind (``HwpxDocument.conversion_report``).

    ``unconverted`` is content the document model can hold but the conversion
    does not produce yet; opening warns about it once
    (:class:`Hwp5ConversionWarning`). ``dropped`` is data HWPX has no element
    for, which is counted without a warning. Both are read-only.
    """

    unconverted: Mapping[str, int]
    dropped: Mapping[str, int]
    #: Signs of a damaged file the reader read past, by kind (``malformed-controls``, ``paragraph-text-short``,
    #: ``section-level-jumps``, ``docinfo-level-jumps``, ``section-count-mismatch``): the document opened may
    #: lack content of the file. Opening warns about them (:class:`Hwp5ConversionWarning`). Empty for a sound
    #: file (#829).
    damaged: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))

    @property
    def has_loss(self) -> bool:
        """True when any of ``unconverted``, ``dropped`` and ``damaged`` has a count: the document
        opened is not the whole ``.hwp`` file. ``damaged`` is a sign of damage the reader read past,
        which may or may not have cost content; it counts as a loss here. Only ``unconverted`` and
        ``damaged`` warn at opening, so ``dropped`` alone reaches a caller only through this report."""

        return bool(self.unconverted or self.dropped or self.damaged)

    @classmethod
    def of(
        cls, unconverted: Mapping[str, int], dropped: Mapping[str, int], damaged: Mapping[str, int] | None = None
    ) -> "Hwp5ConversionReport":
        """A report holding read-only copies of *unconverted*, *dropped* and *damaged*."""

        return cls(
            MappingProxyType(dict(unconverted)), MappingProxyType(dict(dropped)), MappingProxyType(dict(damaged or {}))
        )


def damaged(message: str, **context: object) -> Hwp5Error:
    """Build the error for a broken container or record stream."""

    return Hwp5Error(
        message,
        code="hwp5-damaged",
        context=context,
        suggestion="The file is truncated or corrupted; open and re-save it in Hancom Office.",
    )


def conversion_loss(report: Hwp5ConversionReport) -> Hwp5Error:
    """Build the error ``HwpxDocument.open(..., on_conversion_loss="error")`` raises for *report*."""

    def listed(counts: Mapping[str, int]) -> str:
        return ", ".join(f"{kind} x{count}" for kind, count in sorted(counts.items())) or "none"

    return Hwp5Error(
        "The .hwp file does not convert whole, and on_conversion_loss='error' was asked: no document was "
        f"opened. Not converted: {listed(report.unconverted)}. No HWPX form: {listed(report.dropped)}. "
        f"Damage read past: {listed(report.damaged)}. Open with on_conversion_loss='report' (the default) "
        "to work on the part that converts, and read document.conversion_report; keep the original .hwp.",
        code="hwp5-conversion-loss",
        context={
            "unconverted": dict(report.unconverted),
            "dropped": dict(report.dropped),
            "damaged": dict(report.damaged),
        },
        suggestion=(
            "Open with on_conversion_loss='report' if a partial conversion is acceptable, and pass "
            "document.conversion_report on to the user; or open and save the file as HWPX in Hancom Office."
        ),
    )


def limit_exceeded(message: str, **context: object) -> Hwp5Error:
    """Build the error for an input that exceeds a parsing limit."""

    return Hwp5Error(message, code="hwp5-limit-exceeded", context=context)


def write_unsupported(message: str, **context: object) -> Hwp5Error:
    """Build the error for content the HWP 5.0 writer cannot express."""

    return Hwp5Error(message, code="hwp5-write-unsupported", context=context)
