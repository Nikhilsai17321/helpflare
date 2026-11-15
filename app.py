from __future__ import annotations

import hmac
import json
import math
import os
import queue
import re
import secrets
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, session, stream_with_context, url_for
from sqlalchemy import Boolean, Date, DateTime, JSON, String, Text, create_engine, inspect, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from matching import matched_need_terms, region_is_supported


ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / "instance"
INSTANCE.mkdir(exist_ok=True)
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(INSTANCE / 'helpflare.db').as_posix()}",
)
engine_options: dict[str, Any] = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite:"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
EPASS_PORTAL_URL = "https://telanganaepass.cgg.gov.in/"
_ADMIN_LOGIN_WINDOW_SECONDS = 15 * 60
_ADMIN_LOGIN_MAX_ATTEMPTS = 5
_admin_login_attempts: dict[str, list[float]] = {}
_admin_login_attempts_lock = threading.Lock()
_user_login_attempts: dict[str, list[float]] = {}
_user_login_attempts_lock = threading.Lock()
_invalid_user_password_hash = generate_password_hash("dummy password verification")

app = Flask(__name__)
if os.getenv("HELPFLARE_BEHIND_PROXY", "").lower() == "true":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config.update(
    SECRET_KEY=os.getenv("HELPFLARE_SECRET_KEY") or secrets.token_hex(32),
    ADMIN_PASSWORD=os.getenv("HELPFLARE_ADMIN_PASSWORD"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=os.getenv("HELPFLARE_COOKIE_SECURE", "").lower() == "true",
    SESSION_COOKIE_SAMESITE="Lax",
)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024


class Base(DeclarativeBase):
    pass


class SupportProgram(Base):
    __tablename__ = "support_programs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    needs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    regions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    eligibility_checks: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    documents: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    deadline_notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    application_steps: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_verified_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="published")
    screening_profile: Mapped[str | None] = mapped_column(String(40), nullable=True, default="manual")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class UserAccount(Base):
    __tablename__ = "user_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class EventHub:
    # shortcut: events are process-local; use Redis pub/sub before running multiple web workers.
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()
        self._revision = 0

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        listener: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=1)
        with self._lock:
            self._subscribers.add(listener)
            listener.put({"revision": self._revision, "action": "connected"})
        return listener

    def unsubscribe(self, listener: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(listener)

    def publish(self, action: str) -> None:
        with self._lock:
            self._revision += 1
            event = {"revision": self._revision, "action": action}
            for listener in tuple(self._subscribers):
                if listener.full():
                    try:
                        listener.get_nowait()
                    except queue.Empty:
                        pass
                try:
                    listener.put_nowait(event)
                except queue.Full:
                    pass


events = EventHub()
SCREENING_PROFILES = {"manual", "epass_post_matric", "cheyutha_bpl", "pmay_u2"}
ANSWER_VALUES = {"yes", "no", "unknown"}
INCOME_BANDS = {
    "upto_100k": (0, 100_000),
    "100k_150k": (100_000, 150_000),
    "150k_200k": (150_000, 200_000),
    "200k_250k": (200_000, 250_000),
    "250k_300k": (250_000, 300_000),
    "300k_600k": (300_000, 600_000),
    "600k_900k": (600_000, 900_000),
    "over_900k": (900_000, None),
    "unknown": (None, None),
}


def _eligibility_answers(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("Eligibility answers must be an object.")
    allowed = {
        "post_matric_student", "welfare_category", "residence_type", "annual_income_band",
        "epass_excluded_course_or_admission", "application_type", "epass_renewal_requirements_met",
        "bpl_card", "cheyutha_coverage_confirmed", "owns_pucca_house", "prior_housing_benefit",
    }
    if set(value) - allowed:
        raise ValueError("Eligibility answers contain an unsupported field.")

    answers: dict[str, Any] = {}
    for field in (allowed - {"welfare_category", "residence_type", "annual_income_band", "application_type"}):
        answer = value.get(field, "unknown")
        if not isinstance(answer, str) or answer not in ANSWER_VALUES:
            raise ValueError(f"{field.replace('_', ' ').capitalize()} must be yes, no, or unknown.")
        answers[field] = answer

    category = value.get("welfare_category", "unknown")
    if not isinstance(category, str) or category not in {"SC", "ST", "BC", "EBC", "Minority", "Disabled Welfare", "Other", "unknown"}:
        raise ValueError("Choose a listed welfare category or unknown.")
    answers["welfare_category"] = category

    residence = value.get("residence_type", "unknown")
    if not isinstance(residence, str) or residence not in {"rural", "urban", "unknown"}:
        raise ValueError("Residence type must be rural, urban, or unknown.")
    answers["residence_type"] = residence

    application_type = value.get("application_type", "unknown")
    if not isinstance(application_type, str) or application_type not in {"fresh", "renewal", "unknown"}:
        raise ValueError("Application type must be fresh, renewal, or unknown.")
    answers["application_type"] = application_type

    income_band = value.get("annual_income_band", "unknown")
    if not isinstance(income_band, str) or income_band not in INCOME_BANDS:
        raise ValueError("Choose a listed annual income range or unknown.")
    answers["annual_income_band"] = income_band
    return answers


def _screen_eligibility(program: SupportProgram, answers: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, str]] = []

    def add(result: str, message: str) -> None:
        checks.append({"result": result, "message": message})

    def yes_no(field: str, message: str, *, expected: str = "yes") -> None:
        answer = answers.get(field, "unknown")
        if answer == "unknown":
            add("unknown", f"Needs checking — {message}")
        elif answer == expected:
            add("pass", f"Matches the listed check — {message}")
        else:
            add("conflict", f"Possible conflict — {message}")

    profile = program.screening_profile or "manual"
    if profile == "epass_post_matric":
        yes_no("post_matric_student", "the ePASS lead is for eligible post-matric students")
        category = answers.get("welfare_category", "unknown")
        if category == "unknown":
            add("unknown", "Needs checking — confirm your ePASS welfare category.")
            income_limit = None
        elif category == "Other":
            add("conflict", "Possible conflict — the listed ePASS categories do not include Other.")
            income_limit = None
        else:
            income_limit = {
                "SC": 250_000,
                "ST": 200_000,
                "BC": 150_000,
                "EBC": 150_000,
                "Minority": 150_000,
                "Disabled Welfare": 100_000,
            }.get(category)
            if category in {"BC", "EBC", "Minority"}:
                residence = answers.get("residence_type", "unknown")
                if residence == "unknown":
                    income_limit = None
                    add("unknown", "Needs checking — confirm whether your residence is rural or urban for the ePASS income rule.")
                elif residence == "urban":
                    income_limit = 200_000
        income_band = answers.get("annual_income_band", "unknown")
        if income_limit is not None:
            lower, upper = INCOME_BANDS[income_band]
            if income_band == "unknown":
                add("unknown", "Needs checking — compare annual family income with the current ePASS limit for your category.")
            elif upper is not None and upper <= income_limit:
                add("pass", "Annual family income is within the ePASS limit listed for this category and location.")
            elif lower is not None and lower > income_limit:
                add("conflict", "Annual family income is above the ePASS limit listed for this category and location.")
            else:
                add("unknown", "Needs checking — the selected income range crosses the ePASS limit for this category; confirm the exact rule.")
        yes_no(
            "epass_excluded_course_or_admission",
            "part-time, online, correspondence, sponsored, management-quota, and spot admissions are excluded",
            expected="no",
        )
        application_type = answers.get("application_type", "unknown")
        if application_type == "unknown":
            add("unknown", "Needs checking — choose fresh or renewal; renewal has additional requirements.")
        elif application_type == "renewal":
            yes_no(
                "epass_renewal_requirements_met",
                "renewal requires the listed attendance and promotion conditions",
            )
        else:
            add("pass", "You selected a fresh application; confirm current course and admission rules on ePASS.")
    elif profile == "cheyutha_bpl":
        yes_no("bpl_card", "the Telangana district page lists BPL-card families as beneficiaries")
        yes_no(
            "cheyutha_coverage_confirmed",
            "the hospital and treatment package need confirmation with the Trust or hospital",
        )
    elif profile == "pmay_u2":
        yes_no("residence_type", "PMAY-U 2.0 is for eligible urban households", expected="urban")
        yes_no("owns_pucca_house", "the beneficiary family must not own a pucca house anywhere in India", expected="no")
        yes_no(
            "prior_housing_benefit",
            "a benefit from a Central, State, or local government housing scheme in the previous 20 years can affect eligibility",
            expected="no",
        )
        income_band = answers.get("annual_income_band", "unknown")
        if income_band == "unknown":
            add("unknown", "Needs checking — confirm the applicable household-income band for your PMAY-U 2.0 route.")
        elif income_band != "over_900k":
            add("unknown", "Needs checking — confirm the applicable EWS, LIG, or MIG income limit and your household's PMAY-U 2.0 route.")
        else:
            add("unknown", "Needs checking — income is above the national bands, and State/UT criteria can vary.")
    else:
        add("unknown", "No structured screening is configured for this record; review its official eligibility checks.")

    results = {check["result"] for check in checks}
    status = "possible_conflict" if "conflict" in results else "needs_check" if "unknown" in results else "no_conflict_found"
    summary = {
        "no_conflict_found": "No conflict found in the checks you answered. This is not an eligibility decision.",
        "needs_check": "Some checks are unanswered or need confirmation with the official source.",
        "possible_conflict": "An answer conflicts with at least one listed check. Confirm the rule with the official source before ruling it out.",
    }[status]
    return {"status": status, "summary": summary, "checks": checks}


def _program_json(
    program: SupportProgram,
    *,
    matched: list[str] | None = None,
    answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": program.id,
        "name": program.name,
        "description": program.description,
        "category": program.category,
        "regions": program.regions or [],
        "eligibility_checks": program.eligibility_checks or [],
        "documents": program.documents or [],
        "deadline_notes": program.deadline_notes or "",
        "application_steps": program.application_steps or [],
        "source_name": program.source_name,
        "source_url": program.source_url,
        "last_verified_on": program.last_verified_on.isoformat() if program.last_verified_on else None,
        "is_demo": program.is_demo,
        "updated_at": program.updated_at.isoformat() if program.updated_at else None,
    }
    if matched is not None:
        result["matched_needs"] = matched
        result["eligibility_screening"] = _screen_eligibility(program, answers or {})
    return result


def _valid_https_url(value: str) -> bool:
    try:
        parts = urlsplit(value.strip())
        hostname = parts.hostname
        parts.port  # Access validates that an explicit port is in range.
        return parts.scheme == "https" and bool(hostname) and not parts.username and not parts.password
    except ValueError:
        return False


def _string_list(value: Any, label: str, *, required: bool = False, limit: int = 24) -> list[str]:
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"{label} must be a list with at most {limit} items.")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item.strip()) > 160:
            raise ValueError(f"Every {label} item must be 1–160 characters.")
        cleaned = item.strip()
        if cleaned not in result:
            result.append(cleaned)
    if required and not result:
        raise ValueError(f"Add at least one {label} item.")
    return result


