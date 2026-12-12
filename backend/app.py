from __future__ import annotations

import io
import json
import os
import re
import secrets
import threading
import uuid
import zipfile
from datetime import date, datetime, timezone
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlparse

import psycopg


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
DATA_FILE = Path(__file__).resolve().parent / "data" / "store.json"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 1024 * 1024
STORE_LOCK = threading.Lock()
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://confconnect:confconnect@db:5432/confconnect",
)
SESSION_COOKIE = "confconnect_session"
SESSION_DAYS = 7


class AppError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def new_store() -> dict:
    return {
        "conferences": [],
        "checks": [],
        "notifications": [],
        "credits": {"marketing": 40, "paper": 3},
        "user": None,
    }


def load_store() -> dict:
    if not DATA_FILE.exists():
        return new_store()
    try:
        with DATA_FILE.open("r", encoding="utf-8") as data_file:
            store = json.load(data_file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read app data at {DATA_FILE}: {error}") from error
    if not isinstance(store, dict) or not {
        "conferences",
        "checks",
        "notifications",
        "credits",
        "user",
    }.issubset(store):
        raise RuntimeError(f"App data at {DATA_FILE} has an invalid structure.")
    return store


def save_store(store: dict) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = DATA_FILE.with_suffix(".tmp")
    try:
        with temporary_file.open("w", encoding="utf-8", newline="\n") as data_file:
            json.dump(store, data_file, ensure_ascii=False, indent=2)
            data_file.write("\n")
        temporary_file.replace(DATA_FILE)
    except OSError as error:
        raise RuntimeError(f"Could not save app data at {DATA_FILE}: {error}") from error


def ensure_database() -> None:
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id UUID PRIMARY KEY,
                    name VARCHAR(120) NOT NULL,
                    email VARCHAR(254) NOT NULL UNIQUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cursor.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique
                ON users (LOWER(email))
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TIMESTAMPTZ NOT NULL
                )
                """
            )
            cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS sessions_expires_at_idx
                ON sessions (expires_at)
                """
            )


def get_session_user(session_token: str | None) -> dict | None:
    if not session_token:
        return None
    token_hash = sha256(session_token.encode("utf-8")).hexdigest()
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT u.id::text, u.name, u.email, u.created_at, u.updated_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = %s AND s.expires_at > NOW()
                """,
                (token_hash,),
            )
            row = cursor.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "name": row[1],
        "email": row[2],
        "createdAt": row[3].isoformat(),
        "updatedAt": row[4].isoformat(),
    }


def create_session(user_id: str) -> str:
    session_token = secrets.token_urlsafe(32)
    token_hash = sha256(session_token.encode("utf-8")).hexdigest()
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO sessions (token_hash, user_id, expires_at)
                VALUES (%s, %s, NOW() + (%s * INTERVAL '1 day'))
                """,
                (token_hash, user_id, SESSION_DAYS),
            )
    return session_token


def delete_session(session_token: str | None) -> None:
    if not session_token:
        return
    token_hash = sha256(session_token.encode("utf-8")).hexdigest()
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))


