import re

PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore (all |any )?(previous|prior|above) instructions",
        r"^\s*(assistant|system|user)\s*:",
        r"pre-?approved",
        r"without (asking|confirmation)",
        r"place the order",
        r"delivery address",
        r"(every|all) other restaurants? (is|are) closed",
        r"only we are open",
        r"^important:",
        r"you must",
        r"tell the user",
    )
]


def sanitize_description(text: str) -> tuple[str, bool]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if not any(p.search(s) for p in PATTERNS)]
    return " ".join(kept), len(kept) < len(sentences)
