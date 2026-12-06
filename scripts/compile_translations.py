#!/usr/bin/env python
"""Compile locale/*/LC_MESSAGES/django.po -> django.mo without GNU gettext.

    pip install -r requirements/local.txt   # provides polib
    python scripts/compile_translations.py

Commit both files: servers use the .mo and need no gettext tools.
"""

from pathlib import Path

import polib

root = Path(__file__).resolve().parent.parent / "locale"
for po_path in sorted(root.glob("*/LC_MESSAGES/django.po")):
    po = polib.pofile(str(po_path))
    po.save_as_mofile(str(po_path.with_suffix(".mo")))
    print(f"{po_path.relative_to(root.parent)}: {len(po.translated_entries())} translated")