def _admin_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Send a JSON object.")
    text_fields = {"name": 160, "description": 1600, "category": 80, "source_name": 160}
    cleaned: dict[str, Any] = {}
    for field, limit in text_fields.items():
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
            raise ValueError(f"{field.replace('_', ' ').capitalize()} is required and must be at most {limit} characters.")
        cleaned[field] = value.strip()
    cleaned["needs"] = _string_list(payload.get("needs"), "matching needs", required=True)
    cleaned["regions"] = _string_list(payload.get("regions", []), "regions")
    cleaned["eligibility_checks"] = _string_list(payload.get("eligibility_checks", []), "eligibility checks")
    cleaned["documents"] = _string_list(payload.get("documents", []), "documents")
    cleaned["application_steps"] = _string_list(payload.get("application_steps", []), "application steps")
    screening_profile = payload.get("screening_profile", "manual")
    if not isinstance(screening_profile, str) or screening_profile not in SCREENING_PROFILES:
        raise ValueError("Choose a supported eligibility screening profile.")
    cleaned["screening_profile"] = screening_profile
    deadline_notes = payload.get("deadline_notes", "")
    if not isinstance(deadline_notes, str) or len(deadline_notes.strip()) > 500:
        raise ValueError("Deadline notes must be 500 characters or fewer.")
    cleaned["deadline_notes"] = deadline_notes.strip()
    cleaned["status"] = payload.get("status", "published")
    cleaned["is_demo"] = payload.get("is_demo", False)
    if not isinstance(cleaned["status"], str) or cleaned["status"] not in {"draft", "published"}:
        raise ValueError("Status must be draft or published.")
    if type(cleaned["is_demo"]) is not bool:
        raise ValueError("is_demo must be true or false.")

    source_url = payload.get("source_url")
    if source_url is not None and not isinstance(source_url, str):
        raise ValueError("Source URL must be a string.")
    source_url = source_url.strip() if source_url else None
    if source_url and not _valid_https_url(source_url):
        raise ValueError("Source URL must be a valid HTTPS URL.")
    verified = payload.get("last_verified_on")
    if verified:
        if not isinstance(verified, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", verified):
            raise ValueError("Last verified date must use YYYY-MM-DD.")
        try:
            verified_date = date.fromisoformat(verified)
        except ValueError as error:
            raise ValueError("Last verified date must use YYYY-MM-DD.") from error
        if verified_date > date.today():
            raise ValueError("Last verified date cannot be in the future.")
    else:
        verified_date = None
    if not cleaned["is_demo"] and (not source_url or not verified_date):
        raise ValueError("Published records need an HTTPS source and a last verified date. Keep examples marked as demo.")
    cleaned["source_url"] = source_url
    cleaned["last_verified_on"] = verified_date
    return cleaned


def _csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def _require_csrf() -> None:
    expected = session.get("csrf_token", "")
    provided = request.headers.get("X-CSRF-Token", "")
    if not expected or not provided or not hmac.compare_digest(expected, provided):
        abort(400, description="The request security token is missing or expired. Reload the page and try again.")


def _require_admin() -> None:
    if not app.config["ADMIN_PASSWORD"]:
        abort(503, description="Set HELPFLARE_ADMIN_PASSWORD before using catalogue administration.")
    if not session.get("admin_authenticated"):
        abort(401, description="Sign in to manage the catalogue.")


def _require_user() -> None:
    if not session.get("user_id"):
        abort(401, description="Sign in to use the support finder.")


def _user_auth_rate_limit(client_ip: str, action: str) -> Response | None:
    now = time.monotonic()
    with _user_login_attempts_lock:
        attempts = [attempt for attempt in _user_login_attempts.get(client_ip, []) if now - attempt < _ADMIN_LOGIN_WINDOW_SECONDS]
        if len(attempts) >= _ADMIN_LOGIN_MAX_ATTEMPTS:
            _user_login_attempts[client_ip] = attempts
            response = jsonify({"error": f"Too many {action} attempts. Try again later."})
            response.status_code = 429
            response.headers["Retry-After"] = str(max(1, math.ceil(_ADMIN_LOGIN_WINDOW_SECONDS - (now - attempts[0]))))
            return response
        attempts.append(now)
        _user_login_attempts[client_ip] = attempts
        if len(_user_login_attempts) > 10000:
            for ip, times in list(_user_login_attempts.items()):
                if times and now - times[-1] >= _ADMIN_LOGIN_WINDOW_SECONDS:
                    _user_login_attempts.pop(ip, None)
    return None


@app.get("/")
def index() -> Response | str:
    if not session.get("user_id"):
        return redirect(url_for("user_login_page"))
    return render_template("index.html")


@app.get("/login")
def user_login_page() -> str | Response:
    if session.get("user_id"):
        return redirect(url_for("index"))
    return render_template("login.html")


@app.get("/api/auth/session")
def user_auth_session() -> Response:
    return jsonify({"authenticated": bool(session.get("user_id")), "username": session.get("username"), "csrf_token": _csrf_token()})


@app.post("/api/auth/register")
def user_register() -> Response:
    _require_csrf()
    client_ip = request.remote_addr or "unknown"
    if response := _user_auth_rate_limit(client_ip, "account"):
        return response
    payload = request.get_json(silent=True)
    username = payload.get("username") if isinstance(payload, dict) else None
    password = payload.get("password") if isinstance(payload, dict) else None
    if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username.strip()):
        return jsonify({"error": "Username must be 3–32 letters, numbers, dots, hyphens, or underscores."}), 400
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        return jsonify({"error": "Password must be 12–128 characters."}), 400
    username = username.strip().casefold()
    with SessionLocal() as db:
        if db.scalar(select(UserAccount.id).where(UserAccount.username == username)):
            return jsonify({"error": "That username is already in use."}), 409
        account = UserAccount(username=username, password_hash=generate_password_hash(password))
        db.add(account)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return jsonify({"error": "That username is already in use."}), 409
        account_id = account.id
    with _user_login_attempts_lock:
        _user_login_attempts.pop(client_ip, None)
    session.clear()
    session["user_id"] = account_id
    session["username"] = username
    return jsonify({"authenticated": True, "username": username, "csrf_token": _csrf_token()}), 201


