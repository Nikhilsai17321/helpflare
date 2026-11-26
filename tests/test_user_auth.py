import tempfile
import unittest
import uuid
import test_bootstrap
from pathlib import Path
from sqlalchemy import create_engine, delete, inspect, select

from app import SessionLocal, UserAccount, _user_auth_rate_limit, _user_login_attempts, _user_login_attempts_lock, app, migrate_database


class UserAuthChecks(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.username = f"testauth_{uuid.uuid4().hex[:12]}"

    def tearDown(self):
        with SessionLocal() as db:
            db.execute(delete(UserAccount).where(UserAccount.username == self.username))
            db.commit()

    def csrf(self):
        return self.client.get("/api/auth/session").get_json()["csrf_token"]

    def register(self):
        return self.client.post(
            "/api/auth/register",
            json={"username": self.username, "password": "correct horse battery staple"},
            headers={"X-CSRF-Token": self.csrf()},
        )

    def test_user_can_register_sign_in_use_finder_and_sign_out(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        registered = self.register()
        self.assertEqual(registered.status_code, 201, registered.get_json())
        duplicate = self.client.post(
            "/api/auth/register",
            json={"username": self.username, "password": "correct horse battery staple"},
            headers={"X-CSRF-Token": registered.get_json()["csrf_token"]},
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(self.client.get("/api/catalog").status_code, 200)
        self.assertEqual(self.client.post("/api/recommendations", json={"situation": "college fees"}).status_code, 200)
        stream = self.client.get("/api/events", buffered=False)
        self.assertEqual(stream.status_code, 200)
        stream.close()
        with SessionLocal() as db:
            account = db.scalar(select(UserAccount).where(UserAccount.username == self.username))
            self.assertNotEqual(account.password_hash, "correct horse battery staple")
        logout = self.client.post(
            "/api/auth/logout", headers={"X-CSRF-Token": registered.get_json()["csrf_token"]}
        )
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get("/api/catalog").status_code, 401)
        login = self.client.post(
            "/api/auth/login",
            json={"username": self.username.upper(), "password": "correct horse battery staple"},
            headers={"X-CSRF-Token": self.csrf()},
        )
        self.assertEqual(login.status_code, 200, login.get_json())
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_auth_requires_csrf_and_valid_password_policy(self):
        self.assertEqual(self.client.post("/api/auth/register", json={}).status_code, 400)
        response = self.client.post(
            "/api/auth/register",
            json={"username": self.username, "password": "short"},
            headers={"X-CSRF-Token": self.csrf()},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"username": self.username, "password": "wrong password"},
                headers={"X-CSRF-Token": self.csrf()},
            ).status_code,
            401,
        )

    def test_catalogue_admin_login_remains_separate(self):
        self.assertEqual(self.client.get("/admin").status_code, 200)
        expected = 503 if not app.config["ADMIN_PASSWORD"] else 401
        self.assertEqual(self.client.get("/api/admin/programs").status_code, expected)

    def test_recommendation_catalogue_programs_still_work_after_sign_in(self):
        self.assertEqual(self.register().status_code, 201)
        cases = (
            ("I cannot afford my college tuition", "Telangana ePASS Post Matric Scholarships"),
            ("I am a student and cannot afford my college fees.", "Telangana ePASS Post Matric Scholarships"),
            ("I need a scholarship for college.", "Telangana ePASS Post Matric Scholarships"),
            ("My family needs help with medical expenses and health coverage", "Telangana Cheyutha Health Coverage"),
            ("I need health coverage for hospital treatment.", "Telangana Cheyutha Health Coverage"),
            ("I need affordable housing or help buying a home", "Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)"),
            ("I need affordable urban housing support.", "Pradhan Mantri Awas Yojana–Urban 2.0 (PMAY-U 2.0)"),
            ("I need help finding a job and improving my resume", "National Career Service (NCS)"),
            ("I need help finding a job and improving my resume.", "National Career Service (NCS)"),
        )
        for situation, expected_name in cases:
            with self.subTest(program=expected_name):
                response = self.client.post("/api/recommendations", json={"situation": situation})
                self.assertEqual(response.status_code, 200, response.get_json())
                self.assertIn(expected_name, {item["name"] for item in response.get_json()["matches"]})

    def test_website_has_sample_prompts_for_all_current_catalogue_areas(self):
        self.assertEqual(self.register().status_code, 201)
        page = self.client.get("/").get_data(as_text=True)
        for prompt in (
            "I am a student and cannot afford my college fees.",
            "I need a scholarship for college.",
            "I need health coverage for hospital treatment.",
            "I need affordable urban housing support.",
            "I need help finding a job and improving my resume.",
        ):
            with self.subTest(prompt=prompt):
                self.assertIn(f'data-example="{prompt}"', page)

    def test_ncs_job_fair_matches_but_unrelated_grocery_need_does_not(self):
        self.assertEqual(self.register().status_code, 201)
        job_fair = self.client.post("/api/recommendations", json={"situation": "I am looking for an upcoming job fair."})
        self.assertEqual(job_fair.status_code, 200, job_fair.get_json())
        self.assertIn("National Career Service (NCS)", {item["name"] for item in job_fair.get_json()["matches"]})
        unrelated = self.client.post("/api/recommendations", json={"situation": "I need help getting groceries this week."})
        self.assertEqual(unrelated.status_code, 200, unrelated.get_json())
        self.assertNotIn("National Career Service (NCS)", {item["name"] for item in unrelated.get_json()["matches"]})

    def test_health_and_public_login_page_remain_available_without_auth(self):
        page = self.client.get("/login")
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="authForm"', page.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        self.assertEqual(self.client.get("/api/events").status_code, 401)

    def test_user_authentication_attempts_are_rate_limited(self):
        test_ip = "test-rate-limit"
        with _user_login_attempts_lock:
            _user_login_attempts.pop(test_ip, None)
        try:
            with app.app_context():
                for _ in range(5):
                    self.assertIsNone(_user_auth_rate_limit(test_ip, "login"))
                limited = _user_auth_rate_limit(test_ip, "login")
                self.assertEqual(limited.status_code, 429)
                self.assertGreater(int(limited.headers["Retry-After"]), 0)
        finally:
            with _user_login_attempts_lock:
                _user_login_attempts.pop(test_ip, None)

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
                    self.assertIn("user_accounts", inspect(test_engine).get_table_names())
            finally:
                test_engine.dispose()


if __name__ == "__main__":
    unittest.main()
