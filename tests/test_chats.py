"""
Chat-history API test suite (v4.0.0 — Phase 1).

Covers /api/chats/*:
    - GET    /api/chats              list, group, search, pagination
    - POST   /api/chats              create
    - GET    /api/chats/<id>         fetch one + messages
    - PUT    /api/chats/<id>         rename, pin, archive
    - DELETE /api/chats/<id>         delete (also wipes messages)
    - POST   /api/chats/<id>/messages append
    - POST   /api/chats/messages/<id>/feedback

Plus unit tests for the grouping helper.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone, timedelta


# ===========================================================================
# Helpers
# ===========================================================================
def _register(client, email=None, password="P@ssword123!"):
    email = email or f"chat{int(time.time() * 1000)}@nflx.test"
    r = client.post("/auth/register", json={
        "email": email, "password": password, "display_name": "Chat Tester",
    })
    return email, r.get_json()


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ===========================================================================
class TestChatsCRUD:
    def test_list_empty(self, client):
        _, u = _register(client)
        r = client.get("/api/chats", headers=_auth(u["access_token"]))
        assert r.status_code == 200
        body = r.get_json()
        assert body["count"] == 0
        assert body["sessions"] == []

    def test_create_and_get(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])

        r = client.post("/api/chats", headers=H, json={
            "title": "Korean drama picks",
            "preview": "Recommend Korean dramas",
        })
        assert r.status_code == 201
        new_id = r.get_json()["id"]
        assert new_id > 0

        r = client.get(f"/api/chats/{new_id}", headers=H)
        assert r.status_code == 200
        body = r.get_json()
        assert body["session"]["title"] == "Korean drama picks"
        assert body["session"]["preview"] == "Recommend Korean dramas"
        assert body["messages"] == []
        assert body["message_count"] == 0

    def test_append_message_increments_counter(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        cid = client.post("/api/chats", headers=H, json={"title": "My chat"}).get_json()["id"]

        r = client.post(f"/api/chats/{cid}/messages", headers=H, json={
            "role": "user", "content": "Recommend Korean dramas",
        })
        assert r.status_code == 201
        assert r.get_json()["message_count"] == 1

        r = client.post(f"/api/chats/{cid}/messages", headers=H, json={
            "role": "bot", "content": "**Persona** (2019)",
            "sources": [{"title": "Persona", "year": 2019}],
        })
        assert r.status_code == 201
        assert r.get_json()["message_count"] == 2

        r = client.get(f"/api/chats/{cid}", headers=H)
        msgs = r.get_json()["messages"]
        assert len(msgs) == 2
        assert msgs[0]["role"] == "user"
        assert msgs[1]["role"] == "bot"
        assert msgs[1]["sources"][0]["title"] == "Persona"

    def test_rename_and_pin(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        cid = client.post("/api/chats", headers=H, json={"title": "T1"}).get_json()["id"]

        r = client.put(f"/api/chats/{cid}", headers=H, json={"title": "My favourites"})
        assert r.status_code == 200
        assert r.get_json()["session"]["title"] == "My favourites"

        r = client.put(f"/api/chats/{cid}", headers=H, json={"pinned": True})
        assert r.get_json()["session"]["pinned"] is True

    def test_delete_wipes_messages(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        cid = client.post("/api/chats", headers=H, json={"title": "T"}).get_json()["id"]
        client.post(f"/api/chats/{cid}/messages", headers=H,
                    json={"role": "user", "content": "hi"})
        r = client.delete(f"/api/chats/{cid}", headers=H)
        assert r.status_code == 200
        assert r.get_json()["deleted"] is True
        # Verify it's gone.
        r = client.get(f"/api/chats/{cid}", headers=H)
        assert r.status_code == 404

    def test_cross_user_isolation(self, client):
        """User A cannot see / edit / delete user B's chats."""
        _, uA = _register(client)
        _, uB = _register(client)
        HA = _auth(uA["access_token"])
        HB = _auth(uB["access_token"])
        cid = client.post("/api/chats", headers=HA, json={"title": "Private"}).get_json()["id"]

        # B can't see A's chat.
        r = client.get(f"/api/chats/{cid}", headers=HB)
        assert r.status_code == 404
        # B can't delete A's chat.
        r = client.delete(f"/api/chats/{cid}", headers=HB)
        assert r.status_code == 404
        # B can't post messages to A's chat.
        r = client.post(f"/api/chats/{cid}/messages", headers=HB,
                        json={"role": "user", "content": "hack"})
        assert r.status_code == 404