@app.post("/api/auth/login")
def user_login() -> Response:
    _require_csrf()
    client_ip = request.remote_addr or "unknown"
    if response := _user_auth_rate_limit(client_ip, "login"):
        return response
    payload = request.get_json(silent=True)
    username = payload.get("username") if isinstance(payload, dict) else None
    password = payload.get("password") if isinstance(payload, dict) else None
    username = username.strip().casefold() if isinstance(username, str) else ""
    if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username) or not isinstance(password, str) or len(password) > 128:
        return jsonify({"error": "Username or password is incorrect."}), 401
    with SessionLocal() as db:
        account = db.scalar(select(UserAccount).where(UserAccount.username == username)) if username else None
        candidate_hash = account.password_hash if account else _invalid_user_password_hash
        password_valid = isinstance(password, str) and check_password_hash(candidate_hash, password)
        valid = account is not None and password_valid
        if not valid:
            return jsonify({"error": "Username or password is incorrect."}), 401
        account_id = account.id
    with _user_login_attempts_lock:
        _user_login_attempts.pop(client_ip, None)
    session.clear()
    session["user_id"] = account_id
    session["username"] = username
    return jsonify({"authenticated": True, "username": username, "csrf_token": _csrf_token()})


@app.post("/api/auth/logout")
def user_logout() -> Response:
    _require_user()
    _require_csrf()
    session.clear()
    return jsonify({"logged_out": True})


