#!/usr/bin/env python
"""API contract check: every endpoint the web and mobile apps call must exist
in the backend's OpenAPI schema (same path *and* HTTP method).

    python scripts/check_api_contract.py                       # sibling repos
    python scripts/check_api_contract.py --web ../easytrip-web --mobile ../easytrip-mobile

Exits 1 and lists the mismatches if a client calls something the backend
doesn't serve. Run from the backend repo with the venv active.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

API_PREFIX = "/api/v1"
BACKEND = Path(__file__).resolve().parent.parent

# web: apiFetch / apiFetchAll / apiFetchPage<...>(`/path/${id}/`, { method: "POST" }); the string
# is read by _read_string, since template literals can nest backticks.
TS_CALL = re.compile(r"apiFetch(?:All|Page)?\s*(?:<(?:[^<>]|<[^<>]*>)*>)?\s*\(\s*(?=[`'\"])", re.S)
TS_METHOD = re.compile(r"method:\s*[\"'](GET|POST|PUT|PATCH|DELETE)[\"']")
# mobile: _dio.get<dynamic>('/trips/$tripId/', ...)
DART_CALL = re.compile(r"\.(get|post|put|patch|delete)\s*(?:<[^>]*>)?\s*\(\s*(['\"])(/.*?)\2", re.S)


@dataclass(frozen=True)
class Call:
    method: str
    path: str  # normalised, e.g. /api/v1/operator/trips/{}/bookings/
    source: str


def _read_string(text: str, start: int) -> tuple[str, int]:
    """Read the JS string literal at text[start]; returns (body, end index).
    Handles `template ${expr} literals`, including nested templates."""
    quote = text[start]
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == quote:
            return text[start + 1 : i], i + 1
        if quote == "`" and text.startswith("${", i):
            depth, i = 1, i + 2
            while i < len(text) and depth:
                if text[i] in "`'\"":
                    _, i = _read_string(text, i)
                    continue
                depth += {"{": 1, "}": -1}.get(text[i], 0)
                i += 1
            continue
        i += 1
    raise ValueError(f"unterminated string at {start}")


def _strip_template_exprs(body: str) -> str:
    """`/x/${id}/${qs ? `?${qs}` : ""}` -> /x/{}/  (expressions containing a
    '?' build query strings and are dropped; others are path params)."""
    out, i = [], 0
    while i < len(body):
        if body.startswith("${", i):
            depth, j = 1, i + 2
            while j < len(body) and depth:
                if body[j] == "`":
                    _, j = _read_string(body, j)
                    continue
                depth += {"{": 1, "}": -1}.get(body[j], 0)
                j += 1
            expr = body[i + 2 : j - 1]
            out.append("" if "?" in expr else "{}")
            i = j
        else:
            out.append(body[i])
            i += 1
    return "".join(out)


def _normalise(raw: str) -> str:
    path = raw
    # Drop query strings, including template-built ones: `${qs ? `?${qs}` : ""}`
    path = re.sub(r"\$\{[^{}]*\?[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "", path)
    path = path.split("?", 1)[0]
    path = re.sub(r"\$\{[^}]*\}", "{}", path)  # ${id}   (TS / Dart)
    path = re.sub(r"\$[A-Za-z_]\w*", "{}", path)  # $tripId (Dart)
    return API_PREFIX + path


def _calls_in(root: Path, globs: list[str], pattern: re.Pattern, lang: str) -> list[Call]:
    calls: list[Call] = []
    for glob in globs:
        for file in sorted(root.glob(glob)):
            if any(part in {"node_modules", ".dart_tool", "build"} for part in file.parts):
                continue
            text = file.read_text(encoding="utf-8")
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                where = f"{file.relative_to(root.parent)}:{line}"
                if lang == "ts":
                    body, end = _read_string(text, match.end())
                    tail = re.split(r"apiFetch", text[end : end + 300], maxsplit=1)[0]
                    method_match = TS_METHOD.search(tail)
                    method = method_match.group(1) if method_match else "GET"
                    raw = _strip_template_exprs(body)
                else:
                    method, raw = match.group(1).upper(), match.group(3)
                calls.append(Call(method, _normalise(raw), where))
    return calls


def _schema_routes() -> dict[str, set[str]]:
    with tempfile.NamedTemporaryFile(suffix=".yaml", delete=False) as fh:
        out = fh.name
    env = {**os.environ, "DJANGO_SECRET_KEY": os.environ.get("DJANGO_SECRET_KEY", "contract")}
    subprocess.run(
        [sys.executable, "manage.py", "spectacular", "--file", out],
        cwd=BACKEND,
        check=True,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    schema = yaml.safe_load(Path(out).read_text())
    Path(out).unlink(missing_ok=True)
    return {path: {m.upper() for m in ops} for path, ops in schema["paths"].items()}


def _match(call: Call, routes: dict[str, set[str]]) -> tuple[bool, set[str]]:
    """(path exists, methods it supports). Literal paths are tried before
    parameterised ones, so /tickets/validate/ doesn't match /tickets/{id}/."""
    for path, methods in sorted(routes.items(), key=lambda kv: kv[0].count("{")):
        pattern = "^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(path)) + "$"
        if re.match(pattern, call.path.replace("{}", "x")):
            return True, methods
    return False, set()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--web", type=Path, default=BACKEND.parent / "easytrip-web")
    parser.add_argument("--mobile", type=Path, default=BACKEND.parent / "easytrip-mobile")
    args = parser.parse_args()

    calls: list[Call] = []
    if args.web.exists():
        calls += _calls_in(args.web, ["src/**/*.ts", "src/**/*.tsx"], TS_CALL, "ts")
    if args.mobile.exists():
        calls += _calls_in(args.mobile, ["lib/**/*.dart"], DART_CALL, "dart")
    if not calls:
        print("No client repos found - nothing to check.", file=sys.stderr)
        return 2

    routes = _schema_routes()
    problems = []
    for call in sorted(set(calls), key=lambda c: (c.path, c.method)):
        exists, methods = _match(call, routes)
        if not exists:
            problems.append(f"  MISSING  {call.method:6} {call.path}   ({call.source})")
        elif call.method not in methods:
            allowed = ", ".join(sorted(methods))
            problems.append(
                f"  METHOD   {call.method:6} {call.path}   allows {allowed}   ({call.source})"
            )

    unique = {(c.method, c.path) for c in calls}
    print(f"Checked {len(unique)} client endpoint(s) against {len(routes)} backend path(s).")
    if problems:
        print("Contract violations:")
        print("\n".join(problems))
        return 1
    print("OK - every client call exists in the backend API.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