class TestChatsList:
    def test_list_returns_grouped_payload(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        # Create two chats.
        client.post("/api/chats", headers=H, json={"title": "Old chat"})
        client.post("/api/chats", headers=H, json={"title": "New chat"})

        r = client.get("/api/chats?group=1", headers=H)
        assert r.status_code == 200
        body = r.get_json()
        assert "groups" in body
        # All chats created today should be in "Today".
        assert "Today" in body["groups"]
        assert len(body["groups"]["Today"]) >= 2

    def test_search_by_title(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        client.post("/api/chats", headers=H, json={"title": "Best Korean dramas"})
        client.post("/api/chats", headers=H, json={"title": "Indian TV picks"})

        r = client.get("/api/chats?q=korean", headers=H)
        assert r.status_code == 200
        sessions = r.get_json()["sessions"]
        titles = [s["title"] for s in sessions]
        assert "Best Korean dramas" in titles
        assert "Indian TV picks" not in titles

    def test_pagination(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        for i in range(5):
            client.post("/api/chats", headers=H, json={"title": f"Chat {i}"})
        r = client.get("/api/chats?limit=2&offset=0", headers=H)
        assert r.get_json()["count"] == 2
        r = client.get("/api/chats?limit=2&offset=4", headers=H)
        assert r.get_json()["count"] == 1


class TestChatFeedback:
    def test_like_bot_message(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        cid = client.post("/api/chats", headers=H, json={"title": "T"}).get_json()["id"]
        client.post(f"/api/chats/{cid}/messages", headers=H,
                    json={"role": "bot", "content": "Try Persona"})
        # Fetch messages to find the bot message id.
        msgs = client.get(f"/api/chats/{cid}", headers=H).get_json()["messages"]
        bot_msg = next(m for m in msgs if m["role"] == "bot")

        r = client.post(f"/api/chats/messages/{bot_msg['id']}/feedback",
                        headers=H, json={"feedback": "like"})
        assert r.status_code == 200
        assert r.get_json()["updated"] is True

    def test_invalid_feedback(self, client):
        _, u = _register(client)
        H = _auth(u["access_token"])
        r = client.post("/api/chats/messages/9999/feedback",
                        headers=H, json={"feedback": "love"})
        assert r.status_code == 400


class TestChatsAuth:
    def test_list_requires_token(self, client):
        r = client.get("/api/chats")
        assert r.status_code == 401

    def test_create_requires_token(self, client):
        r = client.post("/api/chats", json={"title": "x"})
        assert r.status_code == 401


# ===========================================================================
# Unit tests for the grouping helper
# ===========================================================================
class TestGroupByRecency:
    def test_groups_today_yesterday_week_older(self):
        from database.chat_sessions import group_by_recency
        now = datetime.now(timezone.utc)
        sessions = [
            {"id": 1, "title": "Pinned one", "pinned": True,
             "updated_at": (now - timedelta(days=10)).isoformat()},
            {"id": 2, "title": "Today", "pinned": False,
             "updated_at": (now - timedelta(hours=1)).isoformat()},
            {"id": 3, "title": "Yesterday", "pinned": False,
             "updated_at": (now - timedelta(days=1, hours=1)).isoformat()},
            {"id": 4, "title": "This week", "pinned": False,
             "updated_at": (now - timedelta(days=3)).isoformat()},
            {"id": 5, "title": "Old", "pinned": False,
             "updated_at": (now - timedelta(days=30)).isoformat()},
        ]
        groups = group_by_recency(sessions)
        assert [s["id"] for s in groups["Pinned"]] == [1]
        assert [s["id"] for s in groups["Today"]] == [2]
        assert [s["id"] for s in groups["Yesterday"]] == [3]
        assert [s["id"] for s in groups["Previous 7 days"]] == [4]
        assert [s["id"] for s in groups["Older"]] == [5]

    def test_empty_input(self):
        from database.chat_sessions import group_by_recency
        groups = group_by_recency([])
        for v in groups.values():
            assert v == []

    def test_malformed_dates_fall_to_older(self):
        from database.chat_sessions import group_by_recency
        groups = group_by_recency([
            {"id": 1, "title": "bad-date", "pinned": False, "updated_at": "not-a-date"},
        ])
        assert len(groups["Older"]) == 1
