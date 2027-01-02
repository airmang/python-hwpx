# SPDX-License-Identifier: Apache-2.0
"""``python -m hwpx help [task]``: the bundled examples, without a network."""

from __future__ import annotations

import sys

from .capabilities import _print_example, _print_tasks


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] in (["help"], ["-h"], ["--help"]):
        arguments = arguments[1:]
    elif arguments:
        print("usage: python -m hwpx help [task]", file=sys.stderr)
        return 2
    return _print_example(" ".join(arguments)) if arguments else _print_tasks()


if __name__ == "__main__":
    raise SystemExit(main())
