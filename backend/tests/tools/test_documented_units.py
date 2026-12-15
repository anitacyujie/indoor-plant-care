"""Compare the hand-written Product table with manual input validation."""
import re
from pathlib import Path

import pytest

from app.products.schemas import LabelDirection


DOCUMENT = Path(__file__).resolve().parents[3] / "docs" / "product.md"


def assert_units_match(text, field, expected):
    rows = re.findall(rf"(?m)^\|\s*`{field}`\s*\|([^|]+)\|", text)
    assert len(rows) == 1, f"Expected one row for {field}"
    values = [item.strip() for item in rows[0].split("/")]
    assert all(re.fullmatch(r"`\w+`", item) for item in values), values
    actual = {item[1:-1] for item in values}
    assert len(actual) == len(values), f"Duplicate unit for {field}"
    assert actual == expected, f"{field}: missing={expected - actual}, extra={actual - expected}"


@pytest.mark.parametrize("field", ["amount_unit", "water_unit"])
def test_product_units_match_schema(field):
    allowed = LabelDirection.model_json_schema()["properties"][field]["enum"]
    assert_units_match(DOCUMENT.read_text(encoding="utf-8"), field, set(allowed))


@pytest.mark.parametrize(("field", "documented", "allowed"), [
    pytest.param("amount_unit", "ml", "ml pump", id="missing-pump"),
    pytest.param("amount_unit", "ml,kg", "ml", id="extra-kg"),
    pytest.param("amount_unit", "ml", "ml oz", id="new-oz"),
    pytest.param("amount_unit", "fl oz", "fl_oz", id="spelling"),
    pytest.param("water_unit", "L", "L qt", id="missing-qt"),
])
def test_unit_drift_is_rejected(field, documented, allowed):
    values = " / ".join(f"`{unit}`" for unit in documented.split(","))
    with pytest.raises(AssertionError):
        assert_units_match(f"| `{field}` | {values} | |", field, set(allowed.split()))
