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
    import re

    readme = read("README.md")

    assert re.search(r"phase \d of 9", readme), "the README must state which phase this is"
    assert "not built" in readme.lower() or "exist yet" in readme.lower()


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
        if path.suffix in {".png", ".jpg", ".ico", ".woff2", ".lock", ".tsbuildinfo"}:
            continue
        if path == Path(__file__).resolve():
            continue
        text = path.read_text(errors="ignore")
        if re.search(r"postgresql\+psycopg://[^:\s]+:[^@\s<]{6,}@", text):
            offenders.append(str(path.relative_to(ROOT)))
        # A hex secret pasted next to its name was invisible to this scan until it was tried.
        for match in re.finditer(
            r"(?i)(?:secret|token|password|key)\w*\s*[:=]\s*[\"']?([0-9a-f]{32,})", text
        ):
            value = match.group(1)
            # Placeholders such as aaaa... or bbbb... are not secrets; real ones are not repeats.
            if len(set(value)) > 2:
                offenders.append(f"{path.relative_to(ROOT)}: hex secret")
        if re.search(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}", text):
            offenders.append(f"{path.relative_to(ROOT)}: jwt")
        # A secret pasted under an unhelpful name still leaks; 48+ hex is not a coincidence.
        for match in re.finditer(r"\b[0-9a-f]{48,}\b", text):
            if len(set(match.group(0))) > 2:
                offenders.append(f"{path.relative_to(ROOT)}: bare hex")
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


def test_every_document_referenced_in_the_code_exists():
    # A comment pointing at a document that was never written is worse than no comment: it
    # reads as though the explanation exists somewhere.
    import re

    referenced = set()
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or "node_modules" in path.parts:
            continue
        if path.suffix not in {".py", ".ts", ".tsx", ".md", ".yml", ".yaml", ".toml"}:
            continue
        text = path.read_text(errors="ignore")
        referenced.update(re.findall(r"docs/[a-z-]+\.md", text))

    missing = sorted(ref for ref in referenced if not (ROOT / ref).exists())

    assert not missing, f"referenced but missing: {missing}"


def test_the_readme_links_the_security_document():
    readme = (ROOT / "README.md").read_text()

    assert "docs/security.md" in readme


def test_the_readme_does_not_hard_code_a_test_count():
    # A number in prose goes stale the next time a test is added, and then the README is
    # subtly wrong in a way nobody notices.
    import re

    readme = (ROOT / "README.md").read_text()

    assert not re.search(r"\b\d{2,4} tests\b", readme), "name the guarantee, not a count"


def test_every_write_route_requires_csrf():
    # The security document claims CSRF covers every non-GET request. Two reset endpoints did
    # not, and nothing noticed until the document was checked against the code.
    import re

    missing = []
    for source in (ROOT / "backend/app/api").glob("*.py"):
        text = source.read_text()
        for match in re.finditer(r"@router\.(post|patch)\(([^\n]*)\)", text):
            if "csrf_protect" not in match.group(2):
                missing.append(f"{source.name}: {match.group(1)} {match.group(2)}")

    assert not missing, f"write routes without CSRF: {missing}"


def test_no_setting_is_defined_but_unused():
    # A required setting nobody reads forces every deployment to supply a value for nothing.
    import re

    settings_source = (ROOT / "backend/app/core/settings.py").read_text()
    fields = re.findall(r"^    ([a-z_]+): ", settings_source, flags=re.M)
    app_code = "\n".join(path.read_text() for path in (ROOT / "backend/app").rglob("*.py"))

    unused = [name for name in fields if f".{name}" not in app_code and name != "model_config"]

    assert not unused, f"settings nothing reads: {unused}"


def test_every_layer_the_architecture_doc_lists_exists():
    # The diagram once named repositories/ and middleware/, both empty. This reads the diagram
    # itself, so a layer added to the prose must exist as code or be marked planned.
    import re

    diagram = (ROOT / "docs/architecture.md").read_text().split("```")[1]
    listed = set(re.findall(r"^\s+\+-- ([a-z_]+)/", diagram, flags=re.M))

    assert listed, "no layers found in the architecture diagram"
    for name in sorted(listed):
        assert (ROOT / f"backend/app/{name}").is_dir(), (
            f"architecture.md lists {name}/ but it does not exist"
        )


