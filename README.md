# 🎬 NetflixGPT — AI-Powered Recommendation & QA System (v3.0.0)

> An **industry-grade, end-to-end Retrieval-Augmented Generation (RAG)**
> application that lets users query the entire Netflix catalogue in natural
> language and receive intelligent, context-grounded answers — including
> movie/show recommendations by genre, country, year, director, or free-form
> description.  Now with **full auth (JWT + bcrypt + OTP + Google OAuth)**
> and a **modern React 19 / Tailwind / Framer Motion** frontend.

> Built with Python · Flask · PostgreSQL · FAISS · Sentence-Transformers
> · LangChain · Groq · React 19 · Vite · Tailwind CSS · Framer Motion

---

## ✨ Features

### 🤖 Conversational AI
- 🔎 **Semantic search** over 7,800+ Netflix titles (FAISS + MiniLM)
- 💬 **Streaming chat** (SSE) with token-by-token rendering
- 🎯 **Recommendations** by genre / country / year / director / rating
- 🧠 **Per-session memory** — follow-ups like "which one is best?" understand context
- 🔁 **Multi-LLM fallback chain** — Groq → Gemini → OpenAI → Ollama → Mock (with timeouts + retries)
- 🎬 **Rich source cards** (title, year, rating, country, genre, score, "Why this?" explanation)
- 🛡️ **Defence in depth** — XSS sanitisation, prompt-injection block, security headers

### 🔐 Authentication (Phase 2/3/4)
- 📝 **Register / Login / Logout** with bcrypt-hashed passwords
- 🎟️ **JWT** access tokens (15 min) + refresh tokens (30 days, HttpOnly cookies)
- 📧 **OTP** via email (5-min TTL, max 5 attempts, lockout)
- 🔵 **Google OAuth** (`/auth/google`) — ID token verification + account linking
- 🔄 **Token rotation** — refresh issues fresh access + new refresh
- 🛡️ **Session revocation** — refresh tokens stored in `sessions` table

### 📊 Insights & Watchlist
- 📊 **Dashboard** with Chart.js (KPIs, top genres, top countries, ratings, releases)
- ⭐ **Watchlist + Favorites** — saved per user, idempotent
- 💾 **Saved chats** — name + persist conversations
- 📈 **Top queries** + activity feed from analytics events

### 🎬 Movie Intelligence (Phase 6/7)
- 🎞️ **TMDB details** — posters, backdrops, popularity, vote_average (when `TMDB_API_KEY` set)
- 🎭 **Mock IMDb + Rotten Tomatoes** reviews with critic / audience summaries
- 💚 **Sentiment analysis** of every review (rule-based lexicon + average polarity)
- 📊 **Overall verdict** — Positive / Mixed / Negative

### 🎯 Recommendation Engine (Phase 10)
- 🧠 **Content-based** — FAISS + sentence embeddings (cosine similarity)
- 👥 **Collaborative** — item-item co-occurrence across saved titles
- 🤝 **Hybrid** — weighted blend of both, with explainable scores

### 📧 Notifications (Phase 14)
- 📨 **SMTP** integration (any provider) with TLS
- ⚡ **Resend** API fallback
- 🔒 **Dry-run mode** (default in dev) — just logs the email

### 🚀 Production-ready
- 🐳 **Dockerfile** (multi-stage: Node + Python) + `docker-compose.yml` (Postgres + Redis)
- ☁️ **Render / Railway / Vercel** deployment configs
- 🛡️ **Rate limiting** via Flask-Limiter (per-endpoint, env-configurable)
- ⚡ **Caching**: LRU retriever cache · Flask-Caching (SimpleCache OR Redis)
- 🔒 **Security**: CSP, X-Frame-Options, X-Content-Type-Options, payload size limit, request tracing
- 📝 **Structured JSON logging** + access log with X-Request-Id
- 🧪 **72 pytest tests** across auth, RAG, endpoints, hardening

---

## 🧱 Project Structure

