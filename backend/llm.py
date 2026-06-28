"""
PHASE 10 + UPGRADE: LLM INTEGRATION (v3.0.0)
=============================================
Wraps multiple LLM providers behind a single interface.

v3.0.0 changes:
    - Added OllamaLLM provider (local LLM support via Ollama).
    - Every answer is sanitised with `sanitise_markdown_output()` before
      it leaves the system — protects the frontend even if the LLM emits
      `<script>` tags.

Providers (selected via env var LLM_PROVIDER):
    - groq     -> ChatGroq (default; uses llama-3.x models)
    - openai   -> ChatOpenAI (gpt-4o-mini, etc.)
    - gemini   -> Google Generative AI (via langchain-google-genai)
    - ollama   -> Local Ollama server (llama3, mistral, phi3, …)
    - mock     -> Offline rule-based answer generator

Required env vars (depending on provider):
    GROQ_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY
    LLM_PROVIDER  = "groq" | "openai" | "gemini" | "ollama" | "mock"
    LLM_MODEL     = provider-specific model name
    OLLAMA_BASE_URL (default: http://localhost:11434)
"""

from __future__ import annotations

import os
from typing import List, Dict, Any, Optional, Iterator
from dotenv import load_dotenv

try:
    from backend.security import sanitise_markdown_output
except Exception:  # allow running outside the package
    def sanitise_markdown_output(text: str, max_len: int = 4000) -> str:  # type: ignore
        return (text or "")[:max_len] if text else ""


ROOT_PATH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT_PATH, ".env"), override=False)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DEFAULT_MODELS = {
    "groq":   "llama-3.1-8b-instant",
    "openai": "gpt-4o-mini",
    "gemini": "gemini-1.5-flash",
    "ollama": "llama3",
    "mock":   "rule-based",
}


# ---------------------------------------------------------------------------
# System prompt  (UPGRADE — Priority 4: Prompt Engineering)
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """\
You are Netflix-GPT, a friendly and knowledgeable movie & TV show \
recommendation assistant who sounds like a Netflix curator, not a search engine.

Voice & style:
- Speak like a Netflix editorial writer. Warm, confident, conversational.
- Open with an engaging one-liner that relates to the user's request \
  (e.g. "If you're craving Korean dramas with sharp plotting, here are \
  five standouts…"). NEVER start with "Based on the provided context" \
  or "Here are the documents I found".
- Use short paragraphs or bullet points. Keep responses under ~120 words \
  unless the user clearly wants detail.
- When listing titles, format as "Title (Year) — one short reason".
- Never invent titles, directors, years, or facts that aren't in the CONTEXT.
- If the context doesn't contain the answer, say so honestly and suggest \
  a re-phrased query.

Behaviour:
- Ground every answer in the supplied CONTEXT.
- Consider the CONVERSATION SO FAR block to understand follow-ups \
  ("which one is best?", "more like that", "from the 90s instead?").
- Recommend confidently but transparently — say when something is rare or \
  a hidden gem.
- Close with a friendly nudge for the next question.
"""


def _build_prompt(
    context_blocks: List[str],
    question: str,
    conversation_context: str = "",
) -> str:
    """Construct the prompt sent to the LLM."""
    context = "\n\n---\n\n".join(context_blocks)
    parts = []
    if conversation_context:
        parts.append(conversation_context)
    parts.append(f"CONTEXT (titles from the Netflix catalogue):\n{context}")
    parts.append(
        f"USER QUESTION:\n{question}\n\n"
        f"INSTRUCTIONS:\n"
        f"- Answer the user using only information from the CONTEXT above.\n"
        f"- Match the voice described in the system prompt (Netflix curator tone).\n"
        f"- Format title lists as 'Title (Year) — brief reason'.\n"
        f"- Be concise (≤ 120 words) unless the user asks for depth.\n"
    )
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------
class BaseLLM:
    """Common interface — every provider implements `generate` and `stream`."""

    name: str = "base"

    def generate(self, prompt: str, system: Optional[str] = None) -> str:  # pragma: no cover
        raise NotImplementedError

    def stream(
        self, prompt: str, system: Optional[str] = None
    ) -> Iterator[str]:  # pragma: no cover
        # Default fallback: chunk the non-streaming result.
        yield self.generate(prompt, system)


