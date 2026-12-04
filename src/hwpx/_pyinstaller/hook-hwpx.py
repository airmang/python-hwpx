# SPDX-License-Identifier: Apache-2.0
"""Bundle python-hwpx's package data: the blank document template, the schemas and the glyph tables.

PyInstaller runs this file when an app imports ``hwpx``; it is never imported by python-hwpx itself.
"""

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("hwpx")
