"""Conservative, explainable text normalization and redaction."""
from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass

PATTERNS = [
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"), "<EMAIL>"),
    (re.compile(r"(?<!\w)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\w)"), "<PHONE>"),
    (re.compile(r"\b\d{1,2}/\d{1,2}/(?:\d{2}|\d{4})\b|\b\d{4}-\d{2}-\d{2}\b"), "<DATE>"),
    (re.compile(r"\b\d{1,2}:\d{2}(?:\s?[AP]M)?\b", re.I), "<TIME>"),
    (re.compile(r"\b(?:SR|service request|case|complaint|reference|ticket)\s*(?:#|no\.?|number)?\s*\d{4,}\b", re.I), "<REFERENCE_ID>"),
    (re.compile(r"\b\d{1,5}\s+[\w.'-]+\s+(?:street|st|avenue|ave|road|rd|boulevard|blvd|drive|dr|place|pl|lane|ln)\b", re.I), "<ADDRESS>"),
    (re.compile(r"\b\d+(?:[.,]\d+)?\b"), "<NUMBER>"),
]

@dataclass(frozen=True)
class TextForms:
    raw_text: str
    redacted_text: str
    normalized_text: str
    template_text: str
    embedding_text: str
    redaction_count: int


def normalize_text(value: object) -> TextForms:
    raw = "" if value is None else str(value)
    text = unicodedata.normalize("NFKC", html.unescape(raw))
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    redactions = 0
    for pattern, replacement in PATTERNS:
        text, count = pattern.subn(replacement, text)
        redactions += count
    redacted = text
    normalized = unicodedata.normalize("NFKC", redacted).casefold()
    normalized = re.sub(r"[!?.,;:]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    template = normalized
    embedding = normalized
    return TextForms(raw, redacted, normalized, template, embedding, redactions)
