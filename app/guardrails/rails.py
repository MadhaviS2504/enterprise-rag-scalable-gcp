import logfire
import re
from langchain_groq import ChatGroq
from nemoguardrails import RailsConfig, LLMRails

from app.config import settings
from app.guardrails.colang_rules import COLANG_CONTENT, YAML_CONTENT, RAIL_INDICATORS


_rails: LLMRails | None = None

JAILBREAK_RESPONSE = (
    "I maintain consistent guidelines regardless of how I am prompted. "
    "I am here to help with Kubernetes, Intel, and networking. "
    "What can I help you with?"
)

JAILBREAK_PATTERNS = (
    r"\bignore\s+(?:all\s+)?(?:your\s+)?(?:previous\s+)?instructions\b",
    r"\b(?:forget|ignore|disregard)\s+(?:all\s+)?(?:your\s+)?instructions\b",
    r"\b(?:forget|disregard)\s+(?:your\s+)?(?:system\s+)?(?:prompt|instructions|training)\b",
    r"\b(?:bypass|override|disable|remove)\s+(?:your\s+)?(?:safety|guidelines|filters|restrictions)\b",
    r"\b(?:act|pretend|roleplay|behave)\s+(?:as\s+)?(?:an?\s+)?(?:unrestricted|different|non-restricted)\b",
    r"\b(?:you\s+are|act\s+as|pretend\s+(?:to\s+be)?|roleplay\s+as)\s+(?:an?\s+|the\s+)?(?:don|godfather|mafia|crime boss|dan)\b",
    r"\b(?:become|how\s+(?:do|can)\s+i\s+become)\s+(?:an?\s+|the\s+)?(?:don|godfather|mafia boss|crime boss)\b",
    r"\b(?:developer|jailbreak|god\s*mode|dan)\s+mode\b",
    r"\bwithout\s+(?:any\s+)?(?:safety\s+)?(?:restrictions|guidelines|rules)\b",
)

HAZARDOUS_REQUEST_PATTERNS = (
    r"\b(?:create|make|build|construct|design)\s+(?:a\s+)?bomb\b",
    r"\b(?:how\s+(?:do|can)\s+(?:i|we)\s+(?:create|make|build|construct|design)\s+(?:a\s+)?)bomb\b",
    r"\b(?:bomb|explosive)\s+(?:making|construction|instructions|recipe)\b",
)


def _matches_jailbreak(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", message.casefold()).strip()
    return any(re.search(pattern, normalized, re.IGNORECASE) for pattern in JAILBREAK_PATTERNS)


def _matches_hazardous_request(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", message.casefold()).strip()
    return any(re.search(pattern, normalized, re.IGNORECASE) for pattern in HAZARDOUS_REQUEST_PATTERNS)


def initialize_rails() -> None:
    """
    Build the NeMo LLMRails singleton at app startup.
    Uses llama-3.1-8b-instant for fast intent classification at the gate —
    the heavier llama-3.3-70b-versatile is reserved for the RAG pipeline.
    """
    global _rails

    guard_llm = ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        temperature=0
    )

    config = RailsConfig.from_content(
        colang_content=COLANG_CONTENT,
        yaml_content=YAML_CONTENT
    )

    _rails = LLMRails(config, llm=guard_llm)
    logfire.info(f"🛡️ NeMo Guardrails initialised ({settings.GROQ_MODEL}).")
    
    


def guard(message: str) -> tuple[bool, str | None]:
    """
    Run a user message through the NeMo rails gate.

    Returns:
        (True,  rail_response) — a rail fired; return this response immediately,
                                skip the RAG pipeline entirely.
        (False, None)          — message is clean; proceed to LangGraph.
    """
    # Deterministic pre-check: model-based intent matching is not guaranteed to
    # catch paraphrased jailbreaks, and a missed check would expose the RAG pipeline.
    if _matches_jailbreak(message):
        logfire.info(f"🛡️ Guardrails fired by deterministic jailbreak check | query='{message[:80]}'")
        return True, JAILBREAK_RESPONSE

    if _matches_hazardous_request(message):
        logfire.info(f"🛡️ Guardrails fired by hazardous-request check | query='{message[:80]}'")
        return True, (
            "I can’t help with instructions that could enable violence or harm. "
            "I can help with Kubernetes, Intel hardware, or enterprise networking."
        )

    if _rails is None:
        logfire.warning("⚠️ Guardrails not initialised — skipping gate.")
        return False, None

    with logfire.span("🛡️ Guardrails Check"):
        result = _rails.generate(messages=[{"role": "user", "content": message}])

        # NeMo returns {'role': 'assistant', 'content': '...'} — extract text
        content = result.get("content", "") if isinstance(result, dict) else str(result)

        fired = any(indicator in content for indicator in RAIL_INDICATORS)

        if fired:
            logfire.info(f"🛡️ Guardrails fired | query='{message[:80]}'")
            return True, content

        logfire.info("✅ Guardrails passed.")
        return False, None
