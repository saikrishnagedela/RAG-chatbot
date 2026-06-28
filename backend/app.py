"""
PHASE 11 + UPGRADE: FLASK BACKEND
===================================
Endpoints:

    GET  /                       - Chatbot UI (NetflixGPT)
    GET  /dashboard              - Dashboard UI (Phase-7 upgrade)

    GET  /health                 - Health check
    GET  /stats                  - Catalogue stats for the dashboard
    POST /chat                   - RAG-powered question answering
    POST /chat/stream            - Server-Sent Events streaming answer
    POST /search                 - Raw retrieval (no LLM)
    GET  /recommendations        - Curated recommendations (carousel)

    -- User data --
    GET  /history                - Chat history for current session
    POST /save                   - Save a recommendation
    GET  /saved                  - List saved recommendations
    DELETE /saved/<show_id>      - Un-save a recommendation
    DELETE /chat                 - Clear chat history (db + memory)
    POST /feedback               - Like / dislike a bot message
    GET  /analytics              - Aggregate activity counts
    POST /analytics/event        - Log a custom frontend event

POST /chat
----------
Request  : { "question": "...", "top_k": 5, "session_id": "..." }
Response : {
  "answer":       "...",
  "sources":      [{title, year, rating, country, genre, ...}, ...],
  "num_retrieved": int,
  "session_id":   "..."
}
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import (
    Flask, Response, g, jsonify, request, send_from_directory, stream_with_context,
)
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import HTTPException

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.rag import answer_question                # noqa: E402
from backend.search import get_retriever, retrieve    # noqa: E402
from backend.llm import get_llm, stream_answer         # noqa: E402
from backend.cache import init_cache, get_retriever_cache  # noqa: E402
from backend.memory import get_memory, clear_memory, active_session_count  # noqa: E402
from backend.streaming import sse_format, make_stream_response        # noqa: E402
from backend.security import (                                          # noqa: E402
    sanitise_question, sanitise_markdown_output,
    apply_security_headers, with_request_context,
    require_json, get_request_id,
)
from backend.logging_config import configure_logging, log_request, Timer  # noqa: E402
import database.user_tables as user_db                 # noqa: E402
import database.auth_tables as auth_db                 # noqa: E402
import database.chat_sessions as chat_db               # noqa: E402
from backend.auth import (                              # noqa: E402
    hash_password, verify_password,
    issue_tokens, decode_token,
    set_auth_cookies, clear_auth_cookies,
    require_auth, require_role,
    start_otp, verify_otp,
    verify_google_id_token,
    _is_email, _password_ok,
)
from backend.fallback_chain import build_fallback_chain  # noqa: E402
from backend.reviews import generate_reviews, fetch_omdb_ratings  # noqa: E402
from backend.recommendations import (                   # noqa: E402
    content_based, collaborative_for_user, hybrid,
)
from backend.email_service import send_otp_email, send_welcome_email  # noqa: E402


# ---------------------------------------------------------------------------
# Logging — structured JSON in prod, pretty text in dev.
# ---------------------------------------------------------------------------
configure_logging(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("netflix-rag")


# ---------------------------------------------------------------------------
# Validation helpers (now delegated to backend.security)
# ---------------------------------------------------------------------------
MAX_QUESTION_LEN = int(os.getenv("MAX_QUESTION_LEN", "500"))
MAX_TOP_K = int(os.getenv("MAX_TOP_K", "20"))
MAX_REQUEST_BYTES = int(os.getenv("MAX_REQUEST_BYTES", str(1 * 1024 * 1024)))  # 1 MB


def _validate_question(raw: str) -> Optional[str]:
    """Return an error message if invalid; None if OK."""
    cleaned, err = sanitise_question(raw, max_len=MAX_QUESTION_LEN)
    return err


def _session_id(req) -> str:
    """Return the session id from header, body, or generate a new one."""
    sid = (
        req.headers.get("X-Session-Id")
        or (req.get_json(silent=True) or {}).get("session_id")
        or req.cookies.get("session_id")
    )
    if not sid:
        sid = "anon-" + uuid.uuid4().hex[:8]
    return sid


# ---------------------------------------------------------------------------
# NEW: small helpers used by the share / poster / export endpoints
# ---------------------------------------------------------------------------
def _safe_int(v) -> Optional[int]:
    try:
        return int(v)
    except Exception:  # noqa: BLE001
        return None


def _gradient_for(seed: str) -> str:
    """Pick a deterministic gradient based on the show_id hash."""
    gradients = [
        ("#e50914", "#7c1b22"),
        ("#3b82f6", "#1e40af"),
        ("#22c55e", "#166534"),
        ("#a855f7", "#6b21a8"),
        ("#f97316", "#9a3412"),
        ("#06b6d4", "#155e75"),
        ("#ec4899", "#9d174d"),
        ("#f5c518", "#92760d"),
    ]
    idx = sum(ord(c) for c in (seed or "?")) % len(gradients)
    return f"linear-gradient(135deg, {gradients[idx][0]}, {gradients[idx][1]})"


def _placeholder_poster(show_id: str, letter: str, gradient: str = None) -> Response:
    """Return a JSON response describing the deterministic poster fallback."""
    return jsonify({
        "source":    "placeholder",
        "url":       None,
        "letter":    (letter or "N").upper()[:1],
        "gradient":  gradient or _gradient_for(show_id),
        "show_id":   show_id,
    })


def _render_markdown(history: List[Dict[str, Any]], title: str) -> str:
    """Render a chat transcript as Markdown."""
    lines = [f"# {title}", "", f"_Exported on {time.strftime('%Y-%m-%d %H:%M:%S')}_", ""]
    for m in history:
        role = "You" if m.get("role") == "user" else "NetflixGPT"
        ts = m.get("created_at") or ""
        body = (m.get("content") or "").strip()
        lines.append(f"### {role} _{ts}_")
        lines.append("")
        lines.append(body)
        lines.append("")
    return "\n".join(lines)


def _render_html(history: List[Dict[str, Any]], title: str) -> str:
    """Render a chat transcript as a print-friendly HTML page."""
    rows = []
    for m in history:
        role = m.get("role", "bot")
        cls = "user" if role == "user" else "bot"
        body = (m.get("content") or "")
        body = body.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        body = body.replace("\n", "<br/>")
        ts = m.get("created_at") or ""
        rows.append(
            f'<div class="msg {cls}"><div class="role">{("You" if cls == "user" else "NetflixGPT")}</div>'
            f'<div class="body">{body}</div><div class="ts">{ts}</div></div>'
        )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif;
          background: #0b0b13; color: #e9e9ee; padding: 32px; max-width: 760px;
          margin: 0 auto; line-height: 1.55; }}
  h1 {{ color: #e50914; }}
  .msg {{ background: #16161f; border: 1px solid #25252f; border-radius: 12px;
          padding: 14px 18px; margin: 14px 0; }}
  .msg.user {{ background: #1f0e10; border-color: #5a1a1f; }}
  .role {{ font-weight: 700; color: #ff3d47; }}
  .msg.user .role {{ color: #e50914; }}
  .ts {{ color: #8a8aa0; font-size: 11px; margin-top: 6px; }}
  @media print {{
    body {{ background: #fff !important; color: #111 !important; }}
    .msg {{ background: #f7f7f9 !important; border-color: #ddd !important;
            color: #111 !important; page-break-inside: avoid; }}
    .role {{ color: #b20710 !important; }}
    .ts {{ color: #777 !important; }}
  }}
</style></head><body>
<h1>{title}</h1>
<p style="color:#8a8aa0">Exported on {time.strftime('%Y-%m-%d %H:%M:%S')}</p>
{''.join(rows)}
<script>window.addEventListener('load', () => setTimeout(() => window.print(), 350));</script>
</body></html>"""

