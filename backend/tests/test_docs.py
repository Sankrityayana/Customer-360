import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return (ROOT / path).read_text()


def test_the_database_doc_explains_the_two_extra_tables():
    # A reviewer will count 15 tables against the specification's 13 and ask why.
    doc = read("docs/database-design.md")

    assert "refresh_tokens" in doc
    assert "password_reset_tokens" in doc
    assert "15" in doc
    assert "13" in doc


def test_the_architecture_doc_states_the_service_layer_rule():
    assert "imports FastAPI" in read("docs/architecture.md")


def test_the_readme_admits_the_current_phase():
    readme = read("README.md")

    assert "phase 1 of 9" in readme
    assert "not built yet" in readme.lower() or "not built" in readme.lower()


def test_the_readme_lists_every_limit():
    readme = read("README.md")
    limits = [
        "real bank connections",
        "affiliation",
        "microservices",
        "email delivery",
        "ML or automated dispute decisions",
    ]

    for limit in limits:
        assert limit in readme, limit


# Assembled at runtime: this file must not contain the strings it forbids, or it flags itself.
SUPABASE_HOST = "supabase" + ".co"
REAL_USER = "postgres" + "."


def test_no_secret_is_committed():
    offenders = []
    for path in ROOT.rglob("*"):
        # Build artefacts and the scanner itself would match their own literals.
        skipped = (".git/", "node_modules", "__pycache__", ".next/", ".pytest_cache")
        if not path.is_file() or any(part in str(path) for part in skipped):
            continue
        if path.suffix in {".png", ".jpg", ".ico", ".woff2", ".lock"}:
            continue
        if path == Path(__file__).resolve():
            continue
        text = path.read_text(errors="ignore")
        if re.search(r"postgresql\+psycopg://[^:\s]+:[^@\s<]{6,}@", text):
            offenders.append(str(path.relative_to(ROOT)))
        if SUPABASE_HOST in text and REAL_USER in text:
            offenders.append(f"{path.relative_to(ROOT)}: real host")

    assert offenders == []


@pytest.mark.parametrize("path", ["README.md", "docs/architecture.md", "docs/database-design.md"])
def test_documents_are_substantial(path):
    assert len(read(path)) > 800
