import os
import tempfile

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-123"
os.environ["COOKIE_SECURE"] = "false"
os.environ["DAILY_MESSAGE_LIMIT"] = "5"

from fastapi.testclient import TestClient

from app import gemini, main
from app.db import Base, engine

USER = {"name": "Asha", "email": "asha@example.com", "password": "password123"}


def test_full_flow(monkeypatch):
    Base.metadata.drop_all(engine)  # TEST_DATABASE_URL must be a throwaway database
    seen = []
    monkeypatch.setattr(gemini, "generate_reply", lambda h: seen.append(h) or "Hello 👋")
    with TestClient(main.app) as c, TestClient(main.app) as other:
        assert c.get("/api/me").status_code == 401
        assert c.get("/api/conversations").status_code == 401
        assert c.post("/api/signup", json={**USER, "password": "short"}).status_code == 422
        assert c.post("/api/signup", json=USER).status_code == 201
        assert c.post("/api/signup", json=USER).status_code == 409
        assert c.get("/api/me").json()["name"] == "Asha"
        assert c.get("/api/conversations").json() == []

        # Chat 1: a new chat is created on the first message, titled from it
        r1 = c.post("/api/chat", json={"message": "  Plan   my   trip  "}).json()
        a = r1["conversation_id"]
        assert r1["reply"] == "Hello 👋" and r1["title"] == "Plan my trip"
        c.post("/api/chat", json={"message": "Add hotels", "conversation_id": a})
        assert [r for r, _ in seen[-1]] == ["user", "model", "user"]

        # Chat 2 starts with empty history, so chats do not leak into each other
        b = c.post("/api/chat", json={"message": "x" * 60}).json()
        assert [r for r, _ in seen[-1]] == ["user"]
        assert b["title"] == "x" * 40 + "…"

        listed = c.get("/api/conversations").json()
        assert [x["id"] for x in listed] == [b["conversation_id"], a]  # newest activity first
        c.post("/api/chat", json={"message": "again", "conversation_id": a})
        assert c.get("/api/conversations").json()[0]["id"] == a  # bumped to the top
        assert len(c.get(f"/api/conversations/{a}/messages").json()) == 6

        # Another user cannot see, write to or delete these chats
        other.post("/api/signup", json={**USER, "email": "b@example.com"})
        assert other.get("/api/conversations").json() == []
        assert other.get(f"/api/conversations/{a}/messages").status_code == 404
        assert other.post("/api/chat", json={"message": "hi", "conversation_id": a}).status_code == 404
        assert other.delete(f"/api/conversations/{a}").status_code == 404
        assert c.post("/api/chat", json={"message": "hi", "conversation_id": 99999}).status_code == 404

        # Gemini failure: 502, no details leaked, no empty chat left behind
        def boom(_):
            raise RuntimeError("secret detail")

        monkeypatch.setattr(gemini, "generate_reply", boom)
        before = len(c.get("/api/conversations").json())
        failed = c.post("/api/chat", json={"message": "x"})
        assert failed.status_code == 502 and "secret" not in failed.text
        assert len(c.get("/api/conversations").json()) == before

        # Deleting a chat removes it; the daily limit survives deletion
        assert c.delete(f"/api/conversations/{a}").status_code == 204
        assert c.get(f"/api/conversations/{a}/messages").status_code == 404
        assert c.delete(f"/api/conversations/{b['conversation_id']}").status_code == 204
        assert c.get("/api/conversations").json() == []
        assert c.post("/api/chat", json={"message": "x"}).status_code == 429

        c.post("/api/logout")
        assert c.get("/api/me").status_code == 401
        bad = {"email": USER["email"], "password": "wrong"}
        assert [c.post("/api/login", json=bad).status_code for _ in range(6)] == [401] * 5 + [429]