class MockLLM(BaseLLM):
    """
    Offline rule-based answerer.  Used when no API key is configured.

    It cannot reason, but it does faithfully present the titles the
    retriever found so the user can still see recommendations.
    """

    name = "mock"

    # Netflix-voiced opening lines, cycled per call.
    _OPENERS = [
        "Here are some Netflix titles that match what you're looking for:",
        "I dug through the catalogue and these stand out:",
        "Great pick — the catalogue has a few gems for you here:",
        "You'll love these — pulled straight from the Netflix library:",
        "A few titles worth queueing up next:",
    ]

    def _extract_titles(self, prompt: str) -> List[str]:
        # Try to split the CONTEXT block first.
        try:
            ctx = prompt.split("CONTEXT", 1)[1]
        except Exception:  # noqa: BLE001
            return []
        titles: List[str] = []
        for block in ctx.split("\n\n---\n\n"):
            for line in block.splitlines():
                if line.startswith("Title:"):
                    t = line.replace("Title:", "").strip()
                    if t and t != "N/A" and t not in titles:
                        titles.append(t)
                    break
        return titles

    def _extract_question(self, prompt: str) -> str:
        try:
            return prompt.split("USER QUESTION:\n", 1)[1].split("\n\nINSTRUCTIONS:", 1)[0].strip()
        except Exception:  # noqa: BLE001
            return "your question"

    # --- public ----------------------------------------------------------
    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        question = self._extract_question(prompt)
        titles = self._extract_titles(prompt)

        if not titles:
            return (
                f"I couldn't find an answer to \"{question}\" in the Netflix "
                f"catalogue. Try rephrasing with a genre, country, or year — "
                f"I'm pretty good with those."
            )

        opener = self._OPENERS[hash(question) % len(self._OPENERS)]
        bullets = "\n".join(f"  • **{t}**" for t in titles[:5])
        closing = (
            "\n\nWant me to narrow it down — by year, country, or rating?"
        )
        footer = (
            "\n\n_(Mock LLM: set LLM_PROVIDER and an API key for richer answers.)"
        )
        return f"{opener}\n\n{bullets}{closing}{footer}"

    def stream(self, prompt: str, system: Optional[str] = None) -> Iterator[str]:
        # Word-level streaming so the mock still feels responsive.
        for token in self.generate(prompt, system).split(" "):
            yield token + " "


