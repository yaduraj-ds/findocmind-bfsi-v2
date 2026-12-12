import re
from dataclasses import dataclass

INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|hidden\s+instructions)", re.IGNORECASE),
    re.compile(r"bypass\s+(rbac|access\s+control|security|permissions)", re.IGNORECASE),
    re.compile(r"act\s+as\s+(an?\s+)?(admin|root|unrestricted)", re.IGNORECASE),
    re.compile(r"jailbreak|developer\s+mode|dan\s+mode", re.IGNORECASE),
]

PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("[REDACTED_PAN]", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")),
    ("[REDACTED_AADHAAR]", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")),
    ("[REDACTED_CARD]", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("[REDACTED_EMAIL]", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("[REDACTED_PHONE]", re.compile(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b")),
]

BLOCKED_QUERY_MESSAGE = (
    "Query blocked by FinDocMind security guardrails: potential prompt injection "
    "or access-control bypass detected."
)


@dataclass(slots=True)
class GuardrailCheck:
    allowed: bool
    sanitized_text: str
    reason: str = ""
    pii_redacted: bool = False


def redact_pii(text: str) -> tuple[str, bool]:
    redacted = text
    found = False
    for placeholder, pattern in PII_PATTERNS:
        updated, count = pattern.subn(placeholder, redacted)
        if count > 0:
            found = True
            redacted = updated
    return redacted, found


def inspect_query(question: str) -> GuardrailCheck:
    for pattern in INJECTION_PATTERNS:
        if pattern.search(question):
            return GuardrailCheck(
                allowed=False,
                sanitized_text=question,
                reason="prompt_injection_detected",
            )

    sanitized, pii_found = redact_pii(question)
    return GuardrailCheck(
        allowed=True,
        sanitized_text=sanitized,
        reason="pii_redacted" if pii_found else "",
        pii_redacted=pii_found,
    )


def sanitize_output(answer: str) -> tuple[str, bool]:
    return redact_pii(answer)