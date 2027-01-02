# SPDX-License-Identifier: Apache-2.0
"""Load XML schemas with Python reading every file.

libxml2 opens files with its own calls. On Windows those calls fail once a path
passes ``MAX_PATH`` (260 characters), which a plugin install under a long
settings folder reaches, even where Python itself can still read the file. So
the schema and each file it imports are read here, by Python, and handed to
lxml as bytes; lxml never opens a schema file itself.
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Union
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

logger = logging.getLogger(__name__)

from lxml import etree


SchemaPath = Union[str, Path]

_EXTENDED = "\\\\?\\"
#: Windows directory paths stop at 248 characters (MAX_PATH minus an 8.3 name).
_WINDOWS_SHORT_LIMIT = 248


def _readable(path: Path) -> str:
    """A path string Python can open, past ``MAX_PATH`` on Windows."""

    text = os.path.abspath(str(path))
    if os.name != "nt" or text.startswith(_EXTENDED) or len(text) < _WINDOWS_SHORT_LIMIT:
        return text
    if text.startswith("\\\\"):
        return _EXTENDED + "UNC\\" + text[2:]
    return _EXTENDED + text


def _plain(path: Path) -> Path:
    """*path* made absolute, without the Windows extended-length prefix."""

    text = os.path.abspath(str(path))
    if text.startswith(_EXTENDED + "UNC\\"):
        text = "\\\\" + text[len(_EXTENDED) + 4 :]
    elif text.startswith(_EXTENDED):
        text = text[len(_EXTENDED) :]
    return Path(text)


def _read(path: Path) -> bytes | None:
    try:
        with open(_readable(path), "rb") as handle:
            return handle.read()
    except OSError:
        return None


class _LocalSchemaResolver(etree.Resolver):
    """Serve relative schema imports from local files that Python reads."""

    def __init__(self, base_dir: Path) -> None:
        super().__init__()
        self._base_dir = base_dir

    def _target(self, system_url: str) -> Path | None:
        parsed = urlparse(system_url)
        if parsed.scheme == "file":
            return Path(url2pathname(unquote(parsed.path)))
        if parsed.scheme == "" or (len(parsed.scheme) == 1 and os.name == "nt"):
            # A bare name, or a Windows drive path that urlparse reads as a scheme.
            candidate = Path(system_url)
            return candidate if candidate.is_absolute() else self._base_dir / system_url
        return None

    def resolve(self, system_url: str, public_id: str, context: object):
        target = self._target(system_url)
        if target is None:
            return None
        data = _read(target)
        if data is None:
            return None
        return self.resolve_string(data, context, base_url=_plain(target).as_uri())


#: libxml2 sets up its table of built-in types while it compiles the first schema, and lxml lets other threads
#: run meanwhile. Two first compilations at once could refuse a sound schema, and with it the save.
_COMPILE_LOCK = threading.Lock()


def load_schema(path: SchemaPath) -> etree.XMLSchema:
    """Load an XML schema from *path* using :mod:`lxml`.

    Python reads the schema and every file it imports, so a schema under a folder
    longer than Windows ``MAX_PATH`` loads like any other.
    """

    schema_path = _plain(Path(path))
    data = _read(schema_path)
    if data is None:
        # Let the ordinary open report the missing or unreadable file.
        with open(_readable(schema_path), "rb") as handle:
            data = handle.read()
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    parser.resolvers.add(_LocalSchemaResolver(schema_path.parent))
    document = etree.fromstring(data, parser, base_url=schema_path.as_uri()).getroottree()
    with _COMPILE_LOCK:
        return etree.XMLSchema(document)
