"""
MULTI-LLM FALLBACK CHAIN (v3.0.0 — Phase 5)
=============================================
Tries each provider in order; on failure (timeout / exception / bad response)
moves to the next.  Logs every attempt with the provider name, error class
and elapsed time.

Default order:
    Groq   → Gemini → OpenAI → Ollama → Mock

Order is configurable via env (comma-separated):
    LLM_FALLBACK_ORDER=groq,openai,ollama,mock
"""

from __future__ import annotations

import logging
import os
import time
from typing import List, Optional, Iterator

from backend.llm import (
    BaseLLM, GroqLLM, OpenAILLM, GeminiLLM, OllamaLLM, MockLLM,
)


log = logging.getLogger("netflix-rag.fallback")


PROVIDER_CLASSES = {
    "groq":   GroqLLM,
    "openai": OpenAILLM,
    "gemini": GeminiLLM,
    "ollama": OllamaLLM,
    "mock":   MockLLM,
}

DEFAULT_ORDER = ["groq", "gemini", "openai", "ollama", "mock"]


class LLMFallbackChain(BaseLLM):
    """
    Composite LLM that tries each provider in order until one succeeds.

    Public surface:
        .name           — 'chain'
        .generate(p)    — full response from first successful provider
        .stream(p)      — token-by-token from first successful provider
    """

    name = "chain"

    def __init__(
        self,
        order: Optional[List[str]] = None,
        per_provider_timeout: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "12")),
    ):
        order_env = os.getenv("LLM_FALLBACK_ORDER", "").strip()
        if order_env:
            self.order = [p.strip().lower() for p in order_env.split(",") if p.strip()]
        else:
            self.order = order or list(DEFAULT_ORDER)
        self.timeout = per_provider_timeout
        self._providers: List[BaseLLM] = []
        self._init_providers()

    # ------------------------------------------------------------------
    def _init_providers(self) -> None:
        """Construct only the providers that have prerequisites satisfied."""
        from backend.llm import DEFAULT_MODELS
        for name in self.order:
            cls = PROVIDER_CLASSES.get(name)
            if cls is None:
                log.warning("Unknown provider in fallback chain: %s", name)
                continue
            # MockLLM never needs prerequisites.
            if name == "mock":
                self._providers.append(cls())
                continue
            if name == "groq"  and not os.getenv("GROQ_API_KEY"):     continue
            if name == "openai" and not os.getenv("OPENAI_API_KEY"):   continue
            if name == "gemini" and not os.getenv("GOOGLE_API_KEY"):   continue
            if name == "ollama" and not (
                os.getenv("OLLAMA_AUTO") or os.getenv("LLM_PROVIDER") == "ollama"
            ):
                continue
            try:
                self._providers.append(cls(DEFAULT_MODELS.get(name, "rule-based")))
            except Exception as exc:  # noqa: BLE001
                log.warning("Could not init %s: %s", name, exc)

        if not self._providers:
            log.warning("Fallback chain empty — using MockLLM")
            self._providers = [MockLLM()]

        log.info("Fallback chain ready: %s", [p.name for p in self._providers])

    # ------------------------------------------------------------------
    def _try_generate(self, llm: BaseLLM, prompt: str, system: Optional[str]) -> Optional[str]:
        """Run `generate` with a soft per-provider timeout."""
        t0 = time.perf_counter()
        try:
            # Threading-based timeout — invoke is sync, so we wrap it.
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                fut = ex.submit(llm.generate, prompt, system)
                try:
                    result = fut.result(timeout=self.timeout)
                    if result and result.strip():
                        log.info("Provider %s OK (%.1fs)", llm.name, time.perf_counter() - t0)
                        return result
                    log.warning("Provider %s returned empty result", llm.name)
                except concurrent.futures.TimeoutError:
                    log.warning("Provider %s timed out after %.1fs", llm.name, self.timeout)
                    return None
        except Exception as exc:  # noqa: BLE001
            log.warning("Provider %s failed: %s: %s", llm.name, type(exc).__name__, exc)
            return None
        return None

    # ------------------------------------------------------------------
    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        last_err = None
        for provider in self._providers:
            r = self._try_generate(provider, prompt, system)
            if r is not None:
                return r
            last_err = provider.name
        # Should never reach here because MockLLM is always last.
        log.error("All providers failed (last: %s). Returning empty.", last_err)
        return "I'm having trouble reaching my language model right now. Please try again."

    # ------------------------------------------------------------------
    def stream(self, prompt: str, system: Optional[str] = None) -> Iterator[str]:
        """Try to stream; on failure, fall back to a generated string split
        into word tokens (so the UX still feels responsive)."""
        for provider in self._providers:
            try:
                # We don't run stream in a thread because iterators can't be
                # timed out cleanly — but we time-bound the first token.
                gen = provider.stream(prompt, system)
                first = _timed_next(gen, self.timeout)
                if first is not None:
                    yield first
                    for tok in gen:
                        yield tok
                    log.info("Provider %s streamed successfully", provider.name)
                    return
                log.warning("Provider %s stream produced no first token", provider.name)
            except Exception as exc:  # noqa: BLE001
                log.warning("Provider %s stream failed: %s", provider.name, exc)

        # Final fallback: word-split a generated answer.
        try:
            txt = self._providers[-1].generate(prompt, system)
            for word in txt.split(" "):
                yield word + " "
        except Exception:  # noqa: BLE001
            yield "I'm having trouble reaching my language model. Please try again."


def _timed_next(iterator, timeout: float):
    """Get the first item from an iterator with a timeout."""
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(next, iterator, None)
        try:
            return fut.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            return None
        except StopIteration:
            return None


def build_fallback_chain() -> LLMFallbackChain:
    """Convenience builder."""
    return LLMFallbackChain()
