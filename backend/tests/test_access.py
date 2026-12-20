"""Who may see and do what: a person's own songs, and the admin portal."""
import time
import unittest
from unittest import mock

from app import accounts, practice
from app.jobs import get_job_store

from .helpers import PASSWORD, browser, member

SOLFA = b"key: C\ntime: 4/4\n\nsoprano: d : r : m : f | s : - : - : - |\nalto: d : d : d : d | m : - : - : - |\n"


def upload(client, name="song.solfa", data=SOLFA):
    return client.post("/api/upload", files={"file": (name, data, "text/plain")})


class NotSignedIn(unittest.TestCase):
    def test_nothing_but_the_health_check_answers(self):
        client = browser()
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(upload(client).status_code, 401)
        for path in ("/api/jobs", "/api/jobs/abc", "/files/abc/score.musicxml",
                     "/api/admin/overview", "/api/admin/users", "/api/admin/songs"):
            self.assertEqual(client.get(path).status_code, 401, path)
        self.assertEqual(client.post("/api/jobs/abc/practice", json={"voice": "alto", "sound": "piano", "seconds": 5}).status_code, 401)


@mock.patch("app.main.enqueue")  # the song is stored but not processed
class OwnSongsOnly(unittest.TestCase):
    def test_a_song_belongs_to_whoever_uploaded_it(self, _enqueue):
        ama, _ = member("Ama")
        kojo, _ = member("Kojo")
        admin, _ = member("Director", admin=True)
        job_id = upload(ama, "Ama's song.solfa").json()["job_id"]

        self.assertEqual([song["id"] for song in ama.get("/api/jobs").json()], [job_id])
        self.assertEqual(kojo.get("/api/jobs").json(), [])

        original = f"/files/{job_id}/original/Ama's song.solfa"
        self.assertEqual(ama.get(f"/api/jobs/{job_id}").status_code, 200)
        self.assertEqual(ama.get(original).content, SOLFA)
        # To anyone else the song does not exist.
        self.assertEqual(kojo.get(f"/api/jobs/{job_id}").status_code, 404)
        self.assertEqual(kojo.get(original).status_code, 404)
        self.assertEqual(kojo.post(f"/api/jobs/{job_id}/corrections", json={"corrections": []}).status_code, 404)
        self.assertEqual(kojo.post(f"/api/jobs/{job_id}/practice", json={"voice": "alto", "sound": "piano", "seconds": 5}).status_code, 404)
        # An admin may open any song.
        self.assertEqual(admin.get(f"/api/jobs/{job_id}").status_code, 200)
        self.assertEqual(admin.get(original).status_code, 200)

    def test_upload_name_cannot_leave_its_folder(self, _enqueue):
        ama, _ = member()
        job_id = upload(ama, "../../outside.solfa").json()["job_id"]
        self.assertEqual(ama.get(f"/api/jobs/{job_id}").json()["filename"], "outside.solfa")
        self.assertEqual(ama.get("/files/../../etc/passwd").status_code, 404)

    def test_practice_time_adds_up(self, _enqueue):
        ama, user = member()
        job_id = upload(ama).json()["job_id"]
        report = lambda **body: ama.post(f"/api/jobs/{job_id}/practice", json=body)  # noqa: E731
        self.assertEqual(report(voice="alto", sound="piano", seconds=20).status_code, 200)
        self.assertEqual(report(voice="alto", sound="piano", seconds=15.5).status_code, 200)
        self.assertEqual(report(voice="full", sound="voice", seconds=10).status_code, 200)
        self.assertEqual(report(voice="alto", sound="piano", seconds=-5).status_code, 200)  # ignored
        self.assertEqual(report(voice="alto", sound="piano", seconds=100000).status_code, 200)  # capped
        self.assertEqual(report(voice="alto", sound="kazoo", seconds=5).status_code, 400)
        self.assertEqual(report(voice="everyone", sound="piano", seconds=5).status_code, 422)
        totals = ama.get("/api/auth/me").json()["practice"]
        self.assertEqual(totals, {"week_seconds": 165.5, "total_seconds": 165.5})
        self.assertEqual(practice.totals(user["id"])["total_seconds"], 165.5)


