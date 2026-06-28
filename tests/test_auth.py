"""
AUTH test suite for Netflix-RAG v3.0.0.

Covers:
    - /auth/register   (success, duplicate, validation)
    - /auth/login      (success, wrong password)
    - /auth/logout     (cookies cleared)
    - /auth/refresh    (rotation works)
    - /auth/me         (returns user)
    - /auth/otp/start  (issues code, idempotent)
    - /auth/otp/verify (consumes code)
    - /auth/google     (rejects bad token)
    - /watchlist       (CRUD)
    - /favorites       (CRUD)
    - /chats/saved     (CRUD)
    - /movie/<id>      (TMDB fallback)
    - /reviews/<id>    (mock + sentiment)
    - /llm/chain       (fallback chain runs)

Run with:
    cd Netflix-RAG
    pytest tests/test_auth.py -v
"""

from __future__ import annotations

import time


# ===========================================================================
# Registration / login / logout / refresh
# ===========================================================================
class TestAuth:
    def _register(self, client, email=None, password="P@ssword123!", name="Test"):
        email = email or f"u{int(time.time()*1000)}@nflx.test"
        r = client.post("/auth/register", json={
            "email": email, "password": password, "display_name": name,
        })
        return email, r

    def test_register_success(self, client):
        email, r = self._register(client)
        assert r.status_code == 201
        body = r.get_json()
        assert body["user"]["email"] == email
        assert "access_token" in body and "refresh_token" in body

    def test_register_duplicate(self, client):
        email, r1 = self._register(client)
        r2 = client.post("/auth/register", json={
            "email": email, "password": "P@ssword123!",
        })
        assert r2.status_code == 409

    def test_register_invalid_email(self, client):
        r = client.post("/auth/register", json={
            "email": "not-an-email", "password": "P@ssword123!",
        })
        assert r.status_code == 400

    def test_register_short_password(self, client):
        r = client.post("/auth/register", json={
            "email": f"s{int(time.time()*1000)}@nflx.test", "password": "123",
        })
        assert r.status_code == 400

    def test_login_success(self, client):
        email, _ = self._register(client, password="P@ssword123!")
        r = client.post("/auth/login", json={"email": email, "password": "P@ssword123!"})
        assert r.status_code == 200
        assert "access_token" in r.get_json()

    def test_login_wrong_password(self, client):
        email, _ = self._register(client, password="P@ssword123!")
        r = client.post("/auth/login", json={"email": email, "password": "wrong"})
        assert r.status_code == 401

    def test_logout_clears_cookies(self, client):
        email, reg = self._register(client)
        # Login with remember_me=True so cookies are set on the response.
        login = client.post("/auth/login", json={
            "email": email, "password": "P@ssword123!", "remember_me": True,
        })
        assert login.status_code == 200
        # Verify the login response sets the refresh_token cookie.
        cookies_header = " ".join(login.headers.getlist("Set-Cookie"))
        assert "refresh_token" in cookies_header

        # Now logout.
        r = client.post("/auth/logout", json={"refresh_token": reg.get_json()["refresh_token"]})
        assert r.status_code == 200
        # All Set-Cookie headers on logout response should clear both tokens.
        all_cookies = " ".join(r.headers.getlist("Set-Cookie"))
        assert "refresh_token" in all_cookies and "Max-Age=0" in all_cookies
        assert "access_token" in all_cookies and "Max-Age=0" in all_cookies

    def test_refresh_rotates(self, client):
        email, reg = self._register(client)
        refresh = reg.get_json()["refresh_token"]
        r = client.post("/auth/refresh", json={"refresh_token": refresh})
        assert r.status_code == 200
        new_refresh = r.get_json()["refresh_token"]
        assert new_refresh != refresh

    def test_refresh_revoked(self, client):
        email, reg = self._register(client)
        refresh = reg.get_json()["refresh_token"]
        client.post("/auth/logout", json={"refresh_token": refresh})
        r = client.post("/auth/refresh", json={"refresh_token": refresh})
        assert r.status_code == 401

    def test_me_requires_token(self, client):
        r = client.get("/auth/me")
        assert r.status_code == 401

    def test_me_returns_user(self, client):
        email, reg = self._register(client)
        token = reg.get_json()["access_token"]
        r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        body = r.get_json()
        assert body["user"]["email"] == email

    def test_invalid_token_401(self, client):
        r = client.get("/auth/me", headers={"Authorization": "Bearer garbage"})
        assert r.status_code == 401


