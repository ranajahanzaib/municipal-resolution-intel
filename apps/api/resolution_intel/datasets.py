"""Configurable municipal source adapters with a shared canonical field vocabulary."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Mapping, Protocol

CANONICAL_FIELDS = (
    "unique_key", "created_date", "closed_date", "agency", "agency_name",
    "complaint_type", "descriptor", "status", "resolution_description",
    "resolution_action_updated_date", "borough", "community_board", "open_data_channel_type",
)

class DatasetAdapter(Protocol):
    adapter_id: str
    domain: str
    dataset_id: str
    fields: Mapping[str, str]

@dataclass(frozen=True)
class SocrataDatasetAdapter:
    adapter_id: str
    domain: str
    dataset_id: str
    fields: Mapping[str, str]

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9.-]+", self.domain):
            raise ValueError("Socrata domain contains unsupported characters")
        if not re.fullmatch(r"[a-z0-9]{4}-[a-z0-9]{4}", self.dataset_id):
            raise ValueError("dataset_id must be a Socrata four-four resource ID")
        if "unique_key" not in self.fields:
            raise ValueError("adapter field mapping must include unique_key")
        for canonical, source in self.fields.items():
            if canonical not in CANONICAL_FIELDS:
                raise ValueError(f"unsupported canonical field: {canonical}")
            if not re.fullmatch(r"[a-z][a-z0-9_]*", source):
                raise ValueError(f"invalid Socrata field identifier: {source}")

    @classmethod
    def nyc_311(cls, dataset_id: str = "erm2-nwe9", domain: str = "data.cityofnewyork.us") -> "SocrataDatasetAdapter":
        return cls("nyc-311-socrata", domain, dataset_id, {field: field for field in CANONICAL_FIELDS})

    @classmethod
    def from_json(cls, path: str) -> "SocrataDatasetAdapter":
        import json
        from pathlib import Path
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(str(value["adapter_id"]), str(value["domain"]), str(value["dataset_id"]), value["fields"])
