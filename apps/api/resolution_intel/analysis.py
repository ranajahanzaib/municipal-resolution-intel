"""Interpretable baseline metrics; scores describe reported text, never service outcomes."""
from __future__ import annotations

from collections import Counter
import math
import re

ACTIONS = {
    "inspected", "repaired", "removed", "cleaned", "issued", "notified", "referred",
    "painted", "replaced", "responded", "contacted", "visited", "installed", "corrected",
    "advised", "scheduled", "secured", "tested", "measured", "vacuumed", "pruned",
}
GENERIC = {
    "the condition was corrected", "see notes", "no action necessary", "request closed",
    "closed", "resolved", "service request closed",
}

INFORMATION_CUES: dict[str, tuple[str, ...]] = {
    "action_reported": tuple(sorted(ACTIONS)),
    "condition_observed": ("observed", "found", "not found", "inspection", "inspected", "condition", "confirmed", "not observed"),
    "outcome_stated": ("repaired", "removed", "corrected", "restored", "replaced", "no violation", "violation found", "cleaned", "completed"),
    "closure_reason": ("duplicate", "outside jurisdiction", "no access", "unable to access", "insufficient information", "no violation", "cancelled"),
    "next_step": ("scheduled", "will return", "will be", "referred", "transferred", "please contact", "follow up", "will inspect"),
    "responsible_party": ("inspector", "crew", "contractor", "department", "agency", "technician", "staff"),
    "temporal_detail": ("<date>", "<time>", "before", "after", "during"),
    "specific_context": ("building", "apartment", "sidewalk", "roadway", "intersection", "street", "property", "water main", "traffic signal"),
    "limitation_reported": ("unable", "could not", "not accessible", "no access", "not found", "not observed", "insufficient information"),
}


def scores(text: str, exact_count: int = 1) -> dict[str, float | int | str | list[str] | dict[str, float]]:
    """Return independent repetition and information signals with their interpretable features."""
    normalized = (text or "").casefold().strip()
    words = re.findall(r"[\w'-]+", normalized)
    if not words:
        return {
            "boilerplate_score": 0.0,
            "information_score": 0.0,
            "word_count": 0,
            "action_terms": [],
            "boilerplate_components": {"exact_reuse": 0.0, "generic_phrase": 0.0},
            "information_components": {name: 0.0 for name in INFORMATION_CUES},
            "interpretation": "missing",
        }
    action_terms = sorted(set(words) & ACTIONS)
    exact_reuse = min(1.0, math.log1p(max(0, exact_count - 1)) / math.log(101))
    generic_phrase = float(" ".join(words) in GENERIC)
    boilerplate = 0.8 * exact_reuse + 0.2 * generic_phrase
    components = {
        name: float(any(cue in normalized for cue in cues))
        for name, cues in INFORMATION_CUES.items()
    }
    components["temporal_detail"] = float(
        components["temporal_detail"]
        or bool(re.search(r"\bon\s+(?:<date>|\d{1,2}(?:/\d{1,2})?)", normalized))
    )
    information = sum(components.values()) / len(components)
    return {
        "boilerplate_score": round(boilerplate, 3),
        "information_score": round(information, 3),
        "word_count": len(words),
        "action_terms": action_terms,
        "boilerplate_components": {"exact_reuse": round(exact_reuse, 3), "generic_phrase": generic_phrase},
        "information_components": components,
        "interpretation": "uncalibrated rule-based text measures; not outcome or quality labels",
    }


def exact_templates(texts: list[str]) -> list[dict[str, object]]:
    counts = Counter(text for text in texts if text)
    return [{"template": text, "count": count} for text, count in counts.most_common() if count > 1]


def taxonomy(text: str) -> list[dict[str, object]]:
    t = (text or "").casefold()
    rules = {
        "action_reported": tuple(sorted(ACTIONS)),
        "inspection_performed": ("inspected", "inspection", "investigated", "visited"),
        "complaint_substantiated": ("violation found", "condition found", "confirmed", "substantiated", "observed violation"),
        "complaint_unsubstantiated": ("no violation", "not observed", "not found", "unsubstantiated"),
        "enforcement_action": ("ticket", "citation", "violation", "summons", "issued"),
        "repair_or_maintenance": ("repaired", "cleaned", "removed", "replaced", "fixed", "corrected"),
        "referral": ("referred", "transferred", "forwarded"),
        "administrative_closure": ("closed administratively", "cancelled", "no further action"),
        "duplicate_request": ("duplicate", "already reported", "existing request"),
        "insufficient_information": ("insufficient information", "more information", "additional information", "unable to determine"),
        "unable_to_access": ("unable to access", "no access", "locked", "could not enter"),
        "scheduled_action": ("scheduled", "will return", "appointment", "planned"),
        "information_provided": ("advised", "informed", "provided information", "notified"),
        "outside_jurisdiction": ("outside jurisdiction", "not our jurisdiction", "not within our jurisdiction"),
        "generic_acknowledgment": ("thank you for contacting", "request received", "we have received", "acknowledge receipt"),
    }
    matches = []
    for label, cues in rules.items():
        found = [cue for cue in cues if cue in t]
        if found:
            matches.append({"label": label, "confidence": round(min(.55 + .1 * len(found), .85), 2), "evidence": found})
    if not matches:
        matches.append({"label": "outcome_unspecified" if t else "unknown", "confidence": .3, "evidence": []})
    return matches
