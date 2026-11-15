import unittest

import test_bootstrap

from app import app


class AdminAuthChecks(unittest.TestCase):
    def setUp(self):
        self.previous_password = app.config["ADMIN_PASSWORD"]
        app.config["ADMIN_PASSWORD"] = "test-admin-password-long"
        self.client = app.test_client()

    def tearDown(self):
        app.config["ADMIN_PASSWORD"] = self.previous_password

    def test_admin_page_shows_login_and_records_require_authentication(self):
        page = self.client.get("/admin")
        self.assertEqual(page.status_code, 200)
        markup = page.get_data(as_text=True)
        self.assertIn('id="adminLogin"', markup)
        self.assertEqual(self.client.get("/api/admin/programs").status_code, 401)

    def test_admin_requires_configured_password(self):
        app.config["ADMIN_PASSWORD"] = None
        self.assertEqual(self.client.get("/api/admin/session").status_code, 503)
        self.assertEqual(self.client.get("/api/admin/programs").status_code, 503)

    def test_login_and_logout_require_password_and_csrf(self):
        csrf = self.client.get("/api/admin/session").get_json()["csrf_token"]
        self.assertEqual(self.client.post("/api/admin/login", json={"password": "wrong"}).status_code, 400)
        bad_password = self.client.post(
            "/api/admin/login", json={"password": "wrong"}, headers={"X-CSRF-Token": csrf}
        )
        self.assertEqual(bad_password.status_code, 401)
        login = self.client.post(
            "/api/admin/login", json={"password": "test-admin-password-long"}, headers={"X-CSRF-Token": csrf}
        )
        self.assertEqual(login.status_code, 200, login.get_json())
        csrf = login.get_json()["csrf_token"]
        self.assertEqual(self.client.get("/api/admin/programs").status_code, 200)
        logout = self.client.post("/api/admin/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(logout.status_code, 200, logout.get_json())
        self.assertEqual(self.client.get("/api/admin/programs").status_code, 401)

    def test_catalogue_mutations_require_authenticated_csrf_session(self):
        csrf = self.client.get("/api/admin/session").get_json()["csrf_token"]
        payload = {
            "name": "Sign-in test record",
            "description": "Temporary test record.",
            "category": "Test",
            "needs": ["testing"],
            "source_name": "Test source",
            "is_demo": True,
        }
        unauthorized = self.client.post(
            "/api/admin/programs", json=payload, headers={"X-CSRF-Token": csrf}
        )
        self.assertEqual(unauthorized.status_code, 401)
        self.client.post("/api/admin/login", json={"password": "test-admin-password-long"}, headers={"X-CSRF-Token": csrf})
        csrf = self.client.get("/api/admin/session").get_json()["csrf_token"]

        created = self.client.post(
            "/api/admin/programs", json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        record_id = created.get_json()["program"]["id"]
        deleted = self.client.delete(
            f"/api/admin/programs/{record_id}",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(deleted.status_code, 200, deleted.get_json())


if __name__ == "__main__":
    unittest.main()
