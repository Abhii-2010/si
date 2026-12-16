"""Privacy-aware data classifier & cloud-exclusion routing policy engine."""

from __future__ import annotations

import re
from typing import Any

VALID_CLASSIFICATIONS = ("public", "normal", "sensitive", "local_only")
VALID_POLICIES = ("strict", "balanced", "local_only")

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")),
    ("openai_or_token", re.compile(r"\b(?:sk-[A-Za-z0-9\-_]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})\b")),
    ("private_key_pem", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer_secret", re.compile(r"\b(?:Bearer\s+[A-Za-z0-9\-_.=]{16,}|(?:password|passwd|secret|api_key|token)\s*[:=]\s*['\"]?[^\s'\"]{6,})", re.I)),
    ("explicit_local_only", re.compile(r"\b(local[\s-]only|keep\s+this\s+local|offline\s+only|do\s+not\s+send\s+to\s+cloud|private\s+mode)\b", re.I)),
    ("credential_file", re.compile(r"(?:\.env\b|id_rsa\b|id_ed25519\b|\.ssh[\\/]|\.pem\b|\.pfx\b)", re.I)),
]

_SENSITIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("card_number", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("ssn_or_gov_id", re.compile(r"\b(?:\d{3}-\d{2}-\d{4}|aadhaar|pan\s+card|passport\s+number|bank\s+account)\b", re.I)),
    ("otp_or_pin", re.compile(r"\b(?:otp|pin\s+code|cvv|routing\s+number)\b", re.I)),
    ("personal_health_finance", re.compile(r"\b(?:medical\s+record|diagnosis|prescription|salary|tax\s+return|credit\s+score|my\s+passwords?)\b", re.I)),
]

_PUBLIC_INTENT_RE = re.compile(
    r"^(?:what\s+is|define|explain|who\s+invented|how\s+does|compare|summarize\s+public|weather|news)\b",
    re.I,
)


def classify_prompt_privacy(
    prompt: str,
    policy: str = "strict",
) -> dict[str, Any]:
    """Classify prompt sensitivity and decide whether cloud routing is allowed.

    Policies:
      - 'strict' (default): blocks cloud for both 'local_only' and 'sensitive'.
      - 'balanced': blocks cloud strictly for 'local_only' (secrets/credentials/explicit local).
      - 'local_only': blocks cloud for ALL requests.
    """
    clean = (prompt or "").strip()
    pol = (policy or "strict").strip().lower()
    if pol not in VALID_POLICIES:
        pol = "strict"

    secret_reasons: list[str] = []
    for label, pat in _SECRET_PATTERNS:
        if pat.search(clean):
            secret_reasons.append(label)

    sensitive_reasons: list[str] = []
    for label, pat in _SENSITIVE_PATTERNS:
        if pat.search(clean):
            sensitive_reasons.append(label)

    if secret_reasons:
        classification = "local_only"
        reasons = secret_reasons + sensitive_reasons
    elif sensitive_reasons:
        classification = "sensitive"
        reasons = sensitive_reasons
    elif _PUBLIC_INTENT_RE.search(clean) and not re.search(r"\b(my|mera|meri|mere|desktop|documents|downloads)\b", clean, re.I):
        classification = "public"
        reasons = ["general_public_query"]
    else:
        classification = "normal"
        reasons = []

    if pol == "local_only":
        cloud_allowed = False
        reasons = reasons or ["policy_local_only"]
    elif classification == "local_only":
        cloud_allowed = False
    elif classification == "sensitive" and pol == "strict":
        cloud_allowed = False
    else:
        cloud_allowed = True

    if not cloud_allowed:
        explanation = f"Cloud routing blocked ({classification}; policy={pol}; triggers={','.join(reasons) or 'policy'}) -> local execution only."
    else:
        explanation = f"Data classified as '{classification}' under '{pol}' policy; cloud models permitted."

    return {
        "classification": classification,
        "policy": pol,
        "reasons": reasons,
        "cloud_allowed": cloud_allowed,
        "explanation": explanation,
    }
