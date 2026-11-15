"""Offline comparison of keyword, concept, and local TF-IDF recommendation baselines."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from matching import _tokens, matched_need_terms, region_is_supported


ROOT = Path(__file__).resolve().parent
BENCHMARK_PATH = ROOT / "nlp_benchmark.json"
HOLDOUT_TEMPLATE_PATH = ROOT / "nlp_holdout_template.csv"
FRESH_HOLDOUT_TEMPLATE_PATH = ROOT / "nlp_fresh_holdout_template.csv"
VALIDATION_HOLDOUT_TEMPLATE_PATH = ROOT / "nlp_validation_holdout_template.csv"
PILOT_FREEZE_PATH = ROOT / "nlp_pilot_freeze.json"
HOLDOUT_CSV_FIELDS = ("case_id", "region", "description", "reviewer_programs", "reviewer_rationale", "reviewer_id")
PILOT_CSV_FIELDS = (
    "case_id", "region", "description", "consent_confirmed", "deidentified",
    "reviewer_1_programs", "reviewer_1_rationale", "reviewer_1_id",
    "reviewer_2_programs", "reviewer_2_rationale", "reviewer_2_id",
    "adjudicated_programs", "adjudication_rationale", "adjudicator_id",
)
PILOT_CASE_ID = re.compile(r"RW-[0-9]{4,}")
PILOT_REVIEWER_ID = re.compile(r"R-[0-9]{2,6}")
PILOT_ADJUDICATOR_ID = re.compile(r"A-[0-9]{2,6}")
DIRECT_IDENTIFIER_PATTERNS = (
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    re.compile(r"(?<!\d)(?:\+91[\s.-]?)?[6-9](?:[\s.-]?\d){9}(?!\d)"),
    re.compile(r"(?:aadhaar|aadhar).*?\d{4}[\s-]?\d{4}[\s-]?\d{4}", re.IGNORECASE),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
)
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(ROOT / 'instance' / 'helpflare.db').as_posix()}")
ENGINE_OPTIONS = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite:"):
    ENGINE_OPTIONS["connect_args"] = {"check_same_thread": False}


def _contains_direct_identifiers(value: str) -> bool:
    # shortcut: catches common direct identifiers only; use a reviewed PII detector before real participant data.
    return any(pattern.search(value) for pattern in DIRECT_IDENTIFIER_PATTERNS)

CONCEPT_ALIASES = {
    "education_costs": (
        "college fees", "college fee", "tuition", "post matric scholarship", "scholarship for college",
        "semester charges", "semester fees", "course expenses", "course fees", "university fees",
        "education expenses", "college expenses", "fees for my university term", "hostel fees", "hostel fee",
        "term charges", "term fees", "semester payment", "semester installment",
        "university registration fee", "registration installment", "university fee", "enrollment fee", "course costs",
    ),
    "medical_treatment_costs": (
        "hospital treatment", "medical treatment", "surgery costs", "expensive treatment", "hospital bills",
        "hospital bill", "hospital operation", "operation costs", "medical bill", "charge for surgery", "medical expenses", "treatment costs",
        "medical bills", "medical procedure", "needs an operation", "surgery", "expensive procedure",
        "hospital charges", "treatment at a hospital", "surgery charges",
        "required procedure", "recommended procedure", "operation expenses", "operation charges",
    ),
    "housing_support": (
        "urban housing", "affordable house", "home construction", "buy a house", "housing loan interest",
        "affordable rental housing", "affordable home", "low cost housing", "low cost home", "rent a house",
        "rents in town", "housing assistance", "housing support", "cannot afford a home", "unable to afford a home",
        "home of our own", "home of their own", "affordable apartment", "housing costs", "house construction", "rental home", "need housing",
        "build a home", "build a small home", "construct a house", "constructing a house", "purchase a house",
        "purchase a flat", "low cost apartment",
        "build a modest house", "build an affordable house", "buy a small apartment", "purchase a small apartment",
        "purchase an apartment", "apartment purchase", "rental flat", "affordable rental flat", "flat for rent",
        "constructing an urban home", "urban home construction",
    ),
    "employment_career_support": (
        "job search", "find a job", "finding a job", "job matching", "employment support",
        "job opportunity", "career counselling", "career guidance", "job fair", "resume help",
        "improving my resume", "resume builder", "cv help",
    ),
}

EPASS = "Telangana ePASS Post Matric Scholarships"
CHEYUTHA = "Telangana Cheyutha Health Coverage"
PMAY = "Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)"


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    review_id: str
    group: str
    description: str
    expected_programs: frozenset[str]
    region: str | None = None
    reviewer_agreement: bool | None = None

def extract_need_concepts(description: str) -> set[str]:
    """Map explicit phrases and curated paraphrases to a small need vocabulary."""
    concepts = set()
    for segment in re.split(r"[,;.!?]", description):
        words = _tokens(re.sub(r"(?<=\w)['’]s\b", "", segment))
        for concept, aliases in CONCEPT_ALIASES.items():
            for alias in aliases:
                phrase = _tokens(re.sub(r"(?<=\w)['’]s\b", "", alias))
                for start in range(len(words) - len(phrase) + 1):
                    if words[start:start + len(phrase)] != phrase:
                        continue
                    before = " ".join(words[max(0, start - 10):start])
                    after = " ".join(words[start + len(phrase):start + len(phrase) + 5])
                    negated = re.search(
                        r"\b(?:no longer|do not|don't|does not|doesn't|not|never)\s+"
                        r"(?:\w+\s+){0,4}(?:need|seeking|seek|looking for|want)\b",
                        before,
                    )
                    if alias.casefold().startswith(("need ", "seeking ", "looking for ", "want ")):
                        negated = negated or re.search(
                            r"\b(?:no longer|do not|don't|does not|doesn't|not|never)(?:\s+|$)", before
                        )
                    context = " ".join(before.split()[-5:] + after.split()[:5])
                    unresolved = re.search(
                        r"\b(?:not|never)(?:\s+\w+){0,3}\s+"
                        r"(?:paid|covered|resolved|approved|settled)\b|\b(?:unpaid|outstanding|overdue)\b",
                        context,
                    )
                    completed = re.search(
                        r"\b(?:fully\s+|already\s+)?(?:paid|covered|resolved|approved|settled)\b",
                        context,
                    )
                    can_pay = re.search(r"\bcan\s+(?:pay|afford)\b", context) and not re.search(
                        r"\bcan(?:not|['’]t)\s+(?:pay|afford)\b|\bcannot\s+(?:pay|afford)\b", context
                    )
                    resolved = (completed and not unresolved) or can_pay
                    if not negated and not resolved:
                        concepts.add(concept)
                        break
                if concept in concepts:
                    break
    return concepts


def _program_concepts(needs: list[str]) -> set[str]:
    return {
        concept
        for concept, aliases in CONCEPT_ALIASES.items()
        if any(matched_need_terms(need, list(aliases)) for need in needs)
    }


def _read_programs() -> list[dict[str, object]]:
    engine = create_engine(DATABASE_URL, **ENGINE_OPTIONS)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text("SELECT name, description, category, needs, regions, eligibility_checks, documents, deadline_notes, application_steps, source_name, source_url, last_verified_on, status, updated_at FROM support_programs WHERE status = :status ORDER BY name"),
                {"status": "published"},
            ).all()
    except SQLAlchemyError:
        raise SystemExit("Could not read the local catalogue. Start HelpFlare with the same DATABASE_URL first.") from None
    finally:
        engine.dispose()

    programs = []
    for row in rows:
        (name, description, category, raw_needs, raw_regions, raw_checks, raw_documents,
         deadline_notes, raw_steps, source_name, source_url, verified, status, updated_at) = row
        needs = json.loads(raw_needs) if isinstance(raw_needs, str) else raw_needs
        regions = json.loads(raw_regions) if isinstance(raw_regions, str) else raw_regions
        checks = json.loads(raw_checks) if isinstance(raw_checks, str) else raw_checks
        documents = json.loads(raw_documents) if isinstance(raw_documents, str) else raw_documents
        steps = json.loads(raw_steps) if isinstance(raw_steps, str) else raw_steps
        regions = regions or []
        verified = verified.isoformat() if hasattr(verified, "isoformat") else verified
        updated_at = updated_at.isoformat(sep=" ") if hasattr(updated_at, "isoformat") else updated_at
        if (
            not isinstance(name, str)
            or not isinstance(description, str)
            or not isinstance(category, str)
            or not isinstance(needs, list)
            or not all(isinstance(item, str) for item in needs)
            or not isinstance(regions, list)
            or not all(isinstance(item, str) for item in regions)
            or not isinstance(checks, list)
            or not isinstance(documents, list)
            or not isinstance(steps, list)
        ):
            raise SystemExit("The published catalogue contains invalid fields.")
        programs.append({
            "name": name, "description": description, "category": category, "needs": needs, "regions": regions,
            "eligibility_checks": checks, "documents": documents, "deadline_notes": deadline_notes or "",
            "application_steps": steps, "source_name": source_name, "source_url": source_url,
            "last_verified_on": verified, "status": status, "updated_at": updated_at,
        })
    return programs


def _validate_pilot_freeze(programs: list[dict[str, object]]) -> tuple[str, str]:
    try:
        freeze = json.loads(PILOT_FREEZE_PATH.read_text(encoding="utf-8"))
        artifacts = freeze["artifacts"]
        frozen_catalogue = freeze["catalogue"]
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError):
        raise SystemExit("Pilot stopped: the matcher/catalogue freeze is missing or invalid.") from None
    if not isinstance(freeze, dict) or not isinstance(artifacts, dict) or not isinstance(frozen_catalogue, list):
        raise SystemExit("Pilot stopped: the matcher/catalogue freeze is missing or invalid.")

    required_artifacts = ("app.py", "matching.py", "nlp_experiment.py", "nlp_dev_cases.json")
    if any(not isinstance(artifacts.get(name), str) for name in required_artifacts):
        raise SystemExit("Pilot stopped: the freeze is missing required artifact checksums.")
    for name in required_artifacts:
        try:
            actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        except OSError:
            raise SystemExit("Pilot stopped: a frozen source artifact is unavailable.") from None
        if actual != artifacts[name]:
            raise SystemExit(f"Pilot stopped: frozen artifact checksum mismatch ({name}).")

    if frozen_catalogue != programs:
        raise SystemExit("Pilot stopped: the published catalogue differs from the frozen catalogue.")
    if freeze.get("ncs_human_review_status") != "verified":
        raise SystemExit("Pilot stopped: independent human verification of NCS is still pending.")
    approval = freeze.get("approval_status", "")
    if not isinstance(approval, str) or not approval.casefold().startswith("approved"):
        raise SystemExit("Pilot stopped: supervisor/department approval is still pending.")

    matcher_version = hashlib.sha256("".join(artifacts[name] for name in required_artifacts[:3]).encode()).hexdigest()[:12]
    catalogue_version = hashlib.sha256(json.dumps(programs, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return matcher_version, catalogue_version


def _candidate_names(
    description: str,
    programs: list[dict[str, object]],
    *,
    experiment: bool,
    region: str | None = None,
) -> set[str]:
    concepts = extract_need_concepts(description) if experiment else set()
    return {
        str(program["name"])
        for program in programs
        if (region is None or region_is_supported(region, program["regions"]))
        if (
            bool(concepts & _program_concepts(program["needs"]))
            if experiment
            else bool(matched_need_terms(description, program["needs"]))
        )
    }


def _tfidf_predictions(
    cases: list[BenchmarkCase], programs: list[dict[str, object]], *, pilot: bool, threshold: float = 0.15
) -> list[set[str]]:
    if not programs:
        return [set() for _ in cases]
    documents = [
        " ".join([str(program["name"]), str(program.get("description", "")), *program["needs"]])
        for program in programs
    ]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    catalogue_vectors = vectorizer.fit_transform(documents)
    query_vectors = vectorizer.transform([case.description for case in cases])
    scores = cosine_similarity(query_vectors, catalogue_vectors)
    return [
        {
            str(programs[index]["name"])
            for index, score in enumerate(row)
            if score >= threshold
            and (not pilot or region_is_supported(case.region or "", programs[index]["regions"]))
        }
        for case, row in zip(cases, scores)
    ]


def _ollama_scores(
    cases: list[BenchmarkCase], programs: list[dict[str, object]], model: str = "nomic-embed-text"
) -> list[list[float]]:
    if not programs:
        return [[] for _ in cases]
    documents = []
    document_programs = []
    for index, program in enumerate(programs):
        for need in program["needs"]:
            documents.append(f"search_document: A person needs support with {need}. Program: {program['name']}.")
            document_programs.append(index)
    queries = ["search_query: " + case.description for case in cases]
    payload = json.dumps({"model": model, "input": documents + queries, "truncate": False}).encode()
    request = Request(
        "http://127.0.0.1:11434/api/embed", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=120) as response:
            vectors = json.loads(response.read()).get("embeddings")
    except (URLError, TimeoutError, json.JSONDecodeError, AttributeError):
        raise SystemExit(
            "Could not use local Ollama. Install and start Ollama, then run `ollama pull nomic-embed-text`."
        ) from None
    if (
        not isinstance(vectors, list) or len(vectors) != len(documents) + len(queries)
        or not all(
            isinstance(vector, list) and vector
            and all(type(value) in (int, float) and math.isfinite(value) for value in vector)
            for vector in vectors
        )
        or len({len(vector) for vector in vectors}) != 1
    ):
        raise SystemExit("Local Ollama returned invalid embeddings.")
    need_scores = cosine_similarity(vectors[len(documents):], vectors[:len(documents)])
    scores = [[0.0] * len(programs) for _ in cases]
    for case_index, row in enumerate(need_scores):
        for program_index, score in zip(document_programs, row):
            scores[case_index][program_index] = max(scores[case_index][program_index], float(score))
    return scores


def _embedding_predictions(
    cases: list[BenchmarkCase], programs: list[dict[str, object]], scores: list[list[float]],
    *, pilot: bool, threshold: float,
) -> list[set[str]]:
    return [
        {
            str(programs[index]["name"])
            for index, score in enumerate(row)
            if score >= threshold
            and (not pilot or region_is_supported(case.region or "", programs[index]["regions"]))
        }
        for case, row in zip(cases, scores)
    ]


def _ollama_predictions(
    cases: list[BenchmarkCase], programs: list[dict[str, object]], *, pilot: bool,
    model: str = "nomic-embed-text", threshold: float = 0.45,
) -> list[set[str]]:
    return _embedding_predictions(
        cases, programs, _ollama_scores(cases, programs, model), pilot=pilot, threshold=threshold
    )
def _read_benchmark() -> list[BenchmarkCase]:
    try:
        entries = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise SystemExit("Could not read nlp_benchmark.json as valid UTF-8 JSON.") from None
    if not isinstance(entries, list):
        raise SystemExit("The NLP benchmark must be a JSON array.")

    cases = []
    seen_ids = set()
    seen_review_ids = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise SystemExit(f"Benchmark row {index} must be an object.")
        case_id, review_id = entry.get("id"), entry.get("review_id")
        group, description = entry.get("group"), entry.get("description")
        expected, rationale = entry.get("expected_programs"), entry.get("rationale")
        if (
            not isinstance(case_id, str) or not case_id.strip() or case_id in seen_ids
            or not isinstance(review_id, str) or not review_id.strip() or review_id in seen_review_ids
            or not isinstance(group, str) or not group.strip()
            or not isinstance(description, str) or not description.strip()
            or not isinstance(expected, list) or not all(isinstance(name, str) for name in expected)
            or not isinstance(rationale, str) or not rationale.strip()
        ):
            raise SystemExit(f"Benchmark row {index} has missing, duplicate, or invalid fields.")
        seen_ids.add(case_id)
        seen_review_ids.add(review_id)
        cases.append(BenchmarkCase(case_id, review_id, group, description, frozenset(expected)))
    if not cases:
        raise SystemExit("The NLP benchmark contains no examples.")
    return cases


def _apply_review_labels(
    cases: list[BenchmarkCase], review_csv: Path, available: set[str]
) -> list[BenchmarkCase]:
    required_columns = {"review_id", "reviewer_programs", "reviewer_rationale", "reviewer_id"}
    labels: dict[str, frozenset[str]] = {}
    try:
        with review_csv.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if (
                reader.fieldnames is None
                or len(reader.fieldnames) != len(set(reader.fieldnames))
                or not required_columns.issubset(reader.fieldnames)
            ):
                raise SystemExit(
                    "Review CSV needs unique headers for review_id, reviewer_programs, reviewer_rationale, and reviewer_id."
                )
            for line_number, row in enumerate(reader, start=2):
                review_id = (row.get("review_id") or "").strip()
                if not review_id or review_id in labels:
                    raise SystemExit(f"Review CSV row {line_number} has a missing or duplicate review_id.")
                raw_names = (row.get("reviewer_programs") or "").strip()
                names = _parse_program_names(raw_names, "Review CSV", line_number, available)
                if not (row.get("reviewer_rationale") or "").strip():
                    raise SystemExit(f"Review CSV row {line_number} needs a reviewer_rationale.")
                if not (row.get("reviewer_id") or "").strip():
                    raise SystemExit(f"Review CSV row {line_number} needs a reviewer_id.")
                labels[review_id] = frozenset(names)
    except (OSError, UnicodeError, csv.Error) as error:
        raise SystemExit(f"Could not read review CSV: {error}") from None

    expected_ids = {case.review_id for case in cases}
    if extra := labels.keys() - expected_ids:
        raise SystemExit(f"Review CSV has unknown review_id(s): {', '.join(sorted(extra))}")
    if missing := expected_ids - labels.keys():
        raise SystemExit(f"Review CSV is missing {len(missing)} case(s); complete every review row.")
    return [
        BenchmarkCase(
            case.case_id, case.review_id, case.group, case.description,
            labels[case.review_id], case.region, case.reviewer_agreement,
        )
        for case in cases
    ]


def _read_holdout_cases(
    review_csv: Path, available: set[str], template_path: Path = HOLDOUT_TEMPLATE_PATH
) -> list[BenchmarkCase]:
    """Load reviewer labels only when the reviewed text matches the frozen holdout pack."""
    if not review_csv.is_file():
        template_name = template_path.name
        raise SystemExit(
            f"Holdout CSV not found: {review_csv}. Copy {template_name} to that path, complete the reviewer columns, and rerun the command."
        )
    try:
        with template_path.open("r", encoding="utf-8-sig", newline="") as source:
            template = {row["case_id"]: (row["region"], row["description"]) for row in csv.DictReader(source)}
        with review_csv.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if reader.fieldnames is None or len(reader.fieldnames) != len(set(reader.fieldnames)) or set(reader.fieldnames) != set(HOLDOUT_CSV_FIELDS):
                raise SystemExit(f"Holdout CSV must use the exact columns from {template_path.name}.")
            cases = []
            seen = set()
            for line_number, row in enumerate(reader, start=2):
                if None in row or any(row.get(field) is None for field in HOLDOUT_CSV_FIELDS):
                    raise SystemExit(f"Holdout CSV row {line_number} has an extra or missing cell.")
                case_id = (row.get("case_id") or "").strip()
                region, description = (row.get("region") or "").strip(), (row.get("description") or "").strip()
                if case_id in seen or case_id not in template or template[case_id] != (region, description):
                    raise SystemExit(f"Holdout CSV row {line_number} changed, duplicated, or has an unknown case.")
                seen.add(case_id)
                labels = _parse_program_names((row.get("reviewer_programs") or "").strip(), "Holdout CSV", line_number, available)
                reviewer_id = (row.get("reviewer_id") or "").strip()
                if not (row.get("reviewer_rationale") or "").strip() or not reviewer_id:
                    raise SystemExit(f"Holdout CSV row {line_number} needs a rationale and reviewer code.")
                group = "ai_draft_holdout" if reviewer_id == "AI-DRAFT" else "independent_holdout"
                cases.append(BenchmarkCase(case_id, case_id, group, description, frozenset(labels), region or None))
    except (OSError, UnicodeError, csv.Error, KeyError):
        raise SystemExit("Could not read the holdout CSV or its checked-in template.") from None
    if seen != template.keys():
        raise SystemExit(f"Holdout CSV is missing {len(template.keys() - seen)} reviewed case(s).")
    if len({case.group for case in cases}) > 1:
        raise SystemExit("Holdout CSV cannot mix AI-DRAFT labels with human reviewer labels.")
    return cases


def _parse_program_names(raw_names: str, source: str, row_number: int, available: set[str]) -> set[str]:
    if not raw_names:
        raise SystemExit(f"{source} row {row_number} has no program value; use 'none' if needed.")
    if raw_names.casefold() == "none":
        return set()
    parts = [name.strip() for name in raw_names.split(";")]
    if any(not name for name in parts) or len(parts) != len(set(parts)):
        raise SystemExit(f"{source} row {row_number} has an empty or duplicate program name.")
    names = set(parts)
    if unknown := names - available:
        raise SystemExit(
            f"{source} row {row_number} contains unpublished or unknown program label(s)."
        )
    return names


def _read_pilot_cases(pilot_csv: Path, available: set[str]) -> list[BenchmarkCase]:
    try:
        source_path = pilot_csv.expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise SystemExit("Pilot CSV must be an existing, readable file.") from None
    if source_path == ROOT or ROOT in source_path.parents:
        raise SystemExit("Pilot CSV must be stored outside the HelpFlare project folder.")
    if not source_path.is_file():
        raise SystemExit("Pilot CSV must be an existing, readable file.")

    cases: list[BenchmarkCase] = []
    seen_ids: set[str] = set()
    try:
        with source_path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if (
                reader.fieldnames is None
                or len(reader.fieldnames) != len(set(reader.fieldnames))
                or set(reader.fieldnames) != set(PILOT_CSV_FIELDS)
            ):
                raise SystemExit("Pilot CSV must have the unique columns from nlp_pilot_template.csv, with no extra columns.")
            for line_number, row in enumerate(reader, start=2):
                if None in row or any(row.get(field) is None for field in PILOT_CSV_FIELDS):
                    raise SystemExit(f"Pilot CSV row {line_number} has an extra or missing cell.")

                case_id = row["case_id"].strip()
                if not PILOT_CASE_ID.fullmatch(case_id) or case_id in seen_ids:
                    raise SystemExit(f"Pilot CSV row {line_number} has an invalid or duplicate case_id.")
                seen_ids.add(case_id)
                if row["consent_confirmed"].strip().casefold() != "yes":
                    raise SystemExit(f"Pilot CSV row {line_number} is missing a confirmed consent attestation.")
                if row["deidentified"].strip().casefold() != "yes":
                    raise SystemExit(f"Pilot CSV row {line_number} is missing a de-identification attestation.")

                free_text = (
                    row["description"].strip(), row["region"].strip(),
                    row["reviewer_1_rationale"].strip(), row["reviewer_2_rationale"].strip(),
                    row["adjudication_rationale"].strip(),
                )
                if any(_contains_direct_identifiers(value) for value in free_text):
                    raise SystemExit(
                        f"Pilot CSV row {line_number} free-text fields may contain direct contact or government-ID details; remove them before evaluation."
                    )
                description = row["description"].strip()
                if not 1 <= len(description) <= 1200:
                    raise SystemExit(f"Pilot CSV row {line_number} description must be 1–1,200 characters.")
                if len(row["region"].strip()) > 100:
                    raise SystemExit(f"Pilot CSV row {line_number} region must be 100 characters or fewer.")
                reviewer_1_id = row["reviewer_1_id"].strip()
                reviewer_2_id = row["reviewer_2_id"].strip()
                if (
                    not PILOT_REVIEWER_ID.fullmatch(reviewer_1_id)
                    or not PILOT_REVIEWER_ID.fullmatch(reviewer_2_id)
                    or reviewer_1_id == reviewer_2_id
                ):
                    raise SystemExit(f"Pilot CSV row {line_number} needs two distinct non-identifying reviewer codes (R-01 format).")
                if any(not row[key].strip() or len(row[key].strip()) > 500 for key in ("reviewer_1_rationale", "reviewer_2_rationale")):
                    raise SystemExit(f"Pilot CSV row {line_number} needs a rationale of 1–500 characters from each reviewer.")

                first = _parse_program_names(row["reviewer_1_programs"].strip(), "Pilot CSV", line_number, available)
                second = _parse_program_names(row["reviewer_2_programs"].strip(), "Pilot CSV", line_number, available)
                adjudicated = row["adjudicated_programs"].strip()
                adjudication_rationale = row["adjudication_rationale"].strip()
                adjudicator_id = row["adjudicator_id"].strip()
                if first == second:
                    if adjudicated or adjudication_rationale or adjudicator_id:
                        raise SystemExit(f"Pilot CSV row {line_number} must leave adjudication fields blank when reviewers agree.")
                    expected = first
                else:
                    if not adjudicated or not adjudication_rationale or len(adjudication_rationale) > 500 or not adjudicator_id:
                        raise SystemExit(f"Pilot CSV row {line_number} needs adjudication because the reviewers disagree.")
                    if not PILOT_ADJUDICATOR_ID.fullmatch(adjudicator_id) or adjudicator_id in {reviewer_1_id, reviewer_2_id}:
                        raise SystemExit(f"Pilot CSV row {line_number} needs a distinct adjudicator code (A-01 format).")
                    expected = _parse_program_names(adjudicated, "Pilot CSV", line_number, available)

                cases.append(BenchmarkCase(
                    case_id=case_id,
                    review_id=case_id,
                    group="participant_pilot",
                    description=description,
                    expected_programs=frozenset(expected),
                    region=row["region"].strip(),
                    reviewer_agreement=first == second,
                ))
    except (OSError, UnicodeError, csv.Error):
        raise SystemExit("Could not read the pilot CSV as valid UTF-8 CSV.") from None

    if not cases:
        raise SystemExit("Pilot CSV contains no reviewed cases.")
    return cases


def _metrics(rows: list[tuple[BenchmarkCase, set[str], set[str]]], *, experiment: bool) -> tuple[float | None, float | None, float, int, int, int]:
    true_positive = false_positive = false_negative = exact_agreements = 0
    for case, baseline, extracted in rows:
        predicted = extracted if experiment else baseline
        true_positive += len(predicted & case.expected_programs)
        false_positive += len(predicted - case.expected_programs)
        false_negative += len(case.expected_programs - predicted)
        exact_agreements += predicted == case.expected_programs
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else None
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else None
    exact_label_agreement = exact_agreements / len(rows)
    return precision, recall, exact_label_agreement, true_positive, false_positive, false_negative


def _prediction_metrics(cases: list[BenchmarkCase], predictions: list[set[str]]) -> tuple[float | None, float | None, float, int, int, int]:
    rows = list(zip(cases, predictions))
    true_positive = false_positive = false_negative = exact_agreements = 0
    for case, predicted in rows:
        true_positive += len(predicted & case.expected_programs)
        false_positive += len(predicted - case.expected_programs)
        false_negative += len(case.expected_programs - predicted)
        exact_agreements += predicted == case.expected_programs
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else None
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else None
    return precision, recall, exact_agreements / len(rows), true_positive, false_positive, false_negative


def _format_percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _print_score(label: str, rows: list[tuple[BenchmarkCase, set[str], set[str]]], *, experiment: bool) -> None:
    precision, recall, exact_label_agreement, tp, fp, fn = _metrics(rows, experiment=experiment)
    print(
        f"{label}: precision {_format_percent(precision)}, recall {_format_percent(recall)}, exact-label agreement {exact_label_agreement:.0%} "
        f"(TP={tp}, FP={fp}, FN={fn})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare HelpFlare's keyword, concept, and local TF-IDF matchers.")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--review-csv",
        type=Path,
        help="Use a completed blind reviewer CSV instead of the synthetic answer labels.",
    )
    inputs.add_argument(
        "--pilot-csv",
        type=Path,
        help="Evaluate a reviewed, consented pilot CSV stored outside this project folder.",
    )
    inputs.add_argument(
        "--holdout-csv", type=Path,
        help="Evaluate a completed independent review of the frozen synthetic holdout template.",
    )
    inputs.add_argument(
        "--fresh-holdout-csv", type=Path,
        help="Evaluate a completed review against nlp_fresh_holdout_template.csv.",
    )
    inputs.add_argument(
        "--validation-holdout-csv", type=Path,
        help="Evaluate a completed review against nlp_validation_holdout_template.csv.",
    )
    parser.add_argument(
        "--local-embeddings", action="store_true",
        help="Also evaluate local Ollama embeddings (default model: nomic-embed-text).",
    )
    args = parser.parse_args()

    programs = _read_programs()
    available = {str(program["name"]) for program in programs}
    pilot_versions = None
    if args.validation_holdout_csv or args.fresh_holdout_csv or args.holdout_csv:
        review_file = args.validation_holdout_csv or args.fresh_holdout_csv or args.holdout_csv
        template_file = (
            VALIDATION_HOLDOUT_TEMPLATE_PATH if args.validation_holdout_csv else
            FRESH_HOLDOUT_TEMPLATE_PATH if args.fresh_holdout_csv else
            HOLDOUT_TEMPLATE_PATH
        )
        cases = _read_holdout_cases(review_file, available, template_file)
        draft_labels = cases[0].group == "ai_draft_holdout"
        label_source = (
            "AI-generated draft labels; not independent review"
            if draft_labels else
            "reviewer-supplied labels for a frozen synthetic holdout (independence is not verifiable here)"
        )
        pilot = False
        holdout = True
    elif args.pilot_csv:
        pilot_versions = _validate_pilot_freeze(programs)
        cases = _read_pilot_cases(args.pilot_csv, available)
        label_source = "two independent reviewer labels, adjudicated where needed"
        pilot = True
        holdout = False
    else:
        cases = _read_benchmark()
        if args.review_csv:
            cases = _apply_review_labels(cases, args.review_csv, available)
            label_source = "reviewer-supplied labels for synthetic cases (reviewer independence is not verifiable here)"
        else:
            label_source = "synthetic, unreviewed labels"
        pilot = False
        holdout = False
    required = set().union(*(case.expected_programs for case in cases))
    if missing := required - available:
        raise SystemExit(f"Reviewed program(s) missing from the published catalogue: {', '.join(sorted(missing))}")

    rows = [
        (
            case,
            _candidate_names(case.description, programs, experiment=False, region=case.region if pilot else None),
            _candidate_names(case.description, programs, experiment=True, region=case.region if pilot else None),
        )
        for case in cases
    ]
    tfidf_predictions = _tfidf_predictions(cases, programs, pilot=pilot)
    if pilot:
        agreements = sum(case.reviewer_agreement is True for case, _, _ in rows)
        print("EXPLORATORY PILOT ONLY: these results do not establish generalized real-world accuracy or eligibility.")
        print("Consent, de-identification, reviewer independence, and sample representativeness are human assertions; this script cannot verify them.")
        print(f"Independent reviewers agreed before adjudication on {agreements}/{len(rows)} cases.")
        print(f"Frozen matcher version: {pilot_versions[0]}; catalogue version: {pilot_versions[1]}.")
    else:
        print("DIAGNOSTIC ONLY: synthetic scenarios do not estimate real-world accuracy.")
    if (args.holdout_csv or args.fresh_holdout_csv) and draft_labels:
        print("DRAFT LABELS ONLY: these scores measure agreement with AI-generated labels, not reviewed ground truth.")
    print(f"Label source: {label_source}.")
    case_type = "consented pilot" if pilot else "synthetic holdout" if holdout else "synthetic"
    print(f"Evaluated {len(rows)} {case_type} cases against {len(programs)} published program(s).")
    _print_score("Keyword baseline", rows, experiment=False)
    _print_score("Concept experiment", rows, experiment=True)
    precision, recall, exact, tp, fp, fn = _prediction_metrics(cases, tfidf_predictions)
    print(
        f"Local TF-IDF model (threshold 0.15): precision {_format_percent(precision)}, recall {_format_percent(recall)}, "
        f"exact-label agreement {exact:.0%} (TP={tp}, FP={fp}, FN={fn})"
    )
    if args.local_embeddings:
        embedding_scores = _ollama_scores(cases, programs)
        thresholds = [0.45] if pilot else [0.45, 0.55, 0.65, 0.75, 0.85, 0.95]
        for threshold in thresholds:
            embedding_predictions = _embedding_predictions(
                cases, programs, embedding_scores, pilot=pilot, threshold=threshold
            )
            precision, recall, exact, tp, fp, fn = _prediction_metrics(cases, embedding_predictions)
            print(
                f"Local Ollama embeddings (nomic-embed-text, threshold {threshold:.2f}): "
                f"precision {_format_percent(precision)}, recall {_format_percent(recall)}, "
                f"exact-label agreement {exact:.0%} (TP={tp}, FP={fp}, FN={fn})"
            )

    if not pilot:
        groups = sorted({case.group for case, _, _ in rows})
        print("\nConcept experiment by synthetic design group:")
        for group in groups:
            group_rows = [row for row in rows if row[0].group == group]
            precision, recall, exact_label_agreement, _, fp, fn = _metrics(group_rows, experiment=True)
            print(
                f"  {group} ({len(group_rows)}): precision {_format_percent(precision)}, recall {_format_percent(recall)}, "
                f"exact-label agreement {exact_label_agreement:.0%}, FP={fp}, FN={fn}"
            )

    errors = [(case, case.expected_programs, extracted) for case, _, extracted in rows if case.expected_programs != extracted]
    if errors:
        heading = "\nConcept experiment mismatches (opaque case IDs only):" if pilot else "\nConcept experiment mismatches (review before changing the lexicon):"
        print(heading)
        for case, expected, predicted in errors:
            if pilot:
                print(f"  {case.case_id}")
                continue
            expected_text = ", ".join(sorted(expected)) or "(none)"
            predicted_text = ", ".join(sorted(predicted)) or "(none)"
            print(f"  {case.case_id} expected {expected_text}; got {predicted_text}")



if __name__ == "__main__":
    main()
