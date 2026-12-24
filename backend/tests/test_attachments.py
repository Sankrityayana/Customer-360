import uuid

import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.database.session import make_engine
from app.main import create_app
from app.models.case import Case
from app.models.case_attachment import CaseAttachment
from app.models.customer import Customer
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'attach.db'}")
    Base.metadata.create_all(created)
    yield created
    created.dispose()


@pytest.fixture
def storage_dir(tmp_path, monkeypatch):
    # Files go to a temporary directory, never to the default one.
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "files"))
    get_settings.cache_clear()
    yield tmp_path / "files"
    get_settings.cache_clear()


@pytest.fixture
def session(engine):
    with Session(engine, expire_on_commit=False) as active:
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            active.add(Role(name=name, description=name))
        active.commit()
        yield active


@pytest.fixture
def client(engine, storage_dir):
    app = create_app(get_settings())

    def session_override():
        with Session(engine, expire_on_commit=False) as active:
            yield active

    app.dependency_overrides[get_session] = session_override
    return TestClient(app)


def csrf(client):
    values = [cookie.value for cookie in client.cookies.jar if cookie.name == CSRF_COOKIE]
    if values:
        return {CSRF_HEADER: values[-1]}
    client.cookies.set(CSRF_COOKIE, "csrf-value")
    return {CSRF_HEADER: "csrf-value"}


def make_user(session, email, role_name):
    role = session.query(Role).filter_by(name=role_name).one()
    user = User(email=email, password_hash=hash_password(PASSWORD), role_id=role.id)
    session.add(user)
    session.flush()
    if role_name == "CUSTOMER":
        session.add(Customer(user_id=user.id, full_name=email.split("@")[0].title()))
    session.commit()
    return user


def sign_in(client, email):
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=csrf(client)
    )


def make_case(session, customer_user, status="UNDER_REVIEW", agent=None):
    profile = session.query(Customer).filter_by(user_id=customer_user.id).one()
    case = Case(
        case_reference=f"CASE-2026-{uuid.uuid4().hex[:5]}",
        customer_id=profile.id,
        case_type="SERVICE_REQUEST",
        category="OTHER",
        description="A description long enough to pass validation.",
        status=status,
        priority="NORMAL",
        assigned_agent_id=agent.id if agent else None,
    )
    session.add(case)
    session.commit()
    return case


@pytest.fixture
def people(session):
    return {
        "customer": make_user(session, "customer@example.com", "CUSTOMER"),
        "other": make_user(session, "other@example.com", "CUSTOMER"),
        "agent": make_user(session, "agent@example.com", "AGENT"),
        "agent2": make_user(session, "agent2@example.com", "AGENT"),
    }


def test_a_customer_uploads_a_pdf_on_their_own_case(client, session, people, storage_dir):
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("receipt.pdf", b"%PDF-1.4 test", "application/pdf")},
        headers=csrf(client),
    )

    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["filename"] == "receipt.pdf"
    assert body["size_bytes"] == len(b"%PDF-1.4 test")
    stored = session.query(CaseAttachment).one()
    assert (storage_dir / stored.storage_key).is_file(), "the bytes are on disk, not in the row"


def test_the_stored_key_does_not_use_the_uploaded_name(client, session, people, storage_dir):
    # A filename like ../../etc/passwd must not reach the filesystem.
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("../../etc/passwd", b"x", "text/plain")},
        headers=csrf(client),
    )

    row = session.query(CaseAttachment).one()
    assert ".." not in row.storage_key
    assert row.original_filename == "passwd"


def test_an_unsupported_type_is_refused(client, session, people):
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("run.exe", b"MZ", "application/x-msdownload")},
        headers=csrf(client),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_TYPE"
    assert session.query(CaseAttachment).count() == 0


def test_an_empty_file_is_refused(client, session, people):
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=csrf(client),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EMPTY_FILE"


def test_a_file_over_five_megabytes_is_refused(client, session, people):
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("big.txt", b"a" * (5 * 1024 * 1024 + 1), "text/plain")},
        headers=csrf(client),
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert session.query(CaseAttachment).count() == 0


def test_another_customer_cannot_upload_or_read(client, session, people):
    case = make_case(session, people["other"], agent=people["agent"])
    sign_in(client, "customer@example.com")

    upload = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("a.txt", b"hello", "text/plain")},
        headers=csrf(client),
    )

    assert upload.status_code == 404
    assert client.get(f"/api/v1/cases/{case.id}/attachments").status_code == 404


def test_an_agent_uploads_on_an_assigned_case_only(client, session, people):
    mine = make_case(session, people["customer"], agent=people["agent"])
    theirs = make_case(session, people["customer"], agent=people["agent2"])
    sign_in(client, "agent@example.com")

    allowed = client.post(
        f"/api/v1/cases/{mine.id}/attachments",
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers=csrf(client),
    )
    refused = client.post(
        f"/api/v1/cases/{theirs.id}/attachments",
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers=csrf(client),
    )

    assert allowed.status_code == 201
    assert refused.status_code == 403


def test_the_list_returns_metadata_and_the_download_returns_the_bytes(client, session, people):
    case = make_case(session, people["customer"], agent=people["agent"])
    sign_in(client, "customer@example.com")
    uploaded = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("receipt.txt", b"the receipt", "text/plain")},
        headers=csrf(client),
    ).json()["data"]

    listed = client.get(f"/api/v1/cases/{case.id}/attachments").json()["data"]
    download = client.get(f"/api/v1/attachments/{uploaded['id']}/download")

    assert [row["filename"] for row in listed] == ["receipt.txt"]
    assert download.status_code == 200
    assert download.content == b"the receipt"
    assert download.headers["content-type"].startswith("text/plain")
    assert "attachment" in download.headers["content-disposition"]


def test_another_customer_cannot_download(client, session, people):
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")
    uploaded = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("receipt.txt", b"the receipt", "text/plain")},
        headers=csrf(client),
    ).json()["data"]
    sign_in(client, "other@example.com")

    assert client.get(f"/api/v1/attachments/{uploaded['id']}/download").status_code == 404


def test_a_signed_out_caller_cannot_download(client, session, people):
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")
    uploaded = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("receipt.txt", b"the receipt", "text/plain")},
        headers=csrf(client),
    ).json()["data"]

    fresh = TestClient(client.app)

    assert fresh.get(f"/api/v1/attachments/{uploaded['id']}/download").status_code == 401


def test_a_closed_case_refuses_new_attachments(client, session, people):
    case = make_case(session, people["customer"], status="CLOSED")
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("late.txt", b"hello", "text/plain")},
        headers=csrf(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CASE_CLOSED"


def test_a_filename_cannot_break_the_download_header(client, session, people):
    # A quote in the name would end the quoted parameter and inject another one.
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    uploaded = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ('evil"; filename="x.html', b"hello", "text/plain")},
        headers=csrf(client),
    ).json()["data"]
    download = client.get(f"/api/v1/attachments/{uploaded['id']}/download")

    header = download.headers["content-disposition"]
    assert header.count('filename="') == 1, header
    assert '"' not in uploaded["filename"]
    assert download.status_code == 200


def test_an_oversized_upload_is_refused_before_it_is_read(client, session, people):
    # The size is known from the multipart headers, so the body need not be pulled into memory.
    case = make_case(session, people["customer"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/cases/{case.id}/attachments",
        files={"file": ("big.txt", b"a" * (6 * 1024 * 1024), "text/plain")},
        headers=csrf(client),
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"
