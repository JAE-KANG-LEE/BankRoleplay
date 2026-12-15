from django.test import TestCase, Client
from django.core.cache import cache


class AccountTests(TestCase):
    def setUp(self):
        self.client.get("/")
        self.addCleanup(cache.clear)

    def submit(self, **payload):
        return self.client.post("/api/account",payload,content_type="application/json")

    def test_registration_and_csrf(self):
        self.assertEqual(self.submit(op="join",name="tester",password="reallyStrong191!").status_code,400)
        self.assertEqual(self.submit(op="join",name="tester",password="12345678",confirmation="12345678").status_code,400)
        self.assertEqual(self.submit(op="invalid").status_code,400)
        protected=Client(enforce_csrf_checks=True)
        self.assertEqual(protected.post("/api/account",{"op":"logout"},content_type="application/json").status_code,403)
        self.assertIn("no-store", self.client.get("/api/state")["Cache-Control"])

    def test_failed_login_window(self):
        for _ in range(6):
            self.assertEqual(self.submit(op="login",name="none",password="incorrect").status_code,401)
        self.assertEqual(self.submit(op="login",name="none",password="incorrect").status_code,429)
        self.assertEqual(self.submit(op="login",name="another",password="incorrect").status_code,401)