```
Netflix-RAG/
├── backend/                          Flask + RAG + auth + more
│   ├── app.py                        18+ endpoints + middleware
│   ├── rag.py                        RAG pipeline (memory-aware)
│   ├── llm.py                        Groq/OpenAI/Gemini/Ollama/Mock
│   ├── fallback_chain.py             NEW: Groq→Gemini→OpenAI→Ollama→Mock
│   ├── search.py                     FAISS retriever (cached)
│   ├── memory.py                     Per-session chat memory
│   ├── cache.py                      SimpleCache + optional Redis
│   ├── streaming.py                  SSE helpers
│   ├── security.py                   Input/output sanitisation
│   ├── logging_config.py             Structured JSON logging
│   ├── auth.py                       NEW: bcrypt + JWT + OTP + OAuth
│   ├── reviews.py                    NEW: IMDb/RT mock + sentiment
│   ├── recommendations.py            NEW: hybrid recommender
│   └── email_service.py              NEW: SMTP / Resend
│
├── database/
│   ├── db_manager.py                 raw_data + clean_data
│   ├── user_tables.py                chat_history + saved_recs + analytics
│   └── auth_tables.py                NEW: users + sessions + otp + watchlist + favorites + saved_chats + oauth_accounts
│
├── frontend/                         (preserved) Vanilla JS — fully working
│   ├── index.html · script.js · style.css
│   └── dashboard.html · dashboard.js · dashboard.css
│
├── frontend-react/                   NEW: React 19 + Vite + Tailwind + Framer Motion
│   ├── package.json · vite.config.js · tailwind.config.js
│   └── src/
│       ├── App.jsx                   React Router + protected routes
│       ├── main.jsx                  Entry point
│       ├── index.css                 Tailwind + theme
│       ├── api/client.js             Axios wrapper + SSE stream
│       ├── context/AuthContext.jsx   Zustand auth store
│       ├── components/
│       │   ├── Sidebar.jsx · LoadingScreen.jsx
│       │   ├── SourceCard.jsx · TypingIndicator.jsx · ChatMessage.jsx
│       └── pages/
│           ├── Login.jsx · Register.jsx
│           ├── Chat.jsx · Dashboard.jsx
│           └── Profile.jsx · Settings.jsx · Watchlist.jsx
│
├── tests/                            NEW: pytest suite
│   ├── conftest.py
│   ├── test_api.py                   (45 tests — core RAG + endpoints + hardening)
│   └── test_auth.py                  (27 tests — auth + OTP + watchlist + reviews + sentiment)
│
├── scripts/                          Phase 1-7 + run_pipeline.py
├── sql/schema.sql                    9 tables (5 catalogue + 4 user)
├── charts/                           7 EDA visualisations
│
├── Dockerfile                        Multi-stage (Node → Python gunicorn)
├── docker-compose.yml                Flask + Postgres + Redis
├── render.yaml                       Render Blueprint
├── requirements.txt                  Python deps
├── .env.example                      All env vars documented
└── README.md
```

---

## ⚙️ Installation

```bash
git clone https://github.com/yourname/Netflix-RAG.git
cd Netflix-RAG

# Python backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# (Optional) React frontend
cd frontend-react
npm install
npm run dev        # → http://localhost:5173 (proxies /chat, /auth, etc.)
```

---

## 🔑 Environment Variables

