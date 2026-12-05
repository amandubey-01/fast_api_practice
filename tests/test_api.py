import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4


@unittest.skipUnless(
    os.environ.get("RUN_POSTGRES_TESTS") == "1"
    and os.environ.get("DATABASE", "").endswith("_test"),
    "Set RUN_POSTGRES_TESTS=1 and point DATABASE at a disposable *_test database.",
)
class TaskApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from fast_api_practice.main import app

        cls.app = app
        cls.client = cls.enterClassContext(TestClient(app))

    def register_and_login(self):
        email = f"{uuid4().hex}@example.com"
        credentials = {"name": "Example User", "email": email, "password": "test-password"}
        registration = self.client.post("/users", json=credentials)
        self.assertEqual(registration.status_code, 201, registration.text)
        self.assertEqual(set(registration.json()), {"id", "name", "email"})

        login = self.client.post(
            "/auth/login", data={"username": email.upper(), "password": "test-password"}
        )
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(login.json()["token_type"], "bearer")
        return credentials, {"Authorization": f"Bearer {login.json()['access_token']}"}

    def create_task(self, headers):
        response = self.client.post(
            "/tasks", json={"title": "Write tests", "estimated_minutes": 15}, headers=headers
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["status"], "incomplete")
        return f"/tasks/{response.json()['id']}"

    def test_authentication_and_duplicate_email(self):
        import jwt

        from fast_api_practice.config import settings

        credentials, headers = self.register_and_login()
        self.assertEqual(self.client.post("/users", json=credentials).status_code, 409)
        for email in (credentials["email"], f"{uuid4().hex}@example.com"):
            with self.subTest(email=email):
                failure = self.client.post(
                    "/auth/login", data={"username": email, "password": "incorrect"}
                )
                self.assertEqual(failure.status_code, 401)
                self.assertEqual(failure.headers["www-authenticate"], "Bearer")

        now = datetime.now(UTC)
        for claims in (
            {"sub": "1", "iat": now},
            {"sub": "1", "iat": now - timedelta(minutes=2), "exp": now - timedelta(minutes=1)},
        ):
            token = jwt.encode(
                claims, settings.secret_key.get_secret_value(), algorithm=settings.algorithm
            )
            failure = self.client.get("/tasks", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(failure.status_code, 401)
        self.assertEqual(self.client.get("/tasks").status_code, 401)
        self.assertEqual(self.client.get("/tasks", headers=headers).status_code, 200)

    def test_lifecycle_and_ownership(self):
        from sqlalchemy import update

        from fast_api_practice.database import SessionLocal
        from fast_api_practice.models import TimeLog

        _, owner = self.register_and_login()
        _, other_user = self.register_and_login()
        path = self.create_task(owner)
        task_id = int(path.rsplit("/", 1)[-1])

        self.assertEqual(self.client.get(path, headers=other_user).status_code, 404)
        self.assertEqual(self.client.post(f"{path}/start", headers=other_user).status_code, 404)
        self.assertEqual(self.client.post(f"{path}/pause", headers=owner).status_code, 409)
        start = self.client.post(f"{path}/start", headers=owner)
        self.assertEqual(start.status_code, 200, start.text)
        self.assertTrue(start.json()["is_running"])
        self.assertEqual(start.json()["status"], "in_progress")

        with SessionLocal.begin() as db:
            db.execute(
                update(TimeLog)
                .where(TimeLog.task_id == task_id)
                .values(started_at=datetime.now(UTC) - timedelta(minutes=2))
            )
        running = self.client.get(path, headers=owner)
        self.assertGreaterEqual(running.json()["total_minutes_worked"], 2)
        paused = self.client.post(f"{path}/pause", headers=owner)
        self.assertEqual(paused.status_code, 200, paused.text)
        self.assertFalse(paused.json()["is_running"])
        self.assertEqual(paused.json()["status"], "in_progress")

        listed = self.client.get("/tasks", params={"status": "in_progress"}, headers=owner)
        self.assertEqual([task["id"] for task in listed.json()], [task_id])
        self.assertEqual(self.client.post(f"{path}/start", headers=owner).status_code, 200)
        completed = self.client.post(f"{path}/complete", headers=owner)
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertFalse(completed.json()["is_running"])
        self.assertEqual(completed.json()["status"], "completed")
        self.assertIsNotNone(completed.json()["completed_at"])
        repeat = self.client.post(f"{path}/complete", headers=owner)
        self.assertEqual(repeat.status_code, 409)
        self.assertEqual(repeat.json(), {"detail": "Task is already completed"})
        self.assertEqual(
            self.client.patch(path, json={"estimated_minutes": 30}, headers=owner).status_code,
            409,
        )

        reopened = self.client.post(f"{path}/reopen", headers=owner)
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.assertEqual(reopened.json()["status"], "in_progress")
        self.assertIsNone(reopened.json()["completed_at"])
        updated = self.client.patch(path, json={"estimated_minutes": 30}, headers=owner)
        self.assertEqual(updated.json()["estimated_minutes"], 30)
        deleted = self.client.delete(path, headers=owner)
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual(self.client.get(path, headers=owner).status_code, 404)

    def test_concurrent_starts(self):
        from fastapi.testclient import TestClient

        _, headers = self.register_and_login()
        path = self.create_task(headers)
        barrier = Barrier(2, timeout=10)

        def start():
            with TestClient(self.app) as client:
                barrier.wait()
                return client.post(f"{path}/start", headers=headers)

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(start)
            second = executor.submit(start)
            responses = [first.result(), second.result()]
        self.assertCountEqual([response.status_code for response in responses], [200, 409])
        conflict = next(response for response in responses if response.status_code == 409)
        self.assertEqual(conflict.json(), {"detail": "A work session is already running"})
