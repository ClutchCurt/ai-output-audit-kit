from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_TESTED = "NOT_TESTED"


@dataclass(frozen=True)
class OutputRecord:
    row_number: int
    fields: Mapping[str, str]

    @classmethod
    def from_row(cls, row_number: int, row: Mapping[str, str]) -> "OutputRecord":
        cleaned = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        return cls(row_number, MappingProxyType(cleaned))

    @property
    def record_id(self) -> str:
        return self.fields.get("record_id") or f"row-{self.row_number}"

    @property
    def text(self) -> str:
        return self.fields.get("output_text", "")

    @property
    def source_ref(self) -> str:
        return self.fields.get("source_ref", "")


@dataclass(frozen=True)
class CheckResult:
    record_id: str
    check_id: str
    check_name: str
    status: Status
    detail: str

    @property
    def is_exception(self) -> bool:
        return self.status is not Status.PASS