```ini
# --- LLM ---
LLM_PROVIDER=groq                       # groq | openai | gemini | ollama | mock
GROQ_API_KEY=gsk_...                    # any of the providers can be enabled
OPENAI_API_KEY=sk-...
GOOGLE_API_KEY=AIza...
LLM_MODEL=                              # optional override
LLM_FALLBACK_ORDER=groq,openai,ollama,mock
LLM_TIMEOUT_SECONDS=12

# --- Database / cache ---
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/rag_project
REDIS_URL=redis://localhost:6379/0       # optional; falls back to SimpleCache

# --- Auth (Phase 2/3) ---
JWT_SECRET=                             # required in prod — random 32+ chars
GOOGLE_CLIENT_ID=                       # for /auth/google
ACCESS_TTL_MIN=15
REFRESH_TTL_DAYS=30
COOKIE_SECURE=0                         # set to 1 behind HTTPS
COOKIE_SAMESITE=Lax
BCRYPT_ROUNDS=12

# --- OTP (Phase 4) ---
OTP_TTL_SECONDS=300
OTP_MAX_ATTEMPTS=5
OTP_RETURN_CODE=0                       # dev only — echoes code in response

# --- Email (Phase 14) ---
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=...
SMTP_PASS=...
RESEND_API_KEY=                         # alternative
FROM_ADDR=no-reply@netflixgpt.app
EMAIL_DRY_RUN=1                         # default: log only

# --- External APIs (Phase 6/7) ---
TMDB_API_KEY=                           # real posters + details
OMDB_API_KEY=                           # real IMDb ratings

# --- Observability / security ---
LOG_FORMAT=text                         # text | json
LOG_LEVEL=INFO
MAX_REQUEST_BYTES=1048576
CORS_ORIGINS=*
```

---

## 🚀 Quick Start

```bash
# 1. Build the RAG assets
python scripts/run_pipeline.py            # full pipeline

# 2. Run tests
pytest tests/ -v                         # 72 tests

# 3. Start the API + chatbot
python backend/app.py                     # → http://localhost:5000

# OR with Docker (includes Postgres + Redis)
docker compose up --build

# 4. Start the React frontend
cd frontend-react
npm run dev                               # → http://localhost:5173
```

---

## 🌐 API Reference (28 endpoints)

### Core RAG
| Method | Path | Purpose |
|---|---|---|
| GET  | `/` | Vanilla JS chatbot |
| GET  | `/health` | Health + cache + sessions |
| GET  | `/stats` | Catalogue + analytics |
| POST | `/chat` | RAG Q&A |
| POST | `/chat/stream` | SSE streaming |
| POST | `/search` | Retrieval only |
| GET  | `/recommendations` | Curated picks |
| GET  | `/movie/<id>` | TMDB-enriched details |
| GET  | `/reviews/<id>` | IMDb + RT + sentiment |
| GET  | `/poster/<id>` | TMDB poster or gradient fallback |
| GET  | `/title/<id>` | Full metadata |
| GET  | `/share/<id>` | Deep-link payload |

### User data
| Method | Path | Purpose |
|---|---|---|
| GET    | `/history` | Chat history |
| POST   | `/save` | Save recommendation |
| GET    | `/saved` | List saved |
| DELETE | `/saved/<id>` | Un-save |
| GET    | `/watchlist` | User watchlist (JWT) |
| POST   | `/watchlist` | Add |
| DELETE | `/watchlist/<id>` | Remove |
| GET    | `/favorites` | User favorites (JWT) |
| POST   | `/favorites` | Add |
| DELETE | `/favorites/<id>` | Remove |
| GET    | `/chats/saved` | Saved chat sessions |
| POST   | `/chats/saved` | Save a chat |
| DELETE | `/chats/saved` | Delete |
| GET    | `/recommendations/hybrid` | Content + collaborative blend |
| GET    | `/recommendations/collaborative` | Item-item CF |
| POST   | `/llm/chain` | Multi-LLM fallback diagnostic |

### Auth (Phase 2/3/4)
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Email + password (or remember_me) |
| POST | `/auth/logout` | Clear cookies + revoke refresh |
| POST | `/auth/refresh` | Rotate tokens |
| GET  | `/auth/me` | Current user |
| POST | `/auth/otp/start` | Send OTP email |
| POST | `/auth/otp/verify` | Verify + login/register |
| POST | `/auth/google` | Google ID token → JWT |

### Admin / observability
| Method | Path | Purpose |
|---|---|---|
| POST   | `/feedback` | Like/dislike |
| GET    | `/analytics` | Aggregate |
| POST   | `/analytics/event` | Custom event log |
| POST   | `/export/md` | Markdown export |
| POST   | `/export/html` | Print-friendly HTML |
| DELETE | `/chat` | Clear history |

---

