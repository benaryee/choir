"""Signing up, signing in, staying signed in and changing a password."""
import unittest

from app import accounts, db

from .helpers import PASSWORD, browser, member, new_phone


def signup(client, **changes):
    body = {"name": "Kofi Boateng", "phone": new_phone(), "password": PASSWORD, "code": "VBCI-DOM"}
    body.update(changes)
    return client.post("/api/auth/signup", json=body)


class Signup(unittest.TestCase):
    def test_needs_a_valid_code(self):
        for code in ("", "WRONG", "VBCI"):
            response = signup(browser(), code=code)
            self.assertEqual(response.status_code, 400, code)
            self.assertIn("referral code", response.json()["detail"])

    def test_code_is_forgiving_about_case_and_spaces(self):
        for code in ("vbci-dom", "  VBCI-DOM ", "Other-Choir"):
            response = signup(browser(), code=code)
            self.assertEqual(response.status_code, 200, code)
            self.assertEqual(response.json()["signup_code"], code.strip().upper())

    def test_signs_the_person_in(self):
        client = browser()
        self.assertEqual(client.get("/api/auth/me").status_code, 401)
        created = signup(client, name="  Akua   Owusu ").json()
        self.assertEqual(created["name"], "Akua Owusu")
        self.assertFalse(created["is_admin"])
        me = client.get("/api/auth/me").json()
        self.assertEqual(me["user"]["id"], created["id"])
        self.assertEqual(me["practice"], {"week_seconds": 0, "total_seconds": 0})

    def test_one_account_per_phone_however_it_is_typed(self):
        self.assertEqual(signup(browser(), phone="024 555 0101").json()["phone"], "+233245550101")
        for same in ("0245550101", "+233 24 555 0101", "233245550101", "00233245550101", "245550101"):
            response = signup(browser(), phone=same)
            self.assertEqual(response.status_code, 400, same)
            self.assertIn("already has an account", response.json()["detail"])

    def test_refuses_what_is_not_a_phone_a_name_or_a_password(self):
        self.assertEqual(signup(browser(), phone="12345").status_code, 400)
        self.assertEqual(signup(browser(), phone="not a number").status_code, 400)
        self.assertEqual(signup(browser(), name=" ").status_code, 400)
        self.assertEqual(signup(browser(), password="short").status_code, 400)

    def test_password_and_session_are_not_kept_readable(self):
        client = browser()
        phone = new_phone()
        signup(client, phone=phone)
        token = client.cookies.get(accounts.SESSION_COOKIE)
        with db.reading() as conn:
            stored = conn.execute(
                "SELECT password_hash FROM users WHERE phone = ?", (accounts.normalise_phone(phone),)
            ).fetchone()[0]
            tokens = [row[0] for row in conn.execute("SELECT token_hash FROM sessions")]
        self.assertTrue(stored.startswith("scrypt$"))
        self.assertNotIn(PASSWORD, stored)
        self.assertTrue(token)
        self.assertNotIn(token, tokens)


class SigningIn(unittest.TestCase):
    def test_right_and_wrong(self):
        phone = new_phone()
        signup(browser(), phone=phone)
        wrong = browser().post("/api/auth/login", json={"phone": phone, "password": "not it at all"})
        unknown = browser().post("/api/auth/login", json={"phone": new_phone(), "password": PASSWORD})
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(unknown.status_code, 401)
        # Nothing tells a stranger which of the two was wrong.
        self.assertEqual(wrong.json(), unknown.json())

        client = browser()
        right = client.post("/api/auth/login", json={"phone": phone, "password": PASSWORD})
        self.assertEqual(right.status_code, 200)
        self.assertEqual(client.get("/api/auth/me").status_code, 200)

    def test_cookie_is_out_of_reach_of_scripts_and_other_sites(self):
        response = signup(browser())
        cookie = response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=lax", cookie)

    def test_stops_answering_after_repeated_wrong_passwords(self):
        phone = new_phone()
        signup(browser(), phone=phone)
        client = browser()
        for _ in range(5):
            self.assertEqual(
                client.post("/api/auth/login", json={"phone": phone, "password": "guess guess"}).status_code, 401
            )
        locked = client.post("/api/auth/login", json={"phone": phone, "password": PASSWORD})
        self.assertEqual(locked.status_code, 429)
        self.assertIn("Try again in", locked.json()["detail"])
        # Somebody else's number is not affected.
        other = new_phone()
        signup(browser(), phone=other)
        self.assertEqual(
            browser().post("/api/auth/login", json={"phone": other, "password": PASSWORD}).status_code, 200
        )

    def test_signing_out_ends_the_session(self):
        client, _ = member()
        token = client.cookies.get(accounts.SESSION_COOKIE)
        self.assertEqual(client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(client.get("/api/auth/me").status_code, 401)
        # The old cookie is no use to anyone who kept a copy.
        thief = browser()
        thief.cookies.set(accounts.SESSION_COOKIE, token)
        self.assertEqual(thief.get("/api/auth/me").status_code, 401)

    def test_a_made_up_cookie_is_nobody(self):
        client = browser()
        client.cookies.set(accounts.SESSION_COOKIE, "made-up")
        self.assertEqual(client.get("/api/auth/me").status_code, 401)


class ChangingPassword(unittest.TestCase):
    def test_needs_the_current_one_and_signs_other_devices_out(self):
        phone = new_phone()
        laptop = browser()
        signup(laptop, phone=phone)
        mobile = browser()
        mobile.post("/api/auth/login", json={"phone": phone, "password": PASSWORD})

        refused = laptop.post("/api/auth/password", json={"current": "wrong one!", "new": "another good one"})
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            laptop.post("/api/auth/password", json={"current": PASSWORD, "new": "short"}).status_code, 400
        )
        changed = laptop.post("/api/auth/password", json={"current": PASSWORD, "new": "another good one"})
        self.assertEqual(changed.status_code, 200)

        self.assertEqual(laptop.get("/api/auth/me").status_code, 200)   # still signed in here
        self.assertEqual(mobile.get("/api/auth/me").status_code, 401)   # but not there
        self.assertEqual(browser().post("/api/auth/login", json={"phone": phone, "password": PASSWORD}).status_code, 401)
        self.assertEqual(
            browser().post("/api/auth/login", json={"phone": phone, "password": "another good one"}).status_code, 200
        )


if __name__ == "__main__":
    unittest.main()
