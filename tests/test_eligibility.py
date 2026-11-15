import unittest
from types import SimpleNamespace

from app import _admin_payload, _eligibility_answers, _screen_eligibility


class EligibilityAndAdminValidationChecks(unittest.TestCase):
    def test_income_band_touching_limit_needs_exact_check(self):
        answers = _eligibility_answers({
            "post_matric_student": "yes",
            "welfare_category": "BC",
            "residence_type": "rural",
            "annual_income_band": "150k_200k",
            "epass_excluded_course_or_admission": "no",
            "application_type": "fresh",
        })
        screening = _screen_eligibility(SimpleNamespace(screening_profile="epass_post_matric"), answers)
        self.assertEqual(screening["status"], "needs_check")

    def test_income_band_at_or_below_limit_can_pass_screening_check(self):
        answers = _eligibility_answers({
            "post_matric_student": "yes",
            "welfare_category": "BC",
            "residence_type": "rural",
            "annual_income_band": "100k_150k",
            "epass_excluded_course_or_admission": "no",
            "application_type": "fresh",
        })
        screening = _screen_eligibility(SimpleNamespace(screening_profile="epass_post_matric"), answers)
        self.assertEqual(screening["status"], "no_conflict_found")

    def test_pmay_income_band_needs_route_confirmation(self):
        answers = _eligibility_answers({"annual_income_band": "600k_900k"})
        screening = _screen_eligibility(SimpleNamespace(screening_profile="pmay_u2"), answers)
        self.assertEqual(screening["status"], "needs_check")
        self.assertTrue(any("applicable EWS, LIG, or MIG" in check["message"] for check in screening["checks"]))

    def test_admin_rejects_non_string_status_without_server_error(self):
        with self.assertRaisesRegex(ValueError, "Status"):
            _admin_payload({
                "name": "Example",
                "description": "Example description",
                "category": "Example",
                "source_name": "Example source",
                "needs": ["example need"],
                "is_demo": True,
                "status": [],
            })

    def test_admin_requires_iso_formatted_verification_date(self):
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            _admin_payload({
                "name": "Example",
                "description": "Example description",
                "category": "Example",
                "source_name": "Example source",
                "needs": ["example need"],
                "source_url": "https://example.gov.in",
                "last_verified_on": "20261026",
                "is_demo": False,
            })


if __name__ == "__main__":
    unittest.main()