def test_the_root_env_example_holds_only_backend_values():
    # Next.js reads .env from frontend/, so a frontend variable in the root example is silently
    # ignored and sends people looking in the wrong place.
    root_example = (ROOT / ".env.example").read_text()

    assert "API_ORIGIN" not in root_example
    assert (ROOT / "frontend/.env.example").exists()
    assert "API_ORIGIN" in (ROOT / "frontend/.env.example").read_text()


def test_no_script_sets_a_setting_that_no_longer_exists():
    # Removing api_token left a shell script exporting it; nothing caught that because the
    # earlier search only looked at Python and Markdown.
    import re

    settings_source = (ROOT / "backend/app/core/settings.py").read_text()
    known = {name.upper() for name in re.findall(r"^    ([a-z_]+): ", settings_source, flags=re.M)}
    known |= {"API_ORIGIN", "PYTHONPATH"}

    offenders = []
    for path in ROOT.rglob("*.sh"):
        if "node_modules" in str(path):
            continue
        for name in re.findall(r"^\s*export ([A-Z_]+)=", path.read_text(), flags=re.M):
            if name not in known:
                offenders.append(f"{path.name}: {name}")

    assert not offenders, f"scripts set unknown settings: {offenders}"


def test_no_secret_was_ever_committed():
    # The working-tree scan cannot see a secret that was committed and then deleted; it stays
    # in the pack file and in every clone. History is 0.5 MB, so scanning it costs nothing.
    import re
    import subprocess

    history = subprocess.run(
        ["git", "log", "-p", "--all"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout

    assert re.search(r"postgresql\+psycopg://[^:\s]+:[^@\s<]{6,}@", history) is None
    assert re.search(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}", history) is None
    for match in re.finditer(r"\b[0-9a-f]{48,}\b", history):
        assert len(set(match.group(0))) <= 2, "a 48+ character hex string is in the history"


# Discovered, not listed: a hand-written list is how the analytics router was missed.
GATED_ROUTERS = sorted(
    path.name
    for path in (ROOT / "backend/app/api").glob("*.py")
    # auth.py serves sign-in and the CSRF bootstrap; health.py is open on purpose.
    if path.name not in {"__init__.py", "auth.py", "health.py"}
)
GATES = ("current_user", "require_roles", "ADMIN", "AGENT", "SUPERVISOR")


@pytest.mark.parametrize("module", GATED_ROUTERS)
def test_every_privileged_route_checks_the_role(module):
    # A route added without a check would be open to any signed-in customer, and the
    # behavioural tests only cover the routes that already exist.
    import re

    source = (ROOT / f"backend/app/api/{module}").read_text()
    router_gated = "dependencies=[Depends(require_roles(" in source
    # A guard assigned to a name, such as VIEWER = require_roles(...), counts as a gate.
    aliases = re.findall(r"^(\w+)\s*=\s*require_roles\(", source, re.MULTILINE)
    gates = GATES + tuple(aliases)

    blocks = re.split(r"@router\.(?:get|post|patch)\(", source)[1:]
    ungated = []
    for block in blocks:
        # Decorator and parameter list: the gate can sit in either.
        header = block.split("):", 1)[0]
        if not any(gate in header for gate in gates) and not router_gated:
            ungated.append(header.strip().split("\n")[0][:40])

    assert not ungated, f"{module} routes without an auth check: {ungated}"


def test_the_router_list_is_not_empty():
    # A glob that silently matched nothing would make the test above pass for ever.
    assert "analytics.py" in GATED_ROUTERS
    assert "agent.py" in GATED_ROUTERS


def test_the_migration_and_seed_commands_do_not_need_pythonpath():
    # PYTHONPATH=backend puts the migrations directory on the import path, where it shadows the
    # installed alembic package and breaks `python -m alembic`.
    readme = (ROOT / "README.md").read_text()

    assert "PYTHONPATH=backend python -m alembic" not in readme
    assert "PYTHONPATH=backend python backend/scripts" not in readme


def test_the_seed_defaults_to_the_database_in_env():
    # Asking the parser itself, not grepping the source: optional arguments print in brackets.
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "backend/scripts/seed_demo.py", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "[--url URL]" in result.stdout, "--url must be optional, not required"


def test_the_env_file_and_scripts_do_not_depend_on_the_working_directory():
    # Both were relative: ".env" and "backend/alembic" resolve against the cwd, so the same
    # command worked from the repository root and failed from anywhere else.
    import os

    from app.core.settings import Settings

    configured = Settings.model_config["env_file"]
    assert os.path.isabs(configured), f"env_file must be absolute, got {configured}"
    assert configured == str(ROOT / ".env"), "env_file must point at the repository root"

    ini = (ROOT / "backend/alembic.ini").read_text()
    assert "script_location = %(here)s/alembic" in ini


def test_the_readme_start_command_finds_the_app_without_pythonpath():
    # `python -m uvicorn app.main:...` needs app importable; PYTHONPATH=backend used to supply
    # that, and it also put the migrations directory on the path.
    readme = (ROOT / "README.md").read_text()

    assert "--app-dir backend" in readme
    assert "PYTHONPATH=backend python -m uvicorn" not in readme


def test_empty_states_do_not_assert_things_that_may_be_untrue():
    # "Every submitted case has been claimed" describes a state that requires cases to exist;
    # on a fresh database the queue is empty because none were raised.
    from pathlib import Path

    agent_page = (Path(__file__).resolve().parents[2] / "frontend/app/agent/page.tsx").read_text()

    assert "Every submitted case has been claimed" not in agent_page
    assert "Cases appear here as soon as" in agent_page


def test_no_page_renders_a_raw_enum_value():
    # The agent queue showed UNRECOGNISED_TRANSACTION while every other screen humanised it.
    # Every page is checked, so the next one cannot repeat it.
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "frontend"
    pages = list(root.glob("app/**/*.tsx")) + list(root.glob("components/**/*.tsx"))
    offenders = []

    for path in pages:
        text = path.read_text()
        for field in ("status", "category", "case_type", "priority", "kind", "action"):
            printed = len(re.findall(rf"\{{\s*\w+\.{field}\s*\}}", text))
            # A React key is not text on the screen, so it must not count as rendering.
            as_attribute = len(re.findall(rf"{field}=\{{\s*\w+\.{field}\s*\}}", text)) + len(
                re.findall(rf"key=\{{\s*\w+\.{field}\s*\}}", text)
            )
            if printed > as_attribute:
                offenders.append(f"{path.name}: {field}")

    assert not offenders, f"raw enum values rendered: {offenders}"


def test_an_unrecoverable_session_sends_the_user_to_sign_in():
    # Refresh covers the 15-minute case. When the refresh token is gone too — 14 days, a logout
    # elsewhere, a password reset — the page must say so, not sit on empty panels.
    from pathlib import Path

    frontend = Path(__file__).resolve().parents[2] / "frontend"
    api = (frontend / "lib/api.ts").read_text()
    shell = (frontend / "components/AppShell.tsx").read_text()

    assert "onSessionExpired" in api, "the client must signal an unrecoverable session"
    assert "sessionExpired?.()" in api
    assert 'onSessionExpired(() => router.push("/login"))' in shell


def test_the_render_blueprint_matches_how_we_run_the_api():
    # A start command that drifts from the documented one is a deployment that fails on the
    # first request, long after the tests passed.
    import yaml

    blueprint = yaml.safe_load((ROOT / "render.yaml").read_text())
    service = blueprint["services"][0]

    assert "--app-dir backend" in service["startCommand"]
    assert "--factory" in service["startCommand"]
    assert "--host 0.0.0.0" in service["startCommand"], "Render only routes to a port on 0.0.0.0"
    assert service["healthCheckPath"] == "/api/v1/health"
    assert "backend/requirements.txt" in service["buildCommand"]

    keys = {item["key"] for item in service["envVars"]}
    assert {"DATABASE_URL", "JWT_SECRET", "PROXY_SECRET"} <= keys
    # Not CORS_ORIGINS: the frontend proxies /api, so the browser never calls the API
    # cross-origin, and requiring it forced the Vercel URL to exist first.
    assert "CORS_ORIGINS" not in keys
    hops = next(item for item in service["envVars"] if item["key"] == "TRUSTED_PROXY_HOPS")
    assert hops["value"] == "2", "Vercel sits in front of Render"


def test_the_readme_counts_match_the_code():
    # The summary line said 10 tables, 24 endpoints and 12 pages long after all three had grown.
    import re

    models = ROOT / "backend/app/models"
    tables = len(re.findall(r"__tablename__", "".join(p.read_text() for p in models.glob("*.py"))))
    endpoints = len(
        re.findall(
            r"^@router\.(?:get|post|patch|put|delete)\(",
            "".join(p.read_text() for p in (ROOT / "backend/app/api").glob("*.py")),
            re.MULTILINE,
        )
    )
    pages = len(list((ROOT / "frontend/app").glob("**/page.tsx")))

    readme = (ROOT / "README.md").read_text()
    assert f"{tables} of 15 tables, {endpoints} endpoints, {pages} pages" in readme, (
        f"README says something else; the code has {tables}, {endpoints}, {pages}"
    )


def test_the_database_doc_lists_every_migration_that_exists():
    # It still said "9 of 15, migrations 0001 to 0004" after 0005 and 0006 had shipped.
    import re

    versions = sorted(
        p.name[:4] for p in (ROOT / "backend/alembic/versions").glob("*.py") if p.name[:4].isdigit()
    )
    models = ROOT / "backend/app/models"
    tables = len(re.findall(r"__tablename__", "".join(p.read_text() for p in models.glob("*.py"))))

    doc = (ROOT / "docs/database-design.md").read_text()

    assert f"Migrations `0001` to `{versions[-1]}`" in doc, f"last migration is {versions[-1]}"
    assert f"Built so far: {tables} of 15" in doc, f"{tables} tables exist"


def test_the_demo_script_names_accounts_that_exist_in_the_seed():
    # A demo script that tells you to sign in as an account the seed does not create fails
    # live, in front of the room. The seed builds the customer emails at run time, so the
    # check runs the seed rather than grepping it.
    import re

    from app.database.base import Base
    from app.models.role import Role
    from app.models.user import User
    from scripts.seed_demo import build
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    script = (ROOT / "docs/demo-script.md").read_text()
    emails = set(re.findall(r"[a-z0-9.]+@example\.com", script))
    assert emails, "the script names at least one account"

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            session.add(Role(name=name, description=name))
        session.commit()
        build(session, seed=7, customers=3, per_customer=2)
        created = {user.email for user in session.query(User).all()}

    missing = sorted(emails - created)
    assert not missing, f"the demo script signs in as accounts the seed does not create: {missing}"


def test_the_demo_script_is_linked_from_the_readme():
    assert "docs/demo-script.md" in (ROOT / "README.md").read_text()


def test_the_numbers_quoted_in_the_demo_script_are_the_seeded_ones():
    # "Median resolution 3.0 h" is said out loud; it has to be what the seed produces.
    from app.database.base import Base
    from app.models.role import Role
    from app.services.analytics import summary
    from scripts.seed_demo import build
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            session.add(Role(name=name, description=name))
        session.commit()
        build(session, seed=7, customers=3, per_customer=18)
        resolution = summary(session)["resolution"]

    script = (ROOT / "docs/demo-script.md").read_text()
    assert f"{resolution['median_hours']:.1f} h" in script, resolution


def test_the_agent_page_transition_map_matches_the_backend():
    # The page keeps its own copy of the allowed transitions. If the two drift, the buttons
    # offer moves the API refuses, and the agent sees a 409 mid-demo.
    import re

    from app.services.cases import ALLOWED_TRANSITIONS

    source = (ROOT / "frontend/app/agent/[id]/page.tsx").read_text()
    block = source.split("const NEXT_STATUSES", 1)[1].split("};", 1)[0]
    page = {
        status: set(re.findall(r'"([A-Z_]+)"', targets))
        for status, targets in re.findall(r"(\w+):\s*\[([^\]]*)\]", block)
    }

    assert page, "the map was not parsed"
    assert page == ALLOWED_TRANSITIONS, "the agent page and the backend disagree"


def test_the_frontend_category_lists_match_the_backend():
    # The new-case form offers its own copy of the categories. A drift means a 422 on submit,
    # in front of the room.
    import re

    from app.models.case import DISPUTE_CATEGORIES, REQUEST_CATEGORIES

    source = (ROOT / "frontend/lib/cases.ts").read_text()

    def parse(name: str) -> set[str]:
        block = source.split(f"export const {name} = [", 1)[1].split("];", 1)[0]
        return set(re.findall(r'"([A-Z_]+)"', block))

    assert parse("DISPUTE_CATEGORIES") == set(DISPUTE_CATEGORIES)
    assert parse("REQUEST_CATEGORIES") == set(REQUEST_CATEGORIES)


def test_humanise_is_defined_once():
    # It was defined in both lib/cases.ts and lib/format.ts; a fix to one would miss the other.
    root = ROOT / "frontend/lib"
    definitions = [
        path.name for path in root.glob("*.ts") if "export function humanise" in path.read_text()
    ]

    assert definitions == ["format.ts"], definitions


def test_the_transaction_status_filter_matches_the_backend():
    # The filter is hard-coded in the page; a status the backend does not know returns an
    # empty list rather than an error, which looks like "no transactions" mid-demo.
    import re

    from app.models.transaction import TRANSACTION_STATUSES

    source = (ROOT / "frontend/app/transactions/page.tsx").read_text()
    offered = set(re.findall(r'<option value="([A-Z_]+)"', source))

    assert offered == set(TRANSACTION_STATUSES), offered


def test_the_case_type_choices_match_the_backend():
    import re

    from app.models.case import CASE_TYPES

    source = (ROOT / "frontend/app/cases/new/page.tsx").read_text()
    offered = set(re.findall(r'<option value="([A-Z_]+)"', source))

    assert offered == set(CASE_TYPES), offered


def test_every_setting_is_in_the_env_example():
    # PROXY_SECRET and TRUSTED_PROXY_HOPS were added and never reached .env.example, so anyone
    # copying it never learned they existed.
    from app.core.settings import Settings

    example = (ROOT / ".env.example").read_text()

    missing = [name.upper() for name in Settings.model_fields if name.upper() not in example]
    assert not missing, f"settings missing from .env.example: {missing}"


def test_every_frontend_variable_is_in_its_env_example():
    example = (ROOT / "frontend/.env.example").read_text()

    for name in ("API_ORIGIN", "API_PROXY_SECRET"):
        assert name in example, name


def test_every_test_named_in_the_docs_exists():
    # docs/security.md says "the test that would fail if this regressed" and names it. A
    # renamed test leaves the claim pointing at nothing, and the reader finds no such test.
    import re

    docs = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    named = set()
    for doc in docs:
        named |= set(re.findall(r"`(test_[a-z0-9_]+)`", doc.read_text()))

    existing = set()
    for path in (ROOT / "backend/tests").glob("test_*.py"):
        existing |= set(re.findall(r"def (test_[a-z0-9_]+)", path.read_text()))

    missing = sorted(named - existing)
    assert not missing, f"the docs cite tests that do not exist: {missing}"
    assert named, "the check found no test names, so it proves nothing"


def test_the_api_sets_security_headers():
    # The API returns JSON and nothing else, so its policy can be the strictest one.
    from app.core.headers import API_SECURITY_HEADERS

    assert API_SECURITY_HEADERS["X-Content-Type-Options"] == "nosniff"
    assert API_SECURITY_HEADERS["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in API_SECURITY_HEADERS["Content-Security-Policy"]


def test_the_frontend_sets_a_content_security_policy():
    config = (ROOT / "frontend/next.config.ts").read_text()

    assert "Content-Security-Policy" in config
    assert "frame-ancestors 'none'" in config
    assert "X-Frame-Options" in config


def test_the_migration_compile_step_works_with_the_ci_environment():
    # The guard that refuses local storage in production broke this CI step: it runs with
    # APP_ENV=production and nothing else. Compiling here catches that before the push.
    import os
    import subprocess
    import sys

    env = {
        **os.environ,
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/db",
        "JWT_SECRET": "b" * 40,
        "CORS_ORIGINS": '["http://localhost:3000"]',
        "STORAGE_BACKEND": "supabase",
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_SERVICE_KEY": "test-service-key",
    }

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head", "--sql"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr[-600:]
    assert "CREATE TABLE" in result.stdout