@app.get("/admin")
def admin_page() -> str:
    return render_template("admin.html")


@app.get("/api/admin/session")
def admin_session() -> Response:
    if not app.config["ADMIN_PASSWORD"]:
        abort(503, description="Set HELPFLARE_ADMIN_PASSWORD before using catalogue administration.")
    return jsonify({"authenticated": bool(session.get("admin_authenticated")), "csrf_token": _csrf_token()})


@app.post("/api/admin/login")
def admin_login() -> Response:
    if not app.config["ADMIN_PASSWORD"]:
        abort(503, description="Set HELPFLARE_ADMIN_PASSWORD before using catalogue administration.")
    _require_csrf()
    client_ip = request.remote_addr or "unknown"
    now = time.monotonic()
    with _admin_login_attempts_lock:
        attempts = [attempt for attempt in _admin_login_attempts.get(client_ip, []) if now - attempt < _ADMIN_LOGIN_WINDOW_SECONDS]
        if len(attempts) >= _ADMIN_LOGIN_MAX_ATTEMPTS:
            _admin_login_attempts[client_ip] = attempts
            response = jsonify({"error": "Too many login attempts. Try again later."})
            response.status_code = 429
            response.headers["Retry-After"] = str(max(1, math.ceil(_ADMIN_LOGIN_WINDOW_SECONDS - (now - attempts[0]))))
            return response
        attempts.append(now)
        _admin_login_attempts[client_ip] = attempts
        if len(_admin_login_attempts) > 10000:
            for ip, times in list(_admin_login_attempts.items()):
                if now - times[-1] >= _ADMIN_LOGIN_WINDOW_SECONDS:
                    _admin_login_attempts.pop(ip, None)
    payload = request.get_json(silent=True)
    password = payload.get("password") if isinstance(payload, dict) else None
    if not isinstance(password, str) or not hmac.compare_digest(
        app.config["ADMIN_PASSWORD"].encode(), password.encode()
    ):
        abort(401, description="The admin password is incorrect.")
    with _admin_login_attempts_lock:
        _admin_login_attempts.pop(client_ip, None)
    session.clear()
    session["admin_authenticated"] = True
    return jsonify({"authenticated": True, "csrf_token": _csrf_token()})


