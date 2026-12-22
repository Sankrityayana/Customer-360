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


def test_the_lint_script_can_actually_fail():
    # A linter that only warns exits 0 and is a CI step that can never fail. That is worse
    # than no step, because it looks like a check.
    import json

    scripts = json.loads((ROOT / "frontend/package.json").read_text())["scripts"]

    assert "--max-warnings=0" in scripts["lint"]
    assert scripts["lint"].startswith("eslint .")


def test_the_readme_start_command_matches_a_real_entry_point():
    # The README once told the reader to start an app object that could be None.
    readme = (ROOT / "README.md").read_text()

    assert "app.main:app_factory --factory" in readme


def test_every_env_template_is_tracked():
    # create-next-app writes a .gitignore with `.env*`, which silently hid the frontend
    # template and broke the setup instructions on a fresh clone.
    import subprocess

    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()

    for template in (".env.example", "frontend/.env.example"):
        assert (ROOT / template).exists(), f"{template} is missing from disk"
        assert template in tracked, f"{template} is not tracked by git"


def test_the_home_page_does_not_fetch_from_a_server_component():
    # A server component calling a relative /api URL needs an absolute base and manual cookie
    # forwarding; the page is a client component so neither can be got wrong.
    page = read("frontend/app/page.tsx")

    assert '"use client"' in page
    assert "currentSession" in page


def test_tailwind_has_a_postcss_plugin():
    # Without it the @import is copied through untouched and every utility class does
    # nothing — the app renders, unstyled, and every test still passes.
    config = ROOT / "frontend/postcss.config.mjs"

    assert config.exists()
    assert "@tailwindcss/postcss" in config.read_text()


def test_the_workflow_is_valid_yaml():
    # A stray newline inside a run block made GitHub reject the whole workflow in 0 seconds.
    import yaml

    parsed = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())

    assert "jobs" in parsed
    assert parsed["jobs"], "the workflow has no jobs"


def test_every_ui_primitive_is_actually_used():
    # A component nobody imports is dead weight that looks like progress.
    import subprocess

    root = ROOT / "frontend"
    for name in ("Money", "DateText", "StatusBadge", "EmptyState", "Skeleton", "FieldError"):
        used = subprocess.run(
            ["grep", "-rl", f"ui/{name}", "app", "components"],
            cwd=root,
            capture_output=True,
            text=True,
        ).stdout.strip()
        assert used, f"{name} is defined but never imported"


def test_the_password_reset_page_exists():
    # The backend endpoints existed for phases; without a page the flow is unreachable.
    assert (ROOT / "frontend/app/reset-password/page.tsx").exists()
