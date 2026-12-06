"""Every user-facing message marked with _() has a French translation, with
the same %(placeholders)s, and the API answers in French when asked."""

import ast
import re
from pathlib import Path

import polib
import pytest
from django.conf import settings
from rest_framework.test import APIClient

APPS = Path(settings.BASE_DIR) / "apps"
PO = Path(settings.BASE_DIR) / "locale" / "fr" / "LC_MESSAGES" / "django.po"


def _msgids() -> set[str]:
    ids = set()
    for path in APPS.rglob("*.py"):
        if "/tests/" in str(path) or "/migrations/" in str(path) or path.name.startswith("test_"):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "_"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                ids.add(node.args[0].value)
    return ids


def test_every_message_has_a_french_translation():
    catalog = {e.msgid: e.msgstr for e in polib.pofile(str(PO)) if e.msgstr}
    missing = sorted(_msgids() - catalog.keys())
    assert not missing, "Add to locale/fr/LC_MESSAGES/django.po and compile:\n" + "\n".join(missing)
    for msgid, msgstr in catalog.items():
        assert set(re.findall(r"%\(\w+\)s", msgid)) == set(re.findall(r"%\(\w+\)s", msgstr)), msgid


def test_compiled_catalog_is_up_to_date():
    mo = PO.with_suffix(".mo")
    assert mo.exists() and mo.stat().st_mtime >= PO.stat().st_mtime - 1, (
        "Run: python scripts/compile_translations.py"
    )


@pytest.mark.django_db
def test_api_answers_in_the_requested_language():
    client = APIClient()
    fr = client.get("/api/v1/search/trips/", HTTP_ACCEPT_LANGUAGE="fr")
    en = client.get("/api/v1/search/trips/", HTTP_ACCEPT_LANGUAGE="en")
    assert fr.status_code == en.status_code == 400
    assert "requis" in str(fr.data) and "required" in str(en.data)
    # Django/DRF's own messages are translated too
    login = client.post("/api/v1/auth/login/", {}, HTTP_ACCEPT_LANGUAGE="fr")
    assert "obligatoire" in str(login.data)