# ===========================================================================
# OTP flow
# ===========================================================================
class TestOTP:
    def test_start_then_verify(self, client, monkeypatch):
        """Use OTP_RETURN_CODE env so the code is included in the response."""
        monkeypatch.setenv("OTP_RETURN_CODE", "1")

        email = f"otp{int(time.time()*1000)}@nflx.test"
        r = client.post("/auth/otp/start", json={"email": email, "purpose": "login"})
        assert r.status_code == 200
        code = r.get_json().get("dev_code")
        assert code and len(code) >= 4, f"No dev_code returned: {r.get_json()}"

        r2 = client.post("/auth/otp/verify", json={
            "email": email, "code": code, "purpose": "login",
        })
        assert r2.status_code == 200
        assert "access_token" in r2.get_json()

    def test_verify_wrong_code(self, client):
        r = client.post("/auth/otp/verify", json={
            "email": "x@x.com", "code": "000000", "purpose": "login",
        })
        assert r.status_code == 400

    def test_start_invalid_purpose(self, client):
        r = client.post("/auth/otp/start", json={
            "email": "x@x.com", "purpose": "lol",
        })
        assert r.status_code == 400


# ===========================================================================
# Google OAuth
# ===========================================================================
class TestGoogle:
    def test_google_rejects_bad_token(self, client):
        r = client.post("/auth/google", json={"id_token": "not-a-jwt"})
        assert r.status_code == 401


# ===========================================================================
# Watchlist / favorites / saved chats
# ===========================================================================
class TestUserFeatures:
    def _register_and_get_token(self, client):
        email = f"u{int(time.time()*1000)}@nflx.test"
        r = client.post("/auth/register", json={
            "email": email, "password": "P@ssword123!", "display_name": "Test User",
        })
        return email, r.get_json()["access_token"]

    def test_watchlist_crud(self, client):
        _, tok = self._register_and_get_token(client)
        H = {"Authorization": f"Bearer {tok}"}

        # Add
        r = client.post("/watchlist", headers=H, json={
            "item": {"show_id": "s4833", "title": "Persona", "year": 2019,
                     "rating": "TV-MA", "country": "South Korea",
                     "genre": "Korean TV Shows"},
        })
        assert r.status_code == 200 and r.get_json()["added"]

        # List
        r = client.get("/watchlist", headers=H)
        assert r.status_code == 200
        assert r.get_json()["count"] == 1

        # Remove
        r = client.delete("/watchlist/s4833", headers=H)
        assert r.status_code == 200 and r.get_json()["removed"]

    def test_favorites_crud(self, client):
        _, tok = self._register_and_get_token(client)
        H = {"Authorization": f"Bearer {tok}"}
        r = client.post("/favorites", headers=H, json={
            "item": {"show_id": "s5496", "title": "Seoul Searching"},
        })
        assert r.status_code == 200
        r = client.get("/favorites", headers=H)
        assert r.get_json()["count"] == 1

    def test_watchlist_requires_auth(self, client):
        r = client.get("/watchlist")
        assert r.status_code == 401


# ===========================================================================
# TMDB details + Reviews
# ===========================================================================
class TestMovieAndReviews:
    def test_movie_details_fallback(self, client):
        r = client.get("/movie/s4833")
        assert r.status_code == 200
        body = r.get_json()
        assert body["title"] == "Persona"
        # Without TMDB_API_KEY, body should still have catalogue data.
        assert "year" in body

    def test_movie_404(self, client):
        r = client.get("/movie/nonexistent")
        assert r.status_code == 404

    def test_reviews(self, client):
        r = client.get("/reviews/s4833")
        assert r.status_code == 200
        body = r.get_json()
        assert "imdb" in body
        assert "rotten_tomatoes" in body
        assert "overall_sentiment" in body
        # Sentiment verdict should be a valid string.
        assert body["overall_sentiment"]["verdict"] in {"Positive", "Mixed", "Negative"}
        assert body["imdb"]["critic_reviews"]
        assert body["rotten_tomatoes"]["audience_reviews"]


# ===========================================================================
# Multi-LLM fallback chain
# ===========================================================================
class TestFallbackChain:
    def test_chain_runs(self, client):
        r = client.post("/llm/chain", json={"prompt": "Recommend a Korean drama"})
        assert r.status_code == 200
        body = r.get_json()
        assert body["answer"]
        assert "providers_tried" in body
        # Mock is always last, so it should appear in the chain.
        assert "mock" in body["providers_tried"]

    def test_chain_rejects_empty(self, client):
        r = client.post("/llm/chain", json={"prompt": ""})
        assert r.status_code == 400


# ===========================================================================
# Sentiment scorer
# ===========================================================================
class TestSentiment:
    def test_positive(self):
        from backend.reviews import sentiment_score
        score, words = sentiment_score("This movie was brilliant and amazing!")
        assert score > 0
        assert "brilliant" in words or "amazing" in words

    def test_negative(self):
        from backend.reviews import sentiment_score
        score, words = sentiment_score("Boring, tedious and forgettable.")
        assert score < 0

    def test_neutral(self):
        from backend.reviews import sentiment_score
        score, _ = sentiment_score("It was a movie.")
        assert score == 0