# ---------------------------------------------------------------------------
# Catalogue stats (for /dashboard)
# ---------------------------------------------------------------------------
def _load_catalogue_df():
    """Load the cleaned catalogue as a DataFrame (cached)."""
    cache_ns = "__catalogue_df__"
    if not hasattr(_load_catalogue_df, cache_ns):
        from database.db_manager import DATA_DIR
        csv = DATA_DIR / "netflix_cleaned.csv"
        if csv.exists():
            df = __import__("pandas").read_csv(csv)
            df["country"] = df["country"].fillna("Unknown")
            df["rating"]  = df["rating"].fillna("Not Rated")
            df["listed_in"] = df["listed_in"].fillna("")
            setattr(_load_catalogue_df, cache_ns, df)
        else:
            setattr(_load_catalogue_df, cache_ns, None)
    return getattr(_load_catalogue_df, cache_ns)


def _catalogue_stats() -> Dict[str, Any]:
    df = _load_catalogue_df()
    if df is None or df.empty:
        return {"error": "Catalogue not loaded"}
    movies = int((df["type"] == "Movie").sum())
    shows  = int((df["type"] == "TV Show").sum())

    # Top genres (split multi-genre rows)
    genres = (
        df.assign(g=df["listed_in"].str.split(", "))
          .explode("g")
          ["g"].value_counts().head(10).to_dict()
    )

    # Top countries (same split trick)
    countries = (
        df.assign(c=df["country"].astype(str).str.split(", "))
          .explode("c")
          ["c"].value_counts().head(10).to_dict()
    )

    # Releases per year (post-2000 to keep payload small)
    yearly = (
        df[df["release_year"].between(2000, 2025)]
          ["release_year"].value_counts().sort_index().to_dict()
    )
    yearly = {str(int(k)): int(v) for k, v in yearly.items()}

    # Ratings distribution
    ratings = df["rating"].value_counts().to_dict()
    ratings = {str(k): int(v) for k, v in ratings.items()}

    return {
        "total_titles":       int(len(df)),
        "movie_count":        movies,
        "tvshow_count":       shows,
        "top_genres":         genres,
        "top_countries":      countries,
        "yearly_additions":   yearly,
        "ratings_distribution": ratings,
    }


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------
def create_app() -> Flask:
    app = Flask(
        __name__,
        static_folder=str(ROOT / "frontend"),
        static_url_path="/static",
    )
    app.config["JSON_SORT_KEYS"] = False
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES     # rejects huge payloads

    # ---- CORS ----
    cors_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

    CORS(
    app,
    resources={
        r"/*": {
            "origins": cors_origins
        }
    },
    supports_credentials=True
)
    # ---- Rate limiting (Priority 9) ----
    limiter = Limiter(
        get_remote_address,
        app=app,
        default_limits=[os.getenv("RATE_LIMIT_DEFAULT", "60 per minute")],
        storage_uri=os.getenv("RATE_LIMIT_STORAGE_URI", "memory://"),
    )

    # ---- Response cache (now supports Redis) ----
    init_cache(app)

    # ===================================================================
    # v3.0.0 — Security & observability middleware
    # ===================================================================

    @app.before_request
    def _before():
        """Per-request setup: request id, size check, method allow-list."""
        get_request_id()
        # Quick size guard (Flask's MAX_CONTENT_LENGTH handles huge uploads,
        # but we also log a warning so it's visible).
        cl = request.content_length or 0
        if cl > MAX_REQUEST_BYTES:
            log.warning("Rejecting %s %s — payload %d > %d bytes",
                        request.method, request.path, cl, MAX_REQUEST_BYTES)
            return jsonify({"error": "Payload too large",
                            "max_bytes": MAX_REQUEST_BYTES}), 413

    @app.after_request
    def _after(response: Response) -> Response:
        """Security headers + access log + request id echo."""
        # Inject request id for client-side tracing.
        rid = getattr(g, "request_id", None) if 'g' in dir() else None  # type: ignore
        try:
            from flask import g as _g
            rid = getattr(_g, "request_id", None)
        except Exception:
            rid = None
        if rid:
            response.headers.setdefault("X-Request-Id", rid)
        # Apply CSP, X-Frame-Options, etc.
        apply_security_headers(response)
        # Access log with duration.
        try:
            started = getattr(g, "request_started_at", time.time()) if 'g' in dir() else time.time()
        except Exception:
            started = time.time()
        duration_ms = (time.time() - started) * 1000.0
        log_request(
            request.method, request.path, response.status_code,
            duration_ms,
            request_id=rid,
            remote=request.remote_addr,
        )
        return response

    @app.errorhandler(413)
    def _too_large(_):
        return jsonify({"error": "Payload too large",
                        "max_bytes": MAX_REQUEST_BYTES}), 413

    @app.errorhandler(415)
    def _bad_media(_):
        return jsonify({"error": "Unsupported Media Type — use application/json"}), 415

    # ---- Eager warm-up so first request is fast ----
    log.info("Warming up retriever + LLM...")
    _ = get_retriever()
    _ = get_llm()
    _ = user_db.get_engine()      # ensure tables exist
    try:
        auth_db.ensure_auth_tables(user_db.get_engine())
        log.info("Auth tables ensured (users, sessions, otp_codes, watchlist, favorites, saved_chats, oauth_accounts)")
    except Exception as exc:  # noqa: BLE001
        log.warning("ensure_auth_tables failed: %s", exc)
    try:
        chat_db.ensure_chat_sessions_tables(user_db.get_engine())
        log.info("Chat sessions tables ensured (chat_sessions, chat_messages)")
    except Exception as exc:  # noqa: BLE001
        log.warning("ensure_chat_sessions_tables failed: %s", exc)
    log.info("Ready.")

    # ===================================================================
    # Frontend
    # ===================================================================
    @app.route("/", methods=["GET"])
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.route("/dashboard", methods=["GET"])
    def dashboard():
        return send_from_directory(app.static_folder, "dashboard.html")

    # ===================================================================
    # Health & meta
    # ===================================================================
    @app.route("/health", methods=["GET"])
    def health():
        from backend.cache import _redis_host
        return jsonify({
            "status":           "ok",
            "service":          "netflix-rag",
            "version":          "3.0.0",
            "llm_provider":     get_llm().name,
            "active_sessions":  active_session_count(),
            "retriever_cache":  get_retriever_cache().stats(),
            "redis_configured": bool(os.getenv("REDIS_URL", "").strip()),
            "redis_url":        os.getenv("REDIS_URL", "").strip() or None,
            "log_format":       os.getenv("LOG_FORMAT", "text"),
        })

    @app.route("/stats", methods=["GET"])
    @limiter.limit("120 per minute")
    def stats():
        s = _catalogue_stats()
        # Also pull live analytics from the DB.
        try:
            s["analytics"] = user_db.fetch_analytics_summary(user_db.get_engine())
        except Exception as exc:  # noqa: BLE001
            log.warning(f"analytics summary failed: {exc}")
            s["analytics"] = {}
        return jsonify(s)

    # ===================================================================
    # Core RAG
    # ===================================================================
    @app.route("/chat", methods=["POST"])
    @limiter.limit("30 per minute")
    def chat():
        payload = request.get_json(silent=True) or {}
        question = payload.get("question", "")
        err = _validate_question(question)
        if err:
            return jsonify({"error": err,
                            "example": {"question": "Recommend Indian TV shows."}}), 400

        top_k = int(payload.get("top_k", 5))
        top_k = max(1, min(top_k, MAX_TOP_K))
        sid = _session_id(request)

        log.info(f"[chat] sid={sid} q={question!r} k={top_k}")
        t0 = time.time()
        try:
            result = answer_question(question=question, top_k=top_k, session_id=sid)
        except Exception as exc:  # noqa: BLE001
            log.exception("RAG pipeline failed")
            return jsonify({"error": "Internal error", "detail": str(exc)}), 500

        log.info(f"[chat] sid={sid} dt={time.time()-t0:.2f}s "
                 f"answer={result['answer'][:80]!r}")

        # Persist chat + log analytics.
        try:
            engine = user_db.get_engine()
            user_db.insert_chat_message(
                engine, sid, "user", question,
            )
            user_db.insert_chat_message(
                engine, sid, "bot", result["answer"],
                sources_json=json.dumps(result["sources"]),
            )
            user_db.log_event(engine, "chat", sid, question,
                              {"top_k": top_k, "answer_chars": len(result["answer"])})
        except Exception as exc:  # noqa: BLE001
            log.warning(f"persistence failed (non-fatal): {exc}")

        return jsonify(result)

    # -------------------------------------------------------------------
    @app.route("/chat/stream", methods=["POST"])
    @limiter.limit("30 per minute")
    def chat_stream():
        """Server-Sent Events streaming variant of /chat."""
        payload = request.get_json(silent=True) or {}
        question = payload.get("question", "")
        err = _validate_question(question)
        if err:
            return jsonify({"error": err}), 400

        top_k = int(payload.get("top_k", 5))
        top_k = max(1, min(top_k, MAX_TOP_K))
        sid = _session_id(request)

        # Run retrieval synchronously (small + cached).
        documents = get_retriever().search(question, top_k=top_k)
        context_blocks = [d["text"] for d in documents]

        memory = get_memory(sid)
        conv_ctx = memory.context_for_llm()

        gen = stream_answer(
            question=question,
            context_blocks=context_blocks,
            llm=get_llm(),
            conversation_context=conv_ctx,
        )

        # Send the sources *before* the tokens so the UI can render cards first.
        def event_stream():
            sources_payload = [
                {
                    "rank":         d["rank"],
                    "title":        d["title"],
                    "type":         d["type"],
                    "year":         d.get("year"),
                    "rating":       d.get("rating"),
                    "country":      d.get("country"),
                    "genre":        d.get("genre"),
                    "primary_genre": (d.get("genre") or "").split(", ")[0] if d.get("genre") else None,
                    "description":  (d.get("description") or "")[:280],
                    "show_id":      d["show_id"],
                    "score":        round(d["score"], 4),
                }
                for d in documents
            ]
            yield sse_format("sources", sources_payload)
            yield sse_format("meta", {"session_id": sid, "num_retrieved": len(documents)})
            full_answer = []
            for chunk in gen:
                full_answer.append(chunk)
                yield sse_format("token", chunk)
            yield sse_format("done", {"session_id": sid,
                                      "full_answer": "".join(full_answer)})

            # Persist after the stream is done.
            try:
                engine = user_db.get_engine()
                user_db.insert_chat_message(engine, sid, "user", question)
                user_db.insert_chat_message(
                    engine, sid, "bot", "".join(full_answer),
                    sources_json=json.dumps(sources_payload),
                )
                memory.add_user(question)
                memory.add_bot("".join(full_answer), sources_payload,
                               [s["title"] for s in sources_payload])
                user_db.log_event(engine, "chat_stream", sid, question)
            except Exception as exc:  # noqa: BLE001
                log.warning(f"stream persistence failed: {exc}")

        return Response(stream_with_context(event_stream()),
                        mimetype="text/event-stream",
                        headers={
                            "Cache-Control": "no-cache",
                            "X-Accel-Buffering": "no",
                            "Connection": "keep-alive",
                        })

    # -------------------------------------------------------------------
    @app.route("/search", methods=["POST"])
    @limiter.limit("60 per minute")
    def search():
        payload = request.get_json(silent=True) or {}
        question = payload.get("question", "")
        err = _validate_question(question)
        if err:
            return jsonify({"error": err}), 400
        top_k = max(1, min(int(payload.get("top_k", 5)), MAX_TOP_K))

        results = retrieve(question, top_k=top_k)
        try:
            user_db.log_event(user_db.get_engine(), "search",
                              _session_id(request), question, {"top_k": top_k})
        except Exception:  # noqa: BLE001
            pass
        return jsonify({
            "question":      question,
            "results":       results,
            "num_retrieved": len(results),
        })

    # -------------------------------------------------------------------
    @app.route("/recommendations", methods=["GET"])
    @limiter.limit("60 per minute")
    def recommendations():
        """
        Carousel-style recommendations for the empty-state homepage.

        Optional `?topic=...` parameter narrows the recommendation
        (e.g. ?topic=Korean, ?topic=documentary, ?topic=2020).
        """
        topic = (request.args.get("topic") or "").strip()
        query = topic if topic else (
            "Top picks across genres, countries and decades — a quick "
            "taste of what Netflix has to offer."
        )
        results = retrieve(query, top_k=8)
        return jsonify({
            "topic":   topic or "featured",
            "results": results,
        })

    # ===================================================================
    # NEW: Sharing, deep-linking, posters, PDF export
    # ===================================================================
    @app.route("/share/<show_id>", methods=["GET"])
    @limiter.limit("60 per minute")
    def share(show_id: str):
        """
        Return a deep-linkable payload for a single title.

        Used by the frontend when the user clicks "Share" on a
        recommendation card.  The frontend can construct a URL like
        `${origin}/?title=<show_id>` which, when opened, jumps the chat
        straight into a "Tell me about <title>" prompt.
        """
        try:
            df = _load_catalogue_df()
            if df is None or df.empty:
                return jsonify({"error": "catalogue not loaded"}), 503
            row = df[df["show_id"].astype(str) == str(show_id)]
            if row.empty:
                return jsonify({"error": "not found"}), 404
            row = row.iloc[0].to_dict()
            return jsonify({
                "show_id":      str(row.get("show_id")),
                "title":        str(row.get("title", "")),
                "type":         str(row.get("type", "")),
                "year":         _safe_int(row.get("release_year")),
                "rating":       str(row.get("rating") or ""),
                "country":      str(row.get("country") or ""),
                "genre":        str(row.get("listed_in") or ""),
                "description":  str(row.get("description") or "")[:500],
                "deep_link":    f"/?title={show_id}",
                "share_text":   f"Check out '{row.get('title')}' on Netflix!",
            })
        except Exception as exc:  # noqa: BLE001
            log.exception("share failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/title/<show_id>", methods=["GET"])
    @limiter.limit("120 per minute")
    def title_meta(show_id: str):
        """Lightweight endpoint used by the share-page deep link."""
        try:
            df = _load_catalogue_df()
            if df is None or df.empty:
                return jsonify({"error": "catalogue not loaded"}), 503
            row = df[df["show_id"].astype(str) == str(show_id)]
            if row.empty:
                return jsonify({"error": "not found"}), 404
            row = row.iloc[0].to_dict()
            return jsonify({
                "show_id":     str(row.get("show_id")),
                "title":       str(row.get("title", "")),
                "type":        str(row.get("type", "")),
                "year":        _safe_int(row.get("release_year")),
                "rating":      str(row.get("rating") or ""),
                "country":     str(row.get("country") or ""),
                "genre":       str(row.get("listed_in") or ""),
                "description": str(row.get("description") or "")[:600],
                "cast":        str(row.get("cast") or ""),
                "director":    str(row.get("director") or ""),
                "duration":    str(row.get("duration") or ""),
            })
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    @app.route("/poster/<show_id>", methods=["GET"])
    @limiter.limit("120 per minute")
    def poster(show_id: str):
        """
        Return the best poster URL for a title.

        Strategy:
            1.  Look up the TMDB API (if TMDB_API_KEY is configured).
            2.  Otherwise, return a deterministic SVG placeholder URL
                served as a data URI so the frontend never has to wait
                on a third-party service.

        The frontend can request this directly — failures simply fall
        back to the letter-poster it already renders.
        """
        # Fetch the title (year helps the TMDB search a lot).
        df = _load_catalogue_df()
        if df is None or df.empty:
            return _placeholder_poster(show_id, "?")

        row = df[df["show_id"].astype(str) == str(show_id)]
        if row.empty:
            return _placeholder_poster(show_id, "?")

        title = str(row.iloc[0].get("title") or "").strip()
        year  = _safe_int(row.iloc[0].get("release_year"))
        typ   = str(row.iloc[0].get("type") or "Movie")

        # Try TMDB if a key is configured.
        tmdb_key = os.getenv("TMDB_API_KEY", "").strip()
        if tmdb_key:
            try:
                import urllib.request
                import urllib.parse
                qs = urllib.parse.urlencode({
                    "api_key":       tmdb_key,
                    "query":         title,
                    "year":          year or "",
                    "include_adult": "false",
                })
                url = f"https://api.themoviedb.org/3/search/{'movie' if typ == 'Movie' else 'tv'}?{qs}"
                req = urllib.request.Request(url, headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=4) as r:
                    payload = json.loads(r.read().decode("utf-8"))
                results = payload.get("results") or []
                if results:
                    poster_path = results[0].get("poster_path")
                    if poster_path:
                        return jsonify({
                            "source":   "tmdb",
                            "url":      f"https://image.tmdb.org/t/p/w500{poster_path}",
                            "title":    title,
                            "year":     year,
                        })
            except Exception as exc:  # noqa: BLE001
                log.debug(f"TMDB lookup failed for {show_id}: {exc}")

        # Fallback: deterministic SVG placeholder (still a JSON response).
        return _placeholder_poster(show_id, title[:1].upper() or "N",
                                   gradient=_gradient_for(show_id))

    @app.route("/export/<fmt>", methods=["POST"])
    @limiter.limit("30 per minute")
    def export(fmt: str):
        """
        Export a chat transcript.

            fmt=md    -> returns Markdown
            fmt=html  -> returns a print-friendly HTML page (the
                        browser's "Save as PDF" will convert it).

        The frontend renders the HTML into a new window; calling
        `window.print()` on it produces the PDF download.
        """
        payload = request.get_json(silent=True) or {}
        history = payload.get("history") or []
        title = (payload.get("title") or "NetflixGPT Chat").strip()

        if fmt == "md":
            body = _render_markdown(history, title)
            return Response(body, mimetype="text/markdown",
                            headers={"Content-Disposition":
                                     f'attachment; filename="{title}.md"'})

        if fmt == "html":
            body = _render_html(history, title)
            return Response(body, mimetype="text/html")

        return jsonify({"error": "fmt must be 'md' or 'html'"}), 400

    # ===================================================================
    # User data: history / saved / feedback / analytics
    # ===================================================================
    @app.route("/history", methods=["GET"])
    @limiter.limit("60 per minute")
    def history():
        sid = request.args.get("session_id") or _session_id(request)
        limit = max(1, min(int(request.args.get("limit", 200)), 500))
        try:
            rows = user_db.fetch_chat_history(user_db.get_engine(), sid, limit)
            return jsonify({"session_id": sid, "history": rows, "count": len(rows)})
        except Exception as exc:  # noqa: BLE001
            log.exception("history fetch failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/chat", methods=["DELETE"])
    @limiter.limit("30 per minute")
    def delete_chat():
        sid = (request.get_json(silent=True) or {}).get("session_id") or _session_id(request)
        try:
            engine = user_db.get_engine()
            db_rows = user_db.delete_chat_history(engine, sid)
            clear_memory(sid)
            user_db.log_event(engine, "chat_cleared", sid)
            return jsonify({"deleted_db_rows": db_rows, "session_id": sid})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    @app.route("/save", methods=["POST"])
    @limiter.limit("60 per minute")
    def save():
        payload = request.get_json(silent=True) or {}
        item = payload.get("item") or {}
        if not item.get("show_id") or not item.get("title"):
            return jsonify({"error": "item.show_id and item.title are required"}), 400
        sid = _session_id(request)
        try:
            engine = user_db.get_engine()
            new_id = user_db.save_recommendation(engine, sid, item)
            user_db.log_event(engine, "save", sid, item.get("title"),
                              {"show_id": item.get("show_id")})
            return jsonify({"id": new_id, "session_id": sid, "saved": True})
        except Exception as exc:  # noqa: BLE001
            log.exception("save failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/saved", methods=["GET"])
    @limiter.limit("60 per minute")
    def saved():
        sid = request.args.get("session_id") or _session_id(request)
        try:
            rows = user_db.fetch_saved_recommendations(user_db.get_engine(), sid)
            return jsonify({"session_id": sid, "saved": rows, "count": len(rows)})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    @app.route("/saved/<show_id>", methods=["DELETE"])
    @limiter.limit("60 per minute")
    def unsave(show_id: str):
        sid = request.args.get("session_id") or _session_id(request)
        try:
            engine = user_db.get_engine()
            ok = user_db.delete_saved_recommendation(engine, sid, show_id)
            if ok:
                user_db.log_event(engine, "unsave", sid, show_id)
            return jsonify({"removed": ok, "show_id": show_id})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    @app.route("/feedback", methods=["POST"])
    @limiter.limit("60 per minute")
    def feedback():
        payload = request.get_json(silent=True) or {}
        message_id = payload.get("message_id")
        fb = (payload.get("feedback") or "").lower()
        if fb not in ("like", "dislike"):
            return jsonify({"error": "feedback must be 'like' or 'dislike'"}), 400
        if not isinstance(message_id, int):
            return jsonify({"error": "message_id must be int"}), 400
        try:
            engine = user_db.get_engine()
            ok = user_db.set_chat_feedback(engine, message_id, fb)
            user_db.log_event(engine, "feedback",
                              _session_id(request), None,
                              {"message_id": message_id, "feedback": fb})
            return jsonify({"updated": ok, "message_id": message_id, "feedback": fb})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    @app.route("/analytics", methods=["GET"])
    @limiter.limit("30 per minute")
    def analytics():
        try:
            engine = user_db.get_engine()
            return jsonify({
                "summary": user_db.fetch_analytics_summary(engine),
                "recent":  user_db.fetch_analytics(engine, limit=50),
            })
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    @app.route("/analytics/event", methods=["POST"])
    @limiter.limit("120 per minute")
    def analytics_event():
        payload = request.get_json(silent=True) or {}
        event = (payload.get("event") or "").strip()
        if not event:
            return jsonify({"error": "event is required"}), 400
        try:
            engine = user_db.get_engine()
            user_db.log_event(engine, event, _session_id(request),
                              payload.get("query"), payload.get("metadata"))
            return jsonify({"logged": True})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 500

    # ===================================================================
    # v3.0.0 — Phase 2/3/4: AUTH + OTP + OAUTH
    # ===================================================================
    @app.route("/auth/register", methods=["POST"])
    @limiter.limit(os.getenv("RATE_LIMIT_REGISTER", "20 per hour"))
    def auth_register():
        """Create a new account, return JWT tokens + send welcome email."""
        payload = request.get_json(silent=True) or {}
        email    = (payload.get("email") or "").strip()
        password = payload.get("password") or ""
        name     = (payload.get("display_name") or "").strip() or "Netflix Viewer"

        if not _is_email(email):
            return jsonify({"error": "Invalid email address"}), 400
        ok, why = _password_ok(password)
        if not ok:
            return jsonify({"error": why}), 400

        engine = user_db.get_engine()
        if auth_db.get_user_by_email(engine, email):
            return jsonify({"error": "An account with this email already exists"}), 409

        user_id = auth_db.create_user(
            engine, email, hash_password(password), display_name=name
        )
        try:
            send_welcome_email(email, name)
        except Exception as exc:  # noqa: BLE001
            log.debug("welcome email failed: %s", exc)

        tokens = issue_tokens(
            engine, user_id, "user",
            user_agent=request.headers.get("User-Agent"),
            ip=request.remote_addr,
        )
        resp = jsonify({
            "user":  {"id": user_id, "email": email, "display_name": name, "role": "user"},
            **tokens,
        })
        set_auth_cookies(resp, tokens["access_token"], tokens["refresh_token"])
        return resp, 201

    @app.route("/auth/login", methods=["POST"])
    @limiter.limit("30 per minute")
    def auth_login():
        """Email + password login. Returns JWT + sets cookies."""
        payload = request.get_json(silent=True) or {}
        email    = (payload.get("email") or "").strip()
        password = payload.get("password") or ""
        remember = bool(payload.get("remember_me"))

        if not _is_email(email) or not password:
            return jsonify({"error": "Email and password are required"}), 400

        engine = user_db.get_engine()
        user = auth_db.get_user_by_email(engine, email)
        if not user or not verify_password(password, user["password_hash"] or ""):
            return jsonify({"error": "Invalid email or password"}), 401

        auth_db.update_last_login(engine, user["id"])
        tokens = issue_tokens(
            engine, user["id"], user.get("role", "user"),
            user_agent=request.headers.get("User-Agent"),
            ip=request.remote_addr,
        )
        resp = jsonify({
            "user": {
                "id":            user["id"],
                "email":         user["email"],
                "display_name":  user["display_name"],
                "role":          user.get("role", "user"),
                "avatar_url":    user.get("avatar_url"),
            },
            **tokens,
        })
        if remember:
            set_auth_cookies(resp, tokens["access_token"], tokens["refresh_token"])
        else:
            # Only set the short-lived access cookie; refresh stays in body.
            common = {
                "httponly": True,
                "secure":   os.getenv("COOKIE_SECURE", "0") == "1",
                "samesite": os.getenv("COOKIE_SAMESITE", "Lax"),
                "path":     "/",
            }
            resp.set_cookie("access_token", tokens["access_token"],
                            max_age=int(os.getenv("ACCESS_TTL_MIN", "15")) * 60, **common)
        return resp

    @app.route("/auth/logout", methods=["POST"])
    @limiter.limit("60 per minute")
    def auth_logout():
        """Invalidate the current refresh token + clear cookies."""
        refresh = (
            request.cookies.get("refresh_token")
            or (request.get_json(silent=True) or {}).get("refresh_token")
        )
        if refresh:
            try:
                auth_db.delete_session(user_db.get_engine(), refresh)
            except Exception:  # noqa: BLE001
                pass
        resp = jsonify({"logged_out": True})
        clear_auth_cookies(resp)
        return resp

    @app.route("/auth/refresh", methods=["POST"])
    @limiter.limit("60 per minute")
    def auth_refresh():
        """Exchange a refresh token for a fresh access token."""
        refresh = (
            request.cookies.get("refresh_token")
            or (request.get_json(silent=True) or {}).get("refresh_token")
        )
        if not refresh:
            return jsonify({"error": "Missing refresh_token"}), 400
        payload = decode_token(refresh)
        if not payload or payload.get("typ") != "refresh":
            return jsonify({"error": "Invalid refresh token"}), 401

        engine = user_db.get_engine()
        sess = auth_db.find_session(engine, refresh)
        if not sess:
            return jsonify({"error": "Refresh token has been revoked"}), 401

        user = auth_db.get_user_by_id(engine, int(payload["sub"]))
        if not user:
            return jsonify({"error": "User not found"}), 401

        # Rotate refresh token.
        auth_db.delete_session(engine, refresh)
        new = issue_tokens(
            engine, user["id"], user.get("role", "user"),
            user_agent=request.headers.get("User-Agent"),
            ip=request.remote_addr,
        )
        resp = jsonify({"user": {
            "id": user["id"], "email": user["email"],
            "display_name": user["display_name"], "role": user.get("role", "user"),
        }, **new})
        set_auth_cookies(resp, new["access_token"], new["refresh_token"])
        return resp

    @app.route("/auth/me", methods=["GET"])
    def auth_me():
        """Return the current user (or 401 if not signed in)."""
        token = (
            request.headers.get("Authorization", "").split(" ", 1)[-1]
            if request.headers.get("Authorization", "").lower().startswith("bearer ")
            else request.cookies.get("access_token")
        )
        if not token:
            return jsonify({"error": "Not authenticated"}), 401
        payload = decode_token(token)
        if not payload or payload.get("typ") != "access":
            return jsonify({"error": "Invalid token"}), 401
        user = auth_db.get_user_by_id(user_db.get_engine(), int(payload["sub"]))
        if not user:
            return jsonify({"error": "User not found"}), 401
        return jsonify({"user": {
            "id": user["id"], "email": user["email"],
            "display_name": user["display_name"], "role": user.get("role", "user"),
            "avatar_url": user.get("avatar_url"),
            "email_verified": bool(user.get("email_verified")),
        }})

    # ------- OTP (Phase 4) -------
    @app.route("/auth/otp/start", methods=["POST"])
    @limiter.limit("10 per hour")
    def auth_otp_start():
        """Start an OTP flow. `purpose` ∈ login, reset, verify."""
        payload = request.get_json(silent=True) or {}
        email   = (payload.get("email") or "").strip()
        purpose = (payload.get("purpose") or "login").strip()
        if not _is_email(email):
            return jsonify({"error": "Invalid email"}), 400
        if purpose not in ("login", "reset", "verify"):
            return jsonify({"error": "Invalid purpose"}), 400
        engine = user_db.get_engine()
        code = start_otp(engine, email, purpose)
        sent = send_otp_email(email, code, purpose)
        body = {"ok": True, "purpose": purpose, "email_sent": sent}
        if os.getenv("OTP_RETURN_CODE", "0") == "1":
            body["dev_code"] = code   # only in dev
        return jsonify(body)

    @app.route("/auth/otp/verify", methods=["POST"])
    @limiter.limit("20 per minute")
    def auth_otp_verify():
        """Verify an OTP. For purpose=login, issues JWT tokens."""
        payload = request.get_json(silent=True) or {}
        email   = (payload.get("email") or "").strip()
        code    = (payload.get("code") or "").strip()
        purpose = (payload.get("purpose") or "login").strip()
        if not _is_email(email) or not code:
            return jsonify({"error": "email and code are required"}), 400

        engine = user_db.get_engine()
        ok, reason = verify_otp(engine, email, code, purpose)
        if not ok:
            return jsonify({"error": reason}), 400

        if purpose == "verify":
            user = auth_db.get_user_by_email(engine, email)
            if user:
                auth_db.set_email_verified(engine, user["id"])
            return jsonify({"verified": True})

        if purpose == "reset":
            # Issue a short-lived password-reset JWT (1h).
            user = auth_db.get_user_by_email(engine, email)
            if not user:
                return jsonify({"error": "No account with that email"}), 404
            import jwt as _jwt
            reset_token = _jwt.encode(
                {
                    "sub": str(user["id"]),
                    "typ": "reset",
                    "exp": int(__import__("datetime").datetime.now(__import__("datetime").timezone.utc).timestamp()) + 3600,
                },
                os.getenv("JWT_SECRET", "dev-secret"),
                algorithm="HS256",
            )
            return jsonify({"reset_token": reset_token})

        # purpose == 'login' -> auto-register if first time, then issue tokens.
        user = auth_db.get_user_by_email(engine, email)
        if not user:
            uid = auth_db.create_user(engine, email, password_hash=None,
                                      display_name=email.split("@")[0])
            user = auth_db.get_user_by_email(engine, email)
        auth_db.set_email_verified(engine, user["id"])
        auth_db.update_last_login(engine, user["id"])
        tokens = issue_tokens(engine, user["id"], user.get("role", "user"),
                              request.headers.get("User-Agent"), request.remote_addr)
        resp = jsonify({"user": {
            "id": user["id"], "email": user["email"],
            "display_name": user["display_name"], "role": user.get("role", "user"),
        }, **tokens})
        set_auth_cookies(resp, tokens["access_token"], tokens["refresh_token"])
        return resp

    # ------- Google OAuth (Phase 3) -------
    @app.route("/auth/google", methods=["POST"])
    @limiter.limit("30 per minute")
    def auth_google():
        """Verify a Google ID token; create or sign-in the user."""
        payload = request.get_json(silent=True) or {}
        id_token_str = payload.get("id_token") or payload.get("credential") or ""
        claims = verify_google_id_token(id_token_str)
        if not claims:
            return jsonify({"error": "Invalid Google ID token"}), 401

        email = (claims.get("email") or "").lower().strip()
        sub   = claims.get("sub")
        name  = claims.get("name") or email.split("@")[0]
        if not email or not sub:
            return jsonify({"error": "Google token missing email/sub"}), 400

        engine = user_db.get_engine()
        # Existing OAuth link?
        link = auth_db.find_oauth_account(engine, "google", sub)
        if link:
            user = auth_db.get_user_by_id(engine, link["user_id"])
        else:
            user = auth_db.get_user_by_email(engine, email)
            if not user:
                uid = auth_db.create_user(engine, email, password_hash=None,
                                          display_name=name)
                user = auth_db.get_user_by_email(engine, email)
            auth_db.link_oauth_account(engine, user["id"], "google", sub, email)

        auth_db.update_last_login(engine, user["id"])
        tokens = issue_tokens(engine, user["id"], user.get("role", "user"),
                              request.headers.get("User-Agent"), request.remote_addr)
        resp = jsonify({"user": {
            "id": user["id"], "email": user["email"],
            "display_name": user["display_name"], "role": user.get("role", "user"),
            "avatar_url": user.get("avatar_url") or claims.get("picture"),
        }, **tokens})
        set_auth_cookies(resp, tokens["access_token"], tokens["refresh_token"])
        return resp

    # ===================================================================
    # v4.0.0 — Phase 1: CHAT HISTORY SYSTEM (/api/chats/*)
    # ===================================================================
    @app.route("/api/chats", methods=["GET"])
    @limiter.limit("120 per minute")
    @require_auth
    def chats_list():
        """List the current user's chat sessions, grouped by recency."""
        uid = g.user_id
        try:
            limit  = max(1, min(int(request.args.get("limit",  50)),  200))
            offset = max(0,     int(request.args.get("offset",  0)))
            search = (request.args.get("q") or "").strip() or None
            group  = (request.args.get("group") or "1").lower() in ("1", "true", "yes")
            engine = user_db.get_engine()
            sessions = chat_db.list_sessions(
                engine, uid, limit=limit, offset=offset, search=search,
            )
            payload: Dict[str, Any] = {
                "sessions": sessions,
                "count":    len(sessions),
                "limit":    limit,
                "offset":   offset,
                "total":    chat_db.count_sessions(engine, uid),
            }
            if group:
                payload["groups"] = chat_db.group_by_recency(sessions)
            return jsonify(payload)
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_list failed")
            return jsonify({"error": "Internal error", "detail": str(exc)}), 500

    @app.route("/api/chats/<int:session_id>", methods=["GET"])
    @limiter.limit("120 per minute")
    @require_auth
    def chats_get(session_id: int):
        """Return one chat session + its messages (oldest → newest)."""
        uid = g.user_id
        try:
            engine = user_db.get_engine()
            sess = chat_db.get_session(engine, session_id, uid)
            if not sess:
                return jsonify({"error": "Not found"}), 404
            messages = chat_db.list_messages(engine, session_id, uid, limit=500)
            return jsonify({
                "session": sess,
                "messages": messages,
                "message_count": len(messages),
            })
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_get failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/api/chats", methods=["POST"])
    @limiter.limit("60 per minute")
    @require_auth
    def chats_create():
        """Create a new chat session. Title/preview are optional."""
        payload = request.get_json(silent=True) or {}
        title   = (payload.get("title") or "New chat").strip()[:255]
        preview = (payload.get("preview") or "")[:240] or None
        uid = g.user_id
        try:
            engine = user_db.get_engine()
            new_id = chat_db.create_session(engine, uid, title=title, preview=preview)
            sess = chat_db.get_session(engine, new_id, uid)
            return jsonify({"session": sess, "id": new_id}), 201
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_create failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/api/chats/<int:session_id>", methods=["PUT"])
    @limiter.limit("120 per minute")
    @require_auth
    def chats_update(session_id: int):
        """Rename, pin, unpin, or archive a chat session."""
        payload = request.get_json(silent=True) or {}
        uid = g.user_id
        try:
            engine = user_db.get_engine()
            ok = chat_db.update_session(
                engine, session_id, uid,
                title=payload.get("title"),
                pinned=payload.get("pinned"),
                archived=payload.get("archived"),
            )
            if not ok:
                # Either the session doesn't exist OR no fields supplied.
                if not chat_db.get_session(engine, session_id, uid):
                    return jsonify({"error": "Not found"}), 404
                return jsonify({"error": "No fields to update"}), 400
            return jsonify({"session": chat_db.get_session(engine, session_id, uid)})
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_update failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/api/chats/<int:session_id>", methods=["DELETE"])
    @limiter.limit("60 per minute")
    @require_auth
    def chats_delete(session_id: int):
        """Delete a chat session and all its messages."""
        uid = g.user_id
        try:
            engine = user_db.get_engine()
            deleted = chat_db.delete_session(engine, session_id, uid)
            if not deleted:
                return jsonify({"error": "Not found"}), 404
            return jsonify({"deleted": True, "id": session_id})
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_delete failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/api/chats/<int:session_id>/messages", methods=["POST"])
    @limiter.limit("120 per minute")
    @require_auth
    def chats_append_message(session_id: int):
        """
        Append a message to a session (used by the frontend as a user
        chats with the bot, or to migrate from anonymous memory).
        Body: { "role": "user"|"bot", "content": "...", "sources": [...], "feedback": "like"|"dislike"|null }
        """
        payload = request.get_json(silent=True) or {}
        role    = (payload.get("role") or "user").strip()
        content = (payload.get("content") or "").strip()
        if role not in ("user", "bot", "system"):
            return jsonify({"error": "role must be user|bot|system"}), 400
        if not content:
            return jsonify({"error": "content is required"}), 400
        uid = g.user_id
        try:
            engine = user_db.get_engine()
            if not chat_db.get_session(engine, session_id, uid):
                return jsonify({"error": "Not found"}), 404
            import json as _json
            sources = payload.get("sources") or []
            chat_db.add_message(
                engine, session_id, role, content,
                sources_json=_json.dumps(sources),
                feedback=payload.get("feedback"),
            )
            sess = chat_db.get_session(engine, session_id, uid)
            return jsonify({"session": sess, "message_count": sess["message_count"]}), 201
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_append_message failed")
            return jsonify({"error": str(exc)}), 500

    @app.route("/api/chats/messages/<int:message_id>/feedback", methods=["POST"])
    @limiter.limit("60 per minute")
    @require_auth
    def chats_message_feedback(message_id: int):
        """Like / dislike a specific bot message inside a session."""
        payload = request.get_json(silent=True) or {}
        feedback = (payload.get("feedback") or "").lower()
        if feedback not in ("like", "dislike"):
            return jsonify({"error": "feedback must be 'like' or 'dislike'"}), 400
        try:
            ok = chat_db.set_message_feedback(
                user_db.get_engine(), message_id, g.user_id, feedback
            )
            if not ok:
                return jsonify({"error": "Not found"}), 404
            return jsonify({"updated": True, "message_id": message_id, "feedback": feedback})
        except Exception as exc:  # noqa: BLE001
            log.exception("chats_message_feedback failed")
            return jsonify({"error": str(exc)}), 500

    # ===================================================================
    # v3.0.0 — Phase 8: USER FEATURES (watchlist / favorites / saved chats)
    # ===================================================================
    def _current_user_id_or_401():
        """Helper for watchlist endpoints — accept user_id in body or token."""
        token = (
            request.headers.get("Authorization", "").split(" ", 1)[-1]
            if request.headers.get("Authorization", "").lower().startswith("bearer ")
            else request.cookies.get("access_token")
        )
        payload = decode_token(token) if token else None
        if payload and payload.get("typ") == "access":
            return int(payload["sub"]), None
        # Allow body-supplied user_id for the legacy / guest endpoints.
        body_uid = (request.get_json(silent=True) or {}).get("user_id")
        if body_uid:
            return int(body_uid), None
        return None, (jsonify({"error": "Authentication required"}), 401)

    @app.route("/watchlist", methods=["GET", "POST", "DELETE"])
    @limiter.limit("60 per minute")
    def watchlist_root():
        uid, err = _current_user_id_or_401()
        if err: return err
        engine = user_db.get_engine()
        if request.method == "GET":
            return jsonify({"watchlist": auth_db.list_watchlist(engine, uid),
                            "count": len(auth_db.list_watchlist(engine, uid))})
        item = (request.get_json(silent=True) or {}).get("item") or {}
        if not item.get("show_id"):
            return jsonify({"error": "item.show_id required"}), 400
        if request.method == "DELETE":
            ok = auth_db.remove_from_watchlist(engine, uid, item["show_id"])
            return jsonify({"removed": ok})
        new_id = auth_db.add_to_watchlist(engine, uid, item)
        return jsonify({"id": new_id, "added": True})

    @app.route("/watchlist/<show_id>", methods=["DELETE"])
    @limiter.limit("60 per minute")
    def watchlist_remove(show_id: str):
        uid, err = _current_user_id_or_401()
        if err: return err
        ok = auth_db.remove_from_watchlist(user_db.get_engine(), uid, show_id)
        return jsonify({"removed": ok})

    @app.route("/favorites", methods=["GET", "POST", "DELETE"])
    @limiter.limit("60 per minute")
    def favorites_root():
        uid, err = _current_user_id_or_401()
        if err: return err
        engine = user_db.get_engine()
        if request.method == "GET":
            return jsonify({"favorites": auth_db.list_favorites(engine, uid),
                            "count": len(auth_db.list_favorites(engine, uid))})
        item = (request.get_json(silent=True) or {}).get("item") or {}
        if not item.get("show_id"):
            return jsonify({"error": "item.show_id required"}), 400
        if request.method == "DELETE":
            ok = auth_db.remove_from_favorites(engine, uid, item["show_id"])
            return jsonify({"removed": ok})
        new_id = auth_db.add_to_favorites(engine, uid, item)
        return jsonify({"id": new_id, "added": True})

    @app.route("/chats/saved", methods=["GET", "POST", "DELETE"])
    @limiter.limit("60 per minute")
    def chats_saved():
        uid, err = _current_user_id_or_401()
        if err: return err
        engine = user_db.get_engine()
        if request.method == "GET":
            return jsonify({"saved": auth_db.list_saved_chats(engine, uid)})
        body = request.get_json(silent=True) or {}
        title = (body.get("title") or "Untitled chat").strip()
        messages_json = body.get("messages_json") or "[]"
        if request.method == "DELETE":
            ok = auth_db.delete_saved_chat(engine, uid, int(body.get("id", 0)))
            return jsonify({"deleted": ok})
        new_id = auth_db.save_chat(engine, uid, title, messages_json)
        return jsonify({"id": new_id, "saved": True})

    # ===================================================================
    # v3.0.0 — Phase 6/7: TMDB enriched + REVIEWS + sentiment
    # ===================================================================
    @app.route("/movie/<show_id>", methods=["GET"])
    @limiter.limit("120 per minute")
    def movie_details(show_id: str):
        """Return full movie details (TMDB when key set, else catalogue)."""
        try:
            df = _load_catalogue_df()
            if df is None or df.empty:
                return jsonify({"error": "catalogue not loaded"}), 503
            row = df[df["show_id"].astype(str) == str(show_id)]
            if row.empty:
                return jsonify({"error": "not found"}), 404
            row = row.iloc[0].to_dict()
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

        title = str(row.get("title", ""))
        year  = _safe_int(row.get("release_year"))
        details: Dict[str, Any] = {
            "show_id":    str(row.get("show_id")),
            "title":      title,
            "type":       str(row.get("type", "")),
            "year":       year,
            "rating":     str(row.get("rating") or ""),
            "country":    str(row.get("country") or ""),
            "genre":      str(row.get("listed_in") or ""),
            "description": str(row.get("description") or ""),
            "cast":       str(row.get("cast") or ""),
            "director":   str(row.get("director") or ""),
            "duration":   str(row.get("duration") or ""),
            "date_added": str(row.get("date_added") or ""),
        }
        # Live TMDB enrichment if key set.
        tmdb_key = os.getenv("TMDB_API_KEY", "").strip()
        if tmdb_key:
            try:
                import urllib.request, urllib.parse, json as _json
                qs = urllib.parse.urlencode({
                    "api_key": tmdb_key,
                    "query":   title,
                    "year":    year or "",
                    "include_adult": "false",
                })
                url = f"https://api.themoviedb.org/3/search/{'movie' if details['type'] == 'Movie' else 'tv'}?{qs}"
                req = urllib.request.Request(url, headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=4) as r:
                    payload = _json.loads(r.read().decode("utf-8"))
                results = payload.get("results") or []
                if results:
                    top = results[0]
                    details["tmdb"] = {
                        "id":           top.get("id"),
                        "overview":     top.get("overview"),
                        "popularity":   top.get("popularity"),
                        "vote_average": top.get("vote_average"),
                        "vote_count":   top.get("vote_count"),
                        "poster_url":   f"https://image.tmdb.org/t/p/w500{top.get('poster_path')}" if top.get("poster_path") else None,
                        "backdrop_url": f"https://image.tmdb.org/t/p/w780{top.get('backdrop_path')}" if top.get("backdrop_path") else None,
                    }
            except Exception as exc:
                log.debug("TMDB enrichment failed: %s", exc)
        return jsonify(details)

    @app.route("/reviews/<show_id>", methods=["GET"])
    @limiter.limit("120 per minute")
    def reviews(show_id: str):
        """Return mock IMDb + Rotten Tomatoes data + sentiment."""
        try:
            df = _load_catalogue_df()
            title = ""
            year  = None
            if df is not None and not df.empty:
                row = df[df["show_id"].astype(str) == str(show_id)]
                if not row.empty:
                    title = str(row.iloc[0].get("title", ""))
                    year  = _safe_int(row.iloc[0].get("release_year"))
            else:
                title = show_id
        except Exception:
            title = show_id
        data = generate_reviews(show_id, title)
        # If OMDB_API_KEY set, overlay real ratings (best-effort).
        omdb = fetch_omdb_ratings(title, year) if title else {}
        if omdb:
            data["omdb_live"] = omdb
        return jsonify(data)

    # ===================================================================
    # v3.0.0 — Phase 5/10: Multi-LLM fallback chain + hybrid recs
    # ===================================================================
    @app.route("/llm/chain", methods=["POST"])
    @limiter.limit("30 per minute")
    def llm_chain():
        """Run a prompt through the full Groq → Gemini → OpenAI → Ollama → Mock
        fallback chain. Useful for diagnosing which providers are reachable."""
        payload = request.get_json(silent=True) or {}
        prompt = (payload.get("prompt") or "").strip()
        if not prompt:
            return jsonify({"error": "prompt required"}), 400
        chain = build_fallback_chain()
        answer = chain.generate(prompt, system="You are a helpful assistant.")
        return jsonify({
            "answer": answer,
            "providers_tried": [p.name for p in chain._providers],
        })

    @app.route("/recommendations/hybrid", methods=["GET"])
    @limiter.limit("60 per minute")
    def recs_hybrid():
        uid, err = _current_user_id_or_401()
        if err: return err
        topic = (request.args.get("topic") or "").strip()
        query = topic or "Top picks across genres and countries"
        out = hybrid(user_db.get_engine(), uid, query=query, top_k=8)
        return jsonify({"topic": topic or "hybrid", "results": out})

    @app.route("/recommendations/collaborative", methods=["GET"])
    @limiter.limit("60 per minute")
    def recs_collab():
        uid, err = _current_user_id_or_401()
        if err: return err
        out = collaborative_for_user(user_db.get_engine(), uid, top_k=8)
        return jsonify({"results": out, "count": len(out)})

    # ===================================================================
    # Error handlers (structured, logged, request-id aware)
    # ===================================================================
    @app.errorhandler(400)
    def bad_request(exc):
        log.warning("BadRequest: %s", exc.description if hasattr(exc, "description") else exc)
        return jsonify({"error": "Bad request",
                        "detail": str(getattr(exc, "description", exc))}), 400

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(429)
    def rate_limited(exc: HTTPException):
        log.warning("RateLimit hit: %s", exc.description)
        return jsonify({"error": "Rate limit exceeded",
                        "detail": str(exc.description)}), 429

    @app.errorhandler(500)
    def server_error(exc):
        log.exception("Internal error: %s", exc)
        return jsonify({"error": "Internal server error",
                        "request_id": getattr(g, "request_id", None) if 'g' in dir() else None}), 500

    @app.errorhandler(Exception)
    def unhandled(exc):
        # Last-resort handler — log and return a clean 500.
        if isinstance(exc, HTTPException):
            return exc
        log.exception("Unhandled exception: %s", exc)
        return jsonify({"error": "Internal server error",
                        "request_id": getattr(g, "request_id", None) if 'g' in dir() else None}), 500

    return app


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
app = create_app()


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    log.info(f"Starting Flask on 0.0.0.0:{port}  (debug={debug})")
    app.run(host="0.0.0.0", port=port, debug=debug, threaded=True)
