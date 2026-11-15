import csv
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from nlp_experiment import (
    HOLDOUT_CSV_FIELDS,
    PILOT_CSV_FIELDS,
    PILOT_FREEZE_PATH,
    ROOT,
    _candidate_names,
    _ollama_predictions,
    _read_holdout_cases,
    _read_pilot_cases,
    _parse_program_names,
    _validate_pilot_freeze,
    _tfidf_predictions,
    extract_need_concepts,
    VALIDATION_HOLDOUT_TEMPLATE_PATH,
)


def pilot_row(**overrides):
    row = {
        "case_id": "RW-0001",
        "region": "Telangana",
        "description": "Synthetic test description about needing rent support.",
        "consent_confirmed": "yes",
        "deidentified": "yes",
        "reviewer_1_programs": "Example A",
        "reviewer_1_rationale": "Synthetic test rationale.",
        "reviewer_1_id": "R-01",
        "reviewer_2_programs": "Example A",
        "reviewer_2_rationale": "Independent synthetic test rationale.",
        "reviewer_2_id": "R-02",
        "adjudicated_programs": "",
        "adjudication_rationale": "",
        "adjudicator_id": "",
    }
    row.update(overrides)
    return row


class PilotEvaluationChecks(unittest.TestCase):
    def test_validation_holdout_loader_checks_completed_copy_against_its_template(self):
        with VALIDATION_HOLDOUT_TEMPLATE_PATH.open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source))
        for row in rows:
            row.update(reviewer_programs="none", reviewer_rationale="Test rationale.", reviewer_id="R-01")
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "fresh.csv"
        with path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=HOLDOUT_CSV_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        cases = _read_holdout_cases(path, set(), VALIDATION_HOLDOUT_TEMPLATE_PATH)
        self.assertEqual(len(cases), 24)
        self.assertEqual(cases[0].group, "independent_holdout")

    def test_separate_development_cases_match_concept_labels(self):
        cases = json.loads((ROOT / "nlp_dev_cases.json").read_text(encoding="utf-8"))
        for case in cases:
            with self.subTest(case_id=case["id"]):
                self.assertEqual(extract_need_concepts(case["description"]), set(case["expected_concepts"]))

    def test_local_tfidf_model_matches_catalogue_text_without_network(self):
        programs = [
            {"name": "Education aid", "description": "Help paying for college tuition", "needs": ["college fees"], "regions": []},
            {"name": "Medical aid", "description": "Hospital treatment and surgery", "needs": ["medical treatment"], "regions": []},
        ]
        cases = [SimpleNamespace(description="I cannot afford college tuition", region="")]
        self.assertEqual(_tfidf_predictions(cases, programs, pilot=False), [{"Education aid"}])

    def test_local_embedding_match_uses_loopback_and_ranks_semantically(self):
        programs = [
            {"name": "Education aid", "description": "Help paying for college tuition", "needs": ["college fees"], "regions": []},
            {"name": "Medical aid", "description": "Hospital treatment and surgery", "needs": ["medical treatment"], "regions": []},
        ]
        cases = [SimpleNamespace(description="I cannot afford college tuition", region="")]
        response = SimpleNamespace(read=lambda: b'{"embeddings":[[1,0],[0,1],[1,0]]}')
        with patch("nlp_experiment.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            self.assertEqual(_ollama_predictions(cases, programs, pilot=False), [{"Education aid"}])
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/embed")

    def test_concept_experiment_skips_negated_or_resolved_needs(self):
        for description in (
            "I no longer need help with college fees; the payment has been made.",
            "Hospital bills are covered, so I am not seeking treatment help.",
            "I do not need surgery costs covered; the insurer approved the claim.",
            "I already own a house and do not need housing support.",
        ):
            with self.subTest(description=description):
                self.assertEqual(extract_need_concepts(description), set())

    def test_concept_experiment_handles_remaining_synthetic_paraphrases(self):
        cases = (
            ("We need assistance with a medical bill after the operation.", {"medical_treatment_costs"}),
            ("We need low-cost housing near my workplace.", {"housing_support"}),
            ("My parents need a home of their own and help with university tuition.", {"housing_support", "education_costs"}),
            ("I need help covering the fees for my university term.", {"education_costs"}),
            ("Our family is looking for an affordable apartment in the city.", {"housing_support"}),
            ("The hospital quoted a high charge for surgery.", {"medical_treatment_costs"}),
            ("My college expenses make it difficult to stay enrolled.", {"education_costs"}),
        )
        for description, expected in cases:
            with self.subTest(description=description):
                self.assertEqual(extract_need_concepts(description), expected)

    def test_concept_experiment_matches_ncs_job_and_resume_needs(self):
        programs = [{
            "name": "National Career Service (NCS)",
            "needs": ["job search", "improving my resume", "job fair"],
            "regions": [],
        }]
        description = "I need help finding a job and improving my resume."
        self.assertEqual(extract_need_concepts(description), {"employment_career_support"})
        self.assertEqual(
            _candidate_names(description, programs, experiment=True),
            {"National Career Service (NCS)"},
        )

    def write_pilot(self, rows):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "pilot.csv"
        with path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=PILOT_CSV_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_reads_agreed_consenting_and_adjudicated_cases(self):
        disagreement = pilot_row(
            case_id="RW-0002",
            reviewer_2_programs="Example B",
            adjudicated_programs="Example A",
            adjudication_rationale="Synthetic adjudication rationale.",
            adjudicator_id="A-01",
        )
        cases = _read_pilot_cases(
            self.write_pilot([pilot_row(), disagreement]),
            {"Example A", "Example B"},
        )
        self.assertEqual([case.reviewer_agreement for case in cases], [True, False])
        self.assertEqual(cases[0].expected_programs, frozenset({"Example A"}))
        self.assertEqual(cases[1].expected_programs, frozenset({"Example A"}))
        self.assertEqual(cases[0].region, "Telangana")

    def test_rejects_missing_consent_attestation(self):
        path = self.write_pilot([pilot_row(consent_confirmed="no")])
        with self.assertRaisesRegex(SystemExit, "consent"):
            _read_pilot_cases(path, {"Example A"})

        path = self.write_pilot([pilot_row(deidentified="no")])
        with self.assertRaisesRegex(SystemExit, "de-identification"):
            _read_pilot_cases(path, {"Example A"})

    def test_rejects_overlong_pilot_description(self):
        path = self.write_pilot([pilot_row(description="x" * 1201)])
        with self.assertRaisesRegex(SystemExit, "1–1,200 characters"):
            _read_pilot_cases(path, {"Example A"})

    def test_rejects_common_direct_identifiers_without_echoing_them(self):
        for sensitive_text in (
            "Please contact me at person@example.test",
            "My mobile number is 98765 43210",
            "My Aadhaar number is 1234 5678 9012",
            "My PAN is ABCDE1234F",
        ):
            with self.subTest(identifier_type=sensitive_text.split()[0]):
                path = self.write_pilot([pilot_row(description=f"I need housing help. {sensitive_text}")])
                with self.assertRaisesRegex(SystemExit, "direct contact or government-ID details") as error:
                    _read_pilot_cases(path, {"Example A"})
                self.assertNotIn(sensitive_text, str(error.exception))

        rationale = self.write_pilot([pilot_row(reviewer_1_rationale="Contact: person@example.test")])
        with self.assertRaisesRegex(SystemExit, "free-text fields may contain"):
            _read_pilot_cases(rationale, {"Example A"})

    def test_unknown_pilot_labels_are_not_echoed_to_terminal(self):
        sensitive_text = "reviewer@example.com"
        with self.assertRaises(SystemExit) as error:
            _parse_program_names(sensitive_text, "Pilot CSV", 2, {"Example A"})
        self.assertNotIn(sensitive_text, str(error.exception))

    def test_pilot_freeze_blocks_pending_human_review_and_approval(self):
        freeze = json.loads(PILOT_FREEZE_PATH.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(SystemExit, "human verification of NCS is still pending"):
            _validate_pilot_freeze(freeze["catalogue"])

        freeze["ncs_human_review_status"] = "verified"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "freeze.json"
            path.write_text(json.dumps(freeze), encoding="utf-8")
            with patch("nlp_experiment.PILOT_FREEZE_PATH", path):
                with self.assertRaisesRegex(SystemExit, "supervisor/department approval is still pending"):
                    _validate_pilot_freeze(freeze["catalogue"])

    def test_pilot_freeze_rejects_changed_source_checksum(self):
        freeze = json.loads(PILOT_FREEZE_PATH.read_text(encoding="utf-8"))
        freeze["artifacts"]["matching.py"] = "0" * 64
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "freeze.json"
            path.write_text(json.dumps(freeze), encoding="utf-8")
            with patch("nlp_experiment.PILOT_FREEZE_PATH", path):
                with self.assertRaisesRegex(SystemExit, r"checksum mismatch \(matching\.py\)"):
                    _validate_pilot_freeze(freeze["catalogue"])

    def test_rejects_unknown_labels_and_unadjudicated_disagreement(self):
        unknown = self.write_pilot([pilot_row(reviewer_1_programs="Unpublished program")])
        with self.assertRaisesRegex(SystemExit, "unknown"):
            _read_pilot_cases(unknown, {"Example A"})

        disagreement = self.write_pilot([pilot_row(reviewer_2_programs="none")])
        with self.assertRaisesRegex(SystemExit, "adjudication"):
            _read_pilot_cases(disagreement, {"Example A"})

    def test_rejects_files_inside_project(self):
        with self.assertRaisesRegex(SystemExit, "outside"):
            _read_pilot_cases(ROOT / ".gitignore", {"Example A"})

    def test_pilot_region_filter_matches_production_region_rules(self):
        programs = [
            {"name": "Telangana program", "needs": ["rent"], "regions": ["Telangana"]},
            {"name": "Global program", "needs": ["rent"], "regions": []},
            {"name": "Other-state program", "needs": ["rent"], "regions": ["Andhra Pradesh"]},
        ]
        self.assertEqual(
            _candidate_names("I need rent support", programs, experiment=False, region="Hyderabad, Telangana"),
            {"Telangana program", "Global program"},
        )
        self.assertEqual(
            _candidate_names("I need rent support", programs, experiment=False, region=""),
            {"Telangana program", "Global program", "Other-state program"},
        )


if __name__ == "__main__":
    unittest.main()