## 🧪 Testing

```bash
pytest tests/ -v --tb=short
```

**72 tests pass in ~12 seconds**, covering:
- All 28 endpoints (200 / 400 / 401 / 404 / 413 / 415 / 429 / 500)
- Auth: register / login / refresh / logout / OTP / Google / sessions
- User data: watchlist, favorites, saved chats (CRUD + isolation)
- Multi-LLM fallback chain
- TMDB + mock reviews + sentiment analysis
- Security headers, request IDs, sanitisation, payload limits

---

## ☁️ Deployment

### Docker Compose (recommended)

```bash
docker compose up --build
```

Brings up Flask (gunicorn + React bundle) + PostgreSQL + Redis.

### Render + Neon + Upstash

1. Push to GitHub.
2. Render → **New +** → **Blueprint** → connect the repo.
3. Render reads `render.yaml` and provisions the service.
4. Neon → **Create project** → copy connection string → set `DATABASE_URL`.
5. Upstash → **Create Redis** → copy `REDIS_URL` → set env var.

### Vercel (static frontend only)

If you prefer to deploy just the React frontend on Vercel:

```bash
cd frontend-react
vercel
```

Then add `?backend=https://your-api.com` to the URL.

---

## 🛡️ Security Checklist

| Threat | Protection | Where |
|---|---|---|
| SQL injection | SQLAlchemy parameterised queries | All DB code |
| XSS | Output sanitisation + CSP + escape | `backend/security.py`, `style.css` |
| CSRF | SameSite=Lax cookies + Bearer-token support | `backend/auth.py` |
| Prompt injection | Regex pattern block | `backend/security.py` |
| JWT security | HS256 + short access TTL + refresh rotation | `backend/auth.py` |
| Password storage | bcrypt with configurable rounds | `backend/auth.py` |
| Rate limiting | Flask-Limiter per-endpoint | `backend/app.py` |
| API key exposure | `.env.example`, no secrets in repo | `.env.example`, `requirements.txt` |
| Oversized requests | `MAX_REQUEST_BYTES` → 413 | `backend/app.py` |

---

## 🔌 Tech Stack

| Layer | Tool |
|---|---|
| Backend | Flask + flask-cors + flask-limiter + flask-caching |
| Database | PostgreSQL (SQLAlchemy) + SQLite fallback |
| Cache | Redis (optional) + in-process LRU |
| Vector search | FAISS `IndexFlatIP` + cosine similarity |
| Embeddings | Sentence-Transformers `all-MiniLM-L6-v2` |
| LLMs | Groq, OpenAI, Gemini, Ollama (multi-fallback) |
| RAG | LangChain |
| Frontend (legacy) | HTML, CSS, vanilla JS |
| Frontend (new) | React 19, Vite, Tailwind CSS, Framer Motion, React Router, Zustand, Axios, Chart.js |
| Auth | JWT (PyJWT) + bcrypt + Google OAuth (google-auth) + OTP |
| Streaming | Server-Sent Events (SSE) |
| Voice | Web Speech API |
| Email | SMTP / Resend |
| Tests | pytest + Flask test client |
| Deployment | Docker · Render · Railway · Vercel · GitHub Actions |
| CI/CD | GitHub Actions |

---

## 📜 License

MIT © 2026 — production-ready AI Movie Intelligence Platform.

---

## 🙏 Credits

- **Dataset**: [TidyTuesday Netflix Titles](https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2021/2021-04-20/netflix_titles.csv)
- **Embedding model**: [`sentence-transformers/all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
- **Vector search**: [FAISS](https://github.com/facebookresearch/faiss)
- **LLM providers**: [Groq](https://groq.com), [OpenAI](https://openai.com), [Google Gemini](https://ai.google.dev), [Ollama](https://ollama.com)
- **Posters**: [TMDB API](https://www.themoviedb.org/documentation/api)
- **Reviews**: OMDb API + deterministic mock data
- **Charts**: [Chart.js](https://www.chartjs.org/)
- **Icons**: [Lucide React](https://lucide.dev/)