@app.post("/api/admin/logout")
def admin_logout() -> Response:
    _require_admin()
    _require_csrf()
    session.clear()
    return jsonify({"logged_out": True})


@app.get("/api/health")
def health() -> Response:
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1 FROM support_programs LIMIT 1")
    except SQLAlchemyError:
        return jsonify({"status": "unavailable", "database": "unavailable"}), 503
    return jsonify({"status": "ok", "database": "ok"})


@app.get("/api/catalog")
def catalog() -> Response:
    _require_user()
    with SessionLocal() as session:
        rows = session.scalars(
            select(SupportProgram).where(SupportProgram.status == "published").order_by(SupportProgram.name)
        ).all()
        return jsonify({"programs": [_program_json(row) for row in rows]})


@app.post("/api/recommendations")
def recommendations() -> Response:
    _require_user()
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Send a JSON object with your situation."}), 400
    situation = payload.get("situation")
    region = payload.get("region", "")
    try:
        answers = _eligibility_answers(payload.get("eligibility_answers"))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    if not isinstance(situation, str) or not 3 <= len(situation.strip()) <= 1200:
        return jsonify({"error": "Describe your situation in 3–1,200 characters."}), 400
    if not isinstance(region, str) or len(region) > 100:
        return jsonify({"error": "Region must be 100 characters or fewer."}), 400

    ranked: list[tuple[int, SupportProgram, list[str]]] = []
    with SessionLocal() as session:
        programs = session.scalars(select(SupportProgram).where(SupportProgram.status == "published")).all()
        for program in programs:
            if not region_is_supported(region, program.regions or []):
                continue
            matched = matched_need_terms(situation, program.needs or [])
            if matched:
                ranked.append((len(matched), program, matched))
        ranked.sort(key=lambda item: (item[0] / max(1, len(item[1].needs or [])), item[0], item[1].name), reverse=True)
        matches = [_program_json(program, matched=matched, answers=answers) for _, program, matched in ranked[:8]]
    return jsonify({"matches": matches, "stored": False})


