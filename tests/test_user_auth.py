import unittest
import tempfile
import test_bootstrap
from pathlib import Path
from sqlalchemy import create_engine

from app import app, migrate_database


class UserSignInRemovalChecks(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_user_auth_routes_are_removed(self):
        self.assertEqual(self.client.get("/api/auth/session").status_code, 404)
        for route in ("register", "login", "verify", "logout"):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(f"/api/auth/{route}", json={}).status_code, 404)

    def test_user_pages_and_api_work_without_credentials(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        markup = page.get_data(as_text=True)
        self.assertNotIn('id="authGate"', markup)
        self.assertNotIn('name="username"', markup)
        self.assertIn('id="appContent"', markup)

        self.assertEqual(self.client.get("/api/catalog").status_code, 200)
        self.assertEqual(self.client.get("/api/health").get_json(), {"status": "ok", "database": "ok"})
        response = self.client.post("/api/recommendations", json={"situation": "college fees"})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["stored"], False)
        self.assertIn(
            "Telangana ePASS Post Matric Scholarships",
            {match["name"] for match in response.get_json()["matches"]},
        )

        stream = self.client.get("/api/events", buffered=False)
        self.assertEqual(stream.status_code, 200)
        stream.close()

    def test_health_and_housing_descriptions_recommend_their_programs(self):
        cases = (
            ("My family needs help with medical expenses and health coverage", "Telangana Cheyutha Health Coverage"),
            ("I need affordable housing or help buying a home", "Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)"),
        )
        for situation, expected_name in cases:
            with self.subTest(program=expected_name):
                response = self.client.post("/api/recommendations", json={"situation": situation})
                self.assertEqual(response.status_code, 200, response.get_json())
                match = next(
                    (item for item in response.get_json()["matches"] if item["name"] == expected_name),
                    None,
                )
                self.assertIsNotNone(match)
                self.assertTrue(match["matched_needs"])
                self.assertTrue(match["eligibility_checks"])
                self.assertTrue(match["application_steps"])
                self.assertTrue(match["source_url"].startswith("https://"))

    def test_job_search_and_resume_description_recommends_ncs(self):
        response = self.client.post(
            "/api/recommendations",
            json={"situation": "I need help finding a job and improving my resume"},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        match = next(
            (item for item in response.get_json()["matches"] if item["name"] == "National Career Service (NCS)"),
            None,
        )
        self.assertIsNotNone(match)
        self.assertIn("improving my resume", match["matched_needs"])
        self.assertEqual(match["source_url"], "https://www.ncs.gov.in/")
        self.assertIn("free", " ".join(match["eligibility_checks"]).lower())

    def test_startup_preserves_legacy_account_data(self):
        with tempfile.TemporaryDirectory() as directory:
            test_engine = create_engine(f"sqlite:///{Path(directory) / 'test.db'}")
            try:
                with test_engine.begin() as connection:
                    connection.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(80))")
                    connection.exec_driver_sql("INSERT INTO users (id, name) VALUES (1, 'keep me')")

                migrate_database(test_engine)

                with test_engine.connect() as connection:
                    self.assertEqual(connection.exec_driver_sql("SELECT name FROM users WHERE id = 1").scalar_one(), "keep me")
            finally:
                test_engine.dispose()


if __name__ == "__main__":
    unittest.main()