@mock.patch("app.main.enqueue")
class AdminPortal(unittest.TestCase):
    def test_members_are_kept_out(self, _enqueue):
        ama, user = member()
        for path in ("/api/admin/overview", "/api/admin/users", "/api/admin/songs", f"/api/admin/users/{user['id']}"):
            self.assertEqual(ama.get(path).status_code, 403, path)
        self.assertEqual(ama.post(f"/api/admin/users/{user['id']}/reset-password").status_code, 403)
        self.assertEqual(ama.post(f"/api/admin/users/{user['id']}/active", json={"active": False}).status_code, 403)

    def test_shows_who_joined_what_they_uploaded_and_practised(self, _enqueue):
        admin, _ = member("Director", admin=True)
        esi, user = member("Esi Portal-Test")
        job_id = upload(esi, "Esi's hymn.solfa").json()["job_id"]
        esi.post(f"/api/jobs/{job_id}/practice", json={"voice": "tenor", "sound": "piano", "seconds": 90})

        overview = admin.get("/api/admin/overview").json()
        self.assertGreaterEqual(overview["members"], 2)
        self.assertGreaterEqual(overview["songs_week"], 1)
        self.assertGreaterEqual(overview["practice_week_seconds"], 90)
        mine = [item for item in overview["activity"] if item["who"] == "Esi Portal-Test"]
        self.assertEqual({item["what"] for item in mine}, {"joined", "uploaded", "practised"})
        self.assertEqual([i for i in mine if i["what"] == "practised"][0]["seconds"], 90)

        row = next(p for p in admin.get("/api/admin/users").json() if p["user"]["id"] == user["id"])
        self.assertEqual((row["songs"], row["week_seconds"], row["total_seconds"]), (1, 90, 90))
        self.assertNotIn("password_hash", row["user"])

        detail = admin.get(f"/api/admin/users/{user['id']}").json()
        self.assertEqual([song["filename"] for song in detail["songs"]], ["Esi's hymn.solfa"])
        self.assertEqual(
            [(p["song"], p["voice"], p["sound"], p["seconds"]) for p in detail["practised"]],
            [("Esi's hymn.solfa", "tenor", "piano", 90)],
        )
        songs = admin.get("/api/admin/songs").json()
        self.assertIn(("Esi's hymn.solfa", "Esi Portal-Test"), [(s["filename"], s["owner"]) for s in songs])
        self.assertEqual(admin.get("/api/admin/users/999999").status_code, 404)

    def test_resetting_a_forgotten_password(self, _enqueue):
        admin, _ = member("Director", admin=True)
        yaw, user = member("Yaw")
        new = admin.post(f"/api/admin/users/{user['id']}/reset-password").json()["password"]
        self.assertGreaterEqual(len(new), 10)
        self.assertEqual(yaw.get("/api/auth/me").status_code, 401)  # signed out everywhere
        self.assertEqual(browser().post("/api/auth/login", json={"phone": user["phone"], "password": PASSWORD}).status_code, 401)
        self.assertEqual(browser().post("/api/auth/login", json={"phone": user["phone"], "password": new}).status_code, 200)

    def test_turning_an_account_off_and_on(self, _enqueue):
        admin, me = member("Director", admin=True)
        efua, user = member("Efua")
        off = admin.post(f"/api/admin/users/{user['id']}/active", json={"active": False})
        self.assertFalse(off.json()["is_active"])
        self.assertEqual(efua.get("/api/auth/me").status_code, 401)
        refused = browser().post("/api/auth/login", json={"phone": user["phone"], "password": PASSWORD})
        self.assertEqual(refused.status_code, 401)
        self.assertIn("turned off", refused.json()["detail"])
        admin.post(f"/api/admin/users/{user['id']}/active", json={"active": True})
        self.assertEqual(browser().post("/api/auth/login", json={"phone": user["phone"], "password": PASSWORD}).status_code, 200)
        # An admin cannot lock themselves out.
        self.assertEqual(admin.post(f"/api/admin/users/{me['id']}/active", json={"active": False}).status_code, 400)

    def test_nobody_becomes_an_admin_through_the_app(self, _enqueue):
        client = browser()
        response = client.post("/api/auth/signup", json={
            "name": "Sneaky", "phone": "0249990001", "password": PASSWORD, "code": "VBCI-DOM",
            "is_admin": True,
        })
        self.assertFalse(response.json()["is_admin"])
        self.assertFalse(accounts.get_user(response.json()["id"]).is_admin)
        self.assertEqual(client.get("/api/admin/overview").status_code, 403)


class WholeSong(unittest.TestCase):
    def test_a_typed_solfa_song_is_processed_and_stays_its_owners(self):
        ama, _ = member("Ama")
        kojo, _ = member("Kojo")
        job_id = upload(ama, "Scale.solfa").json()["job_id"]
        deadline = time.time() + 120
        while time.time() < deadline:
            job = ama.get(f"/api/jobs/{job_id}").json()
            if job["status"] in ("succeeded", "failed"):
                break
            time.sleep(0.3)
        self.assertEqual(job["status"], "succeeded", job.get("error"))
        self.assertEqual(job["omr_method"], "solfa")
        self.assertEqual(sorted(job["result"]["solfa"]), ["alto", "soprano"])
        score = job["result"]["musicxml_url"]
        self.assertEqual(ama.get(score).status_code, 200)
        self.assertEqual(kojo.get(score).status_code, 404)
        self.assertEqual(browser().get(score).status_code, 401)
        # It is still there the next time she signs in.
        self.assertEqual(ama.get("/api/jobs").json()[0]["status"], "succeeded")


class JobStoreChanges(unittest.TestCase):
    def test_simultaneous_changes_do_not_undo_each_other(self):
        from concurrent.futures import ThreadPoolExecutor

        from app.models import Job

        store = get_job_store()
        store.save(Job(id="race", filename="x.pdf"))

        def bump(_):
            store.update("race", lambda job: setattr(job, "page_count", job.page_count + 1))

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(bump, range(200)))
        self.assertEqual(store.get("race").page_count, 200)


if __name__ == "__main__":
    unittest.main()
