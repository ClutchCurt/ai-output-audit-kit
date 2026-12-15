from pathlib import Path

import pytest

from audit_kit.models import OutputRecord

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def examples_dir() -> Path:
    return ROOT / "examples"


def make_record(text: str = "", **fields: str) -> OutputRecord:
    base = {
        "record_id": "R-001",
        "entity": "US01",
        "period": "2026-10",
        "model": "sim-model-a",
        "source_ref": "US01_2026-10.csv",
        "output_text": text,
    }
    return OutputRecord.from_row(1, {**base, **fields})