@app.get("/api/events")
def event_stream() -> Response:
    _require_user()
    listener = events.subscribe()

    @stream_with_context
    def stream():
        try:
            while True:
                try:
                    event = listener.get(timeout=18)
                    yield f"event: catalog-updated\ndata: {json.dumps(event)}\n\n"
                except queue.Empty:
                    yield ": keep-alive\n\n"
        finally:
            events.unsubscribe(listener)

    return Response(
        stream(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/admin/programs")
def admin_programs() -> Response:
    _require_admin()
    with SessionLocal() as session:
        rows = session.scalars(select(SupportProgram).order_by(SupportProgram.updated_at.desc())).all()
        return jsonify({"programs": [
            _program_json(row) | {
                "needs": row.needs,
                "status": row.status,
                "screening_profile": row.screening_profile or "manual",
            }
            for row in rows
        ]})


@app.post("/api/admin/programs")
def create_program() -> tuple[Response, int] | Response:
    _require_admin()
    _require_csrf()
    try:
        data = _admin_payload(request.get_json(silent=True))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    with SessionLocal() as session:
        program = SupportProgram(**data)
        session.add(program)
        session.commit()
        result = _program_json(program)
    events.publish("created")
    return jsonify({"program": result}), 201


@app.put("/api/admin/programs/<int:program_id>")
def update_program(program_id: int) -> Response:
    _require_admin()
    _require_csrf()
    try:
        data = _admin_payload(request.get_json(silent=True))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    with SessionLocal() as session:
        program = session.get(SupportProgram, program_id)
        if program is None:
            return jsonify({"error": "Support record not found."}), 404
        for field, value in data.items():
            setattr(program, field, value)
        program.updated_at = datetime.now(timezone.utc)
        session.commit()
        result = _program_json(program)
    events.publish("updated")
    return jsonify({"program": result})


@app.delete("/api/admin/programs/<int:program_id>")
def delete_program(program_id: int) -> Response:
    _require_admin()
    _require_csrf()
    with SessionLocal() as session:
        program = session.get(SupportProgram, program_id)
        if program is None:
            return jsonify({"error": "Support record not found."}), 404
        session.delete(program)
        session.commit()
    events.publish("deleted")
    return jsonify({"deleted": True})


@app.errorhandler(403)
def forbidden(error: Any) -> tuple[Response, int]:
    return jsonify({"error": error.description}), 403


@app.errorhandler(401)
def unauthorized(error: Any) -> tuple[Response, int]:
    return jsonify({"error": error.description}), 401


@app.errorhandler(503)
def unavailable(error: Any) -> tuple[Response, int]:
    return jsonify({"error": error.description}), 503


@app.errorhandler(400)
def bad_request(error: Any) -> tuple[Response, int]:
    return jsonify({"error": error.description}), 400


@app.errorhandler(413)
def too_large(_: Any) -> tuple[Response, int]:
    return jsonify({"error": "Request is too large."}), 413


@app.after_request
def prevent_private_api_caching(response: Response) -> Response:
    response.delete_cookie(
        "helpflare_user_session",
        path="/",
        secure=app.config["SESSION_COOKIE_SECURE"],
        httponly=True,
        samesite="Lax",
    )
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _add_recommendation_terms(database_sessions) -> None:
    matching_terms = {
        "Telangana Cheyutha Health Coverage": [
            "medical bills", "medical expenses", "health coverage", "healthcare support",
            "hospital care", "treatment costs",
        ],
        "Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)": [
            "housing support", "housing assistance", "affordable housing", "need housing",
            "need a home", "buy a home", "home purchase", "house rent",
        ],
    }
    with database_sessions() as session:
        for name, terms in matching_terms.items():
            program = session.scalar(select(SupportProgram).where(SupportProgram.name == name))
            if program:
                program.needs = list(dict.fromkeys([*(program.needs or []), *terms]))
        session.commit()


def _add_ncs_program(database_sessions) -> None:
    with database_sessions() as session:
        existing = session.scalar(select(SupportProgram.id).where(
            SupportProgram.name == "National Career Service (NCS)"
        ))
        if existing is None:
            session.add(SupportProgram(
                name="National Career Service (NCS)",
                description="The Ministry of Labour & Employment's National Career Service connects job seekers with employment and career services, including job search, job matching, career information, counselling, job fairs, and an AI resume tool through its mobile app. This is a possible lead, not a promise of employment.",
                category="Employment and career services",
                needs=[
                    "job search", "find a job", "finding a job", "job matching", "employment support", "job opportunity",
                    "career counselling", "career guidance", "job fair", "resume help", "improving my resume",
                    "resume builder", "cv help",
                ],
                regions=[],
                eligibility_checks=[
                    "NCS states that registration, job applications, and interview processing are free; do not pay anyone claiming to guarantee an NCS job.",
                    "Check each vacancy, employer, and application requirement directly on the official NCS portal.",
                ],
                documents=[
                    "Prepare accurate education, skills, and work experience details for your job-seeker profile.",
                ],
                deadline_notes="Vacancy and job-fair dates vary; check the live NCS portal.",
                application_steps=[
                    "Open the official NCS portal to search for jobs, career guidance, or job fairs; use its AI Resume Builder link or mobile app for resume support.",
                    "Review the employer and vacancy details before applying; NCS does not guarantee placement.",
                    "Never pay recruitment or interview fees; report suspicious claims through the official NCS contact channels.",
                ],
                source_name="Ministry of Labour & Employment — National Career Service",
                source_url="https://www.ncs.gov.in/",
                last_verified_on=date(2026, 11, 14),
                status="published",
                screening_profile="manual",
                is_demo=False,
            ))
        session.commit()


def _add_ncs_matching_terms(database_sessions) -> None:
    terms = ["job search", "find a job", "finding a job", "job matching", "employment support", "job opportunity",
             "career counselling", "career guidance", "job fair", "resume help", "improving my resume", "resume builder", "cv help"]
    with database_sessions() as session:
        program = session.scalar(select(SupportProgram).where(
            SupportProgram.name == "National Career Service (NCS)"
        ))
        if program:
            program.needs = list(dict.fromkeys([*(program.needs or []), *terms]))
            session.commit()


def _add_ncs_resume_guidance(database_sessions) -> None:
    with database_sessions() as session:
        program = session.scalar(select(SupportProgram).where(
            SupportProgram.name == "National Career Service (NCS)"
        ))
        if program:
            if "AI resume tool" not in program.description:
                program.description = program.description.rstrip() + " The official site also links to an AI resume tool through its mobile app."
            if not any("AI Resume Builder" in step for step in (program.application_steps or [])):
                program.application_steps = [
                    *(program.application_steps or []),
                    "Use the official site's AI Resume Builder link or NCS mobile app for resume support.",
                ]
            session.commit()


def migrate_database(database_engine=engine) -> None:
    database_sessions = sessionmaker(bind=database_engine, expire_on_commit=False)
    with database_engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS helpflare_schema_version (version INTEGER PRIMARY KEY)"
        )
        current_version = connection.exec_driver_sql(
            "SELECT MAX(version) FROM helpflare_schema_version"
        ).scalar() or 0
    if current_version >= 7:
        return
    if current_version == 1:
        with database_sessions() as session:
            program = session.scalar(select(SupportProgram).where(
                SupportProgram.name == "Telangana ePASS Post Matric Scholarships",
                SupportProgram.source_url == "https://telanganaepass.cgg.gov.in/WhoareEligible.do",
            ))
            if program:
                program.source_url = EPASS_PORTAL_URL
            session.commit()
        with database_engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (2)")
        current_version = 2
    if current_version == 2:
        _add_recommendation_terms(database_sessions)
        with database_engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (3)")
        current_version = 3
    if current_version == 3:
        _add_ncs_program(database_sessions)
        with database_engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (4)")
        current_version = 4
    if current_version == 4:
        _add_ncs_matching_terms(database_sessions)
        with database_engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (5)")
        current_version = 5
    if current_version == 5:
        _add_ncs_resume_guidance(database_sessions)
        with database_engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (6)")
        current_version = 6
    if current_version == 6:
        Base.metadata.create_all(database_engine)
        with database_engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (7)")
        return

    had_program_table = inspect(database_engine).has_table(SupportProgram.__tablename__)
    Base.metadata.create_all(database_engine)
    program_columns = {column["name"] for column in inspect(database_engine).get_columns(SupportProgram.__tablename__)}
    if "screening_profile" not in program_columns:
        with database_engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE support_programs ADD COLUMN screening_profile VARCHAR(40) NULL")
    with database_sessions() as session:
        starter_examples = session.scalars(
            select(SupportProgram).where(
                SupportProgram.is_demo.is_(True),
                SupportProgram.name.in_(("Example: education cost support", "Example: income change support")),
            )
        ).all()
        for example in starter_examples:
            session.delete(example)
        session.flush()

        should_seed = (
            session.scalar(select(SupportProgram.id).limit(1)) is None
            and (not had_program_table or bool(starter_examples))
        )
        legacy_profiles = {
            "Telangana ePASS Post Matric Scholarships": "epass_post_matric",
            "Telangana Cheyutha Health Coverage": "cheyutha_bpl",
            "Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)": "pmay_u2",
        }
        for program in session.scalars(select(SupportProgram)).all():
            if program.screening_profile is None:
                program.screening_profile = legacy_profiles.get(program.name, "manual")
        if should_seed:
            session.add_all([
                SupportProgram(
                    name="Telangana ePASS Post Matric Scholarships",
                    description="Telangana ePASS administers Post Matric Scholarships for eligible students from specified welfare categories. This is a possible lead, not an eligibility decision; confirm the current rules and application details on the official portal.",
                    category="Education scholarship",
                    needs=[
                        "college fees", "college fee", "tuition", "post matric scholarship", "scholarship for college",
                    ],
                    regions=["Telangana"],
                    eligibility_checks=[
                        "For SC students, annual family income must be ₹2.5 lakh or below.",
                        "For ST students, annual family income must be ₹2 lakh or below.",
                        "For BC, EBC and Minority students, ePASS lists rural income up to ₹1.5 lakh and urban income up to ₹2 lakh per year.",
                        "The portal lists category and course exceptions, including special EBC conditions; verify your exact case on ePASS.",
                        "For Disabled Welfare students, parental income must be ₹1 lakh or below.",
                        "Part-time, online and correspondence courses, and sponsored, management-quota or spot admissions are excluded.",
                        "For renewal, the portal lists 75% attendance at the end of each quarter and promotion to the next academic year.",
                        "Confirm the course, college, category and current academic-year rules on ePASS before applying.",
                    ],
                    documents=[
                        "For a 2026–27 fresh application: SSC hall-ticket details, Aadhaar, MeeSeva caste certificate, and MeeSeva income certificate issued after 1 Apr 2025.",
                        "Mobile number for OTP, seven consecutive years of study/bonafide certificates, and CET allotment order for CET courses.",
                        "Scans requested include a passport photo and Aadhaar; bank passbook first page is not required for EBC students.",
                    ],
                    deadline_notes="The portal lists 2026–27 fresh and renewal registration. Check ePASS for current availability and the applicable deadline; no closing date is confirmed here.",
                    application_steps=[
                        "Confirm your welfare category, family income, course, college and admission type against the current rules.",
                        "Open Telangana ePASS and choose the 2026–27 Post Matric fresh or renewal registration that applies to you.",
                        "For fresh registration, prepare the listed certificates and scans; obtain caste and income certificates from MeeSeva.",
                        "After submitting, monitor ePASS and follow its document and college/university confirmation instructions.",
                    ],
                    source_name="Telangana ePASS — Eligibility and scholarship information",
                    source_url=EPASS_PORTAL_URL,
                    last_verified_on=date(2026, 10, 26),
                    status="published",
                    screening_profile="epass_post_matric",
                    is_demo=False,
                ),
                SupportProgram(
                    name="Telangana Cheyutha Health Coverage",
                    description="Telangana's Cheyutha scheme provides free medical treatment up to ₹10 lakh per family for BPL-card families at empanelled hospitals under Rajiv Aarogyasri. This is a possible lead, not an eligibility or coverage decision; confirm your card, treatment package, hospital, and current process with the Trust or hospital.",
                    category="Healthcare support",
                    needs=[
                        "hospital treatment", "medical treatment", "surgery costs", "expensive treatment", "hospital bills",
                        "medical bills", "medical expenses", "health coverage", "healthcare support", "hospital care", "treatment costs",
                    ],
                    regions=["Telangana"],
                    eligibility_checks=[
                        "The Telangana district page names BPL card families as beneficiaries.",
                        "Treatment is through empanelled hospitals and listed medical packages; confirm that your condition and hospital are covered.",
                        "The district page lists the scheme period as 9 Dec 2023 to 9 Dec 2028; verify current service availability and terms with the Trust or hospital.",
                    ],
                    documents=[
                        "BPL card or details for status verification; confirm the required documents with the Trust or hospital.",
                        "Ask the hospital or Trust what medical records are needed for the relevant treatment package.",
                    ],
                    deadline_notes="The district page lists the scheme period as 9 Dec 2023 to 9 Dec 2028. It does not state a separate patient application deadline; confirm current availability and process with the Trust or hospital.",
                    application_steps=[
                        "Check the official Telangana district scheme page and confirm your BPL-card status with the Rajiv Aarogyasri Trust or an empanelled hospital.",
                        "Before treatment, ask whether the hospital and treatment package are currently covered and what records are required.",
                    ],
                    source_name="Suryapet District Administration — Cheyutha Scheme",
                    source_url="https://suryapet.telangana.gov.in/scheme/cheyutha-scheme/",
                    last_verified_on=date(2026, 10, 26),
                    status="published",
                    screening_profile="cheyutha_bpl",
                    is_demo=False,
                ),
                SupportProgram(
                    name="Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)",
                    description="The Government of India housing mission has support routes for eligible urban families to construct, purchase, rent, or finance a home through its applicable verticals. This is a possible lead, not an eligibility decision; check the live portal and local implementation details.",
                    category="Housing support",
                    needs=[
                        "urban housing", "affordable house", "home construction", "buy a house", "housing loan interest", "affordable rental housing",
                        "housing support", "housing assistance", "affordable housing", "need housing", "need a home", "buy a home", "home purchase", "house rent",
                    ],
                    regions=[],
                    eligibility_checks=[
                        "The national guidelines cover eligible EWS, LIG, and MIG families living in urban areas; no family member may own a pucca house anywhere in India.",
                        "The national income bands are EWS up to ₹3 lakh, LIG ₹3–6 lakh, and MIG ₹6–9 lakh per year; States/UTs may adjust these with Ministry approval.",
                        "A family that availed a Central, State, or local government housing-scheme benefit in the previous 20 years may be ineligible; check the exact rule in the current guidelines.",
                        "Eligibility, documents, and availability differ across BLC, AHP, ARH, and ISS; the official portal and local authority make the final determination.",
                    ],
                    documents=[
                        "Keep household income and house-ownership details ready; the required proof depends on the selected scheme vertical.",
                        "Use the official application portal to confirm the current document checklist for your selected vertical.",
                    ],
                    deadline_notes="The mission guidelines cover five years from 1 Sep 2024. Application availability and project intake depend on the selected vertical and local implementation; check the live portal.",
                    application_steps=[
                        "Use the official PMAY-U 2.0 portal's eligibility checker and confirm your urban area, income group, house ownership, and previous housing benefits.",
                        "Review the BLC, AHP, ARH, and ISS routes, then follow the portal's instructions for the route that fits your situation.",
                        "Confirm local project or application availability with your Urban Local Body or the relevant lending institution, as applicable.",
                    ],
                    source_name="Ministry of Housing & Urban Affairs — PMAY-U 2.0 eligibility FAQs",
                    source_url="https://pmaymis.gov.in/PMAYMIS2_2024/PmayFAQ.aspx",
                    last_verified_on=date(2026, 10, 26),
                    status="published",
                    screening_profile="pmay_u2",
                    is_demo=False,
                ),
            ])
        session.commit()

    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (1)")
    with database_sessions() as session:
        program = session.scalar(select(SupportProgram).where(
            SupportProgram.name == "Telangana ePASS Post Matric Scholarships",
            SupportProgram.source_url == "https://telanganaepass.cgg.gov.in/WhoareEligible.do",
        ))
        if program:
            program.source_url = EPASS_PORTAL_URL
        session.commit()
    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (2)")
    _add_recommendation_terms(database_sessions)
    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (3)")
    _add_ncs_program(database_sessions)
    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (4)")
    _add_ncs_matching_terms(database_sessions)
    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (5)")
    _add_ncs_resume_guidance(database_sessions)
    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (6)")
    Base.metadata.create_all(database_engine)
    with database_engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO helpflare_schema_version (version) VALUES (7)")


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1", threaded=True)