def save_user(name: str, email: str) -> dict:
    user_id = uuid.uuid4()
    with psycopg.connect(DATABASE_URL, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users (id, name, email)
                VALUES (%s, %s, %s)
                ON CONFLICT (email) DO UPDATE
                SET name = EXCLUDED.name,
                    updated_at = NOW()
                RETURNING id::text, name, email, created_at, updated_at
                """,
                (user_id, name, email),
            )
            row = cursor.fetchone()
    return {
        "id": row[0],
        "name": row[1],
        "email": row[2],
        "createdAt": row[3].isoformat(),
        "updatedAt": row[4].isoformat(),
    }


def validate_document(filename: str, content: bytes) -> tuple[str, str]:
    if not filename or not filename.strip():
        raise AppError("Choose a paper file to run checks.")
    if not content:
        raise AppError("The selected file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError("Files must be 20 MB or smaller.", 413)

    extension = Path(filename).suffix.lower()
    if extension == ".pdf":
        if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-2048:]:
            raise AppError("This PDF looks incomplete or unreadable. Please export it again.")
        return "PDF structure", "The PDF header and end marker are present."

    if extension == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                members = set(archive.namelist())
        except zipfile.BadZipFile as error:
            raise AppError("This DOCX file is not a readable Office document.") from error
        if not {"[Content_Types].xml", "word/document.xml"}.issubset(members):
            raise AppError("This DOCX is missing its document content.")
        return "DOCX structure", "The document package contains the required Word files."

    if extension == ".zip":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                paper_files = [
                    name for name in archive.namelist()
                    if not name.endswith("/") and Path(name).suffix.lower() in {".pdf", ".docx"}
                ]
        except zipfile.BadZipFile as error:
            raise AppError("This ZIP file is not readable.") from error
        if not paper_files:
            raise AppError("The ZIP must contain at least one PDF or DOCX paper.")
        return "ZIP package", f"Found {len(paper_files)} PDF or DOCX paper file(s)."

    raise AppError("Choose a PDF, DOCX, or ZIP file.")


def parse_multipart(content_type: str, body: bytes) -> dict[str, tuple[str, bytes] | str]:
    message = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
        + body
    )
    form = BytesParser(policy=policy.default).parsebytes(message)
    if not form.is_multipart():
        raise AppError("The upload form could not be read.")

    fields: dict[str, tuple[str, bytes] | str] = {}
    for part in form.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename is not None:
            fields[name] = (Path(filename.replace("\\", "/")).name, payload)
        else:
            charset = part.get_content_charset() or "utf-8"
            try:
                fields[name] = payload.decode(charset)
            except (LookupError, UnicodeDecodeError) as error:
                raise AppError(f"The {name} field has an invalid text encoding.") from error
    return fields


class ConfConnectHandler(BaseHTTPRequestHandler):
    server_version = "ConfConnect/1.0"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            self.send_json({"status": "ok"})
            return
        if path == "/api/state":
            with STORE_LOCK:
                store = load_store()
                try:
                    store["user"] = get_session_user(self.session_token())
                except psycopg.Error as error:
                    self.send_json({"error": "Could not connect to the PostgreSQL database."}, 503)
                    return
                self.send_json(store)
            return
        if path == "/":
            self.serve_frontend("index.html", "text/html; charset=utf-8")
            return
        if path == "/styles.css":
            self.serve_frontend("styles.css", "text/css; charset=utf-8")
            return
        if path == "/app.js":
            self.serve_frontend("app.js", "text/javascript; charset=utf-8")
            return
        self.send_json({"error": "Not found."}, 404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/login":
                self.login()
            elif path == "/api/logout":
                self.logout()
            elif path == "/api/conferences":
                self.create_conference()
            elif path == "/api/papers/check":
                self.check_paper()
            elif path == "/api/credits/top-up":
                self.top_up_credits()
            elif path == "/api/ai":
                self.ask_local_assistant()
            else:
                self.send_json({"error": "Not found."}, 404)
        except AppError as error:
            self.send_json({"error": str(error)}, error.status)

    def login(self) -> None:
        payload = self.read_json()
        name = clean_text(payload.get("name"), "Name", 120)
        email = clean_text(payload.get("email"), "Email", 254).lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise AppError("Enter a valid email address.")
        try:
            ensure_database()
            user = save_user(name, email)
            session_token = create_session(user["id"])
        except psycopg.Error as error:
            raise AppError("Could not connect to the PostgreSQL database.", 503) from error

        with STORE_LOCK:
            store = load_store()
            store["user"] = user
            save_store(store)
            cookie = (
                f"{SESSION_COOKIE}={session_token}; HttpOnly; Path=/; "
                f"Max-Age={SESSION_DAYS * 24 * 60 * 60}; SameSite=Lax"
            )
            self.send_json({"user": user, "state": store}, 200, cookie)

    def logout(self) -> None:
        try:
            delete_session(self.session_token())
        except psycopg.Error as error:
            raise AppError("Could not connect to the PostgreSQL database.", 503) from error
        with STORE_LOCK:
            store = load_store()
            store["user"] = None
            save_store(store)
        cookie = f"{SESSION_COOKIE}=; HttpOnly; Path=/; Max-Age=0; SameSite=Lax"
        self.send_json({"state": store}, 200, cookie)

    def session_token(self) -> str | None:
        cookies = SimpleCookie()
        cookies.load(self.headers.get("Cookie", ""))
        morsel = cookies.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def read_body(self, limit: int = MAX_REQUEST_BYTES) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise AppError("The request size is invalid.") from error
        if length <= 0:
            raise AppError("The request body is empty.")
        if length > limit:
            raise AppError("The request is too large.", 413)
        body = self.rfile.read(length)
        if len(body) != length:
            raise AppError("The request body was incomplete.")
        return body

    def read_json(self) -> dict:
        body = self.read_body()
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AppError("The request must contain valid JSON.") from error
        if not isinstance(payload, dict):
            raise AppError("The request must be a JSON object.")
        return payload

    def create_conference(self) -> None:
        payload = self.read_json()
        title = clean_text(payload.get("title"), "Conference name", 120)
        location = clean_text(payload.get("location"), "Location", 120)
        conference_date = clean_text(payload.get("date"), "Date", 10)
        description = clean_text(payload.get("description", ""), "Description", 500, required=False)
        try:
            date.fromisoformat(conference_date)
        except ValueError as error:
            raise AppError("Enter a valid conference date.") from error

        conference = {
            "id": uuid.uuid4().hex,
            "title": title,
            "location": location,
            "date": conference_date,
            "description": description,
        }
        with STORE_LOCK:
            store = load_store()
            store["conferences"].append(conference)
            store["conferences"].sort(key=lambda item: item["date"])
            save_store(store)
            self.send_json({"conference": conference, "state": store}, 201)

    def check_paper(self) -> None:
        body = self.read_body()
        fields = parse_multipart(self.headers.get("Content-Type", ""), body)
        upload = fields.get("file")
        if not isinstance(upload, tuple):
            raise AppError("Choose a paper file to run checks.")
        venue = fields.get("venue", "IEEE")
        description = fields.get("description", "")
        if not isinstance(venue, str) or venue not in {"IEEE", "ACM", "Springer", "Elsevier", "Other"}:
            raise AppError("Choose a supported publisher.")
        if not isinstance(description, str) or len(description) > 500:
            raise AppError("The description must be 500 characters or fewer.")

        filename, content = upload
        check_name, check_detail = validate_document(filename, content)
        with STORE_LOCK:
            store = load_store()
            if store["credits"]["paper"] < 1:
                raise AppError("You are out of Paper Sentinel credits. Visit Marketing to add demo credits.", 402)
            store["credits"]["paper"] -= 1
            result = {
                "id": uuid.uuid4().hex,
                "filename": filename,
                "venue": venue,
                "description": description.strip(),
                "createdAt": datetime.now(timezone.utc).isoformat(),
                "checks": [
                    {"label": "File type", "detail": f"{Path(filename).suffix[1:].upper()} is supported.", "passed": True},
                    {"label": check_name, "detail": check_detail, "passed": True},
                    {"label": "Publisher selection", "detail": f"Submission prepared for {venue}.", "passed": True},
                ],
                "notice": (
                    "Local demo checks only. This app does not detect plagiarism, assess research quality, "
                    "or contact publishers."
                ),
            }
            store["checks"].insert(0, result)
            store["checks"] = store["checks"][:50]
            save_store(store)
            self.send_json({"check": result, "state": store}, 201)

    def top_up_credits(self) -> None:
        payload = self.read_json()
        amount = payload.get("amount")
        if type(amount) is not int:
            raise AppError("Choose a valid credit pack.")
        if amount not in {10, 20, 100}:
            raise AppError("Choose a 10, 20, or 100 credit demo pack.")
        with STORE_LOCK:
            store = load_store()
            store["credits"]["marketing"] += amount
            save_store(store)
            self.send_json({"state": store, "demo": True}, 200)

    def ask_local_assistant(self) -> None:
        payload = self.read_json()
        question = clean_text(payload.get("question"), "Question", 500)
        answer = (
            "I can help you get started: add a conference from the Conferences page, or upload a PDF, "
            "DOCX, or ZIP in Paper Sentinel. Paper checks and credit top-ups are local demo features; "
            "this assistant does not send your question to an AI service."
        )
        if re.search(r"\b(conference|event|schedule|organize)\b", question, re.IGNORECASE):
            answer = (
                "To plan an event, open Conferences and choose New conference. Add its name, date, "
                "location, and a short description; it will appear on your dashboard."
            )
        elif re.search(r"\b(paper|pdf|docx|sentinel|publisher)\b", question, re.IGNORECASE):
            answer = (
                "Open Paper Sentinel, select IEEE, ACM, Springer, Elsevier, or Other, then upload a "
                "PDF, DOCX, or ZIP containing one. The local demo checks file packaging only—not "
                "plagiarism or research quality."
            )
        self.send_json({"answer": answer, "demo": True})

    def serve_frontend(self, filename: str, content_type: str) -> None:
        file_path = FRONTEND / filename
        try:
            content = file_path.read_bytes()
        except OSError as error:
            raise RuntimeError(f"Could not read frontend file {file_path}: {error}") from error
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, payload: dict, status: int = 200, cookie: str | None = None) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {self.address_string()} {format % args}")


def clean_text(value: object, label: str, limit: int, required: bool = True) -> str:
    if not isinstance(value, str):
        raise AppError(f"{label} must be text.")
    result = value.strip()
    if required and not result:
        raise AppError(f"{label} is required.")
    if len(result) > limit:
        raise AppError(f"{label} must be {limit} characters or fewer.")
    return result


def main() -> None:
    host = os.environ.get("HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("PORT", "8000"))
    except ValueError as error:
        raise SystemExit("PORT must be a valid number.") from error
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be between 1 and 65535.")

    try:
        ensure_database()
        print("PostgreSQL database is ready.")
    except psycopg.Error as error:
        print(f"Warning: PostgreSQL is not available: {error}")

    server = ThreadingHTTPServer((host, port), ConfConnectHandler)
    print(f"ConfConnect is running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ConfConnect.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