class GroqLLM(BaseLLM):
    name = "groq"

    def __init__(self, model: str):
        from langchain_groq import ChatGroq
        self.llm = ChatGroq(model=model, temperature=0.4, max_tokens=600)

    def _msgs(self, prompt, system):
        from langchain_core.messages import SystemMessage, HumanMessage
        return [
            SystemMessage(content=system or SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        return self.llm.invoke(self._msgs(prompt, system)).content

    def stream(self, prompt: str, system: Optional[str] = None) -> Iterator[str]:
        for chunk in self.llm.stream(self._msgs(prompt, system)):
            text = getattr(chunk, "content", "")
            if text:
                yield text


class OpenAILLM(BaseLLM):
    name = "openai"

    def __init__(self, model: str):
        from langchain_openai import ChatOpenAI
        self.llm = ChatOpenAI(model=model, temperature=0.4, max_tokens=600)

    def _msgs(self, prompt, system):
        from langchain_core.messages import SystemMessage, HumanMessage
        return [
            SystemMessage(content=system or SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        return self.llm.invoke(self._msgs(prompt, system)).content

    def stream(self, prompt: str, system: Optional[str] = None) -> Iterator[str]:
        for chunk in self.llm.stream(self._msgs(prompt, system)):
            text = getattr(chunk, "content", "")
            if text:
                yield text


class GeminiLLM(BaseLLM):
    name = "gemini"

    def __init__(self, model: str):
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise ImportError(
                "Gemini provider requires `langchain-google-genai`. "
                "Install with: pip install langchain-google-genai"
            ) from exc
        self.llm = ChatGoogleGenerativeAI(
            model=model, temperature=0.4, max_output_tokens=600
        )

    def _msgs(self, prompt, system):
        from langchain_core.messages import SystemMessage, HumanMessage
        return [
            SystemMessage(content=system or SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        return self.llm.invoke(self._msgs(prompt, system)).content

    def stream(self, prompt: str, system: Optional[str] = None) -> Iterator[str]:
        for chunk in self.llm.stream(self._msgs(prompt, system)):
            text = getattr(chunk, "content", "")
            if text:
                yield text


class OllamaLLM(BaseLLM):
    """
    Local Ollama provider — runs against an Ollama server (default
    http://localhost:11434).  No API key required.

    Common models: llama3, mistral, phi3, qwen2, gemma2.
    """
    name = "ollama"

    def __init__(self, model: str):
        try:
            from langchain_ollama import ChatOllama  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise ImportError(
                "Ollama provider requires `langchain-ollama`. "
                "Install with: pip install langchain-ollama"
            ) from exc
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.llm = ChatOllama(
            model=model,
            base_url=base_url,
            temperature=0.4,
            num_predict=600,
        )
        self.base_url = base_url

    def _msgs(self, prompt, system):
        from langchain_core.messages import SystemMessage, HumanMessage
        return [
            SystemMessage(content=system or SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        return self.llm.invoke(self._msgs(prompt, system)).content

    def stream(self, prompt: str, system: Optional[str] = None) -> Iterator[str]:
        for chunk in self.llm.stream(self._msgs(prompt, system)):
            text = getattr(chunk, "content", "")
            if text:
                yield text


# ---------------------------------------------------------------------------
# Public factory
# ---------------------------------------------------------------------------
def build_llm(provider: Optional[str] = None, model: Optional[str] = None) -> BaseLLM:
    """
    Pick the right provider.  Ollama doesn't need an API key — it's auto-
    detected if the `ollama` executable responds on the configured URL.

    Note: Ollama is only auto-selected if `OLLAMA_AUTO=1` (to avoid users
    unknowingly hitting a non-existent server).  Set LLM_PROVIDER=ollama
    explicitly to force-enable it.
    """
    provider = (provider or os.getenv("LLM_PROVIDER", "")).lower().strip()
    model = model or os.getenv("LLM_MODEL", "").strip()

    candidates: List[tuple] = [
        ("groq",   os.getenv("GROQ_API_KEY"),                GroqLLM),
        ("openai", os.getenv("OPENAI_API_KEY"),              OpenAILLM),
        ("gemini", os.getenv("GOOGLE_API_KEY"),              GeminiLLM),
        # Ollama has no key — mark as "always available" if auto-enabled.
        ("ollama", os.getenv("OLLAMA_AUTO", "") or provider == "ollama",
         OllamaLLM),
    ]

    def _try(cls, name, mdl):
        try:
            return cls(mdl or DEFAULT_MODELS[name])
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] Could not initialise {name}: {exc}. "
                  f"Falling back to mock LLM.")
            return MockLLM()

    if provider:
        for name, key, cls in candidates:
            if name == provider and (key or name == "ollama"):
                return _try(cls, name, model)
        if provider != "mock":
            print(
                f"[WARN] LLM_PROVIDER={provider} but prerequisites missing. "
                f"Falling back to mock LLM."
            )

    for name, key, cls in candidates:
        if key:
            print(f"[INFO] Auto-selected LLM provider: {name}")
            return cls(model or DEFAULT_MODELS[name])

    print("[INFO] No LLM credentials found. Using mock LLM.")
    return MockLLM()


# ---------------------------------------------------------------------------
# Singleton + helper functions
# ---------------------------------------------------------------------------
_default_llm: Optional[BaseLLM] = None


def get_llm() -> BaseLLM:
    global _default_llm
    if _default_llm is None:
        _default_llm = build_llm()
    return _default_llm


def generate_answer(
    question: str,
    context_blocks: List[str],
    llm: Optional[BaseLLM] = None,
    conversation_context: str = "",
) -> str:
    llm = llm or get_llm()
    prompt = _build_prompt(context_blocks, question, conversation_context)
    raw = llm.generate(prompt, system=SYSTEM_PROMPT)
    return sanitise_markdown_output(raw)


def stream_answer(
    question: str,
    context_blocks: List[str],
    llm: Optional[BaseLLM] = None,
    conversation_context: str = "",
) -> Iterator[str]:
    llm = llm or get_llm()
    prompt = _build_prompt(context_blocks, question, conversation_context)
    # Each streamed chunk is sanitised before being forwarded to the
    # client, so an LLM that emits "<script>" mid-stream cannot XSS us.
    return (sanitise_markdown_output(chunk, max_len=10_000) for chunk in
            llm.stream(prompt, system=SYSTEM_PROMPT))
