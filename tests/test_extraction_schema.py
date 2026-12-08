import pytest
from pydantic import ValidationError

from extraction_schema import (
    BAND_NAMES, METRIC_NAMES, GoldFile, GuidanceItem, Period, StageOneOutput, Withdrawal, band_range,
)


def item(**changes) -> dict:
    """A valid item (UNH-style FY2026 adjusted EPS $19.50-20.00), with some fields changed."""
    base = {
        "metric": "adjusted earnings per share", "metric_class": "eps", "metric_name": None, "adjusted": True,
        "basis": "reported", "scope": "company", "period": {"type": "fiscal_year", "fiscal_year": 2026, "quarter": None},
        "low": 19.5, "high": 20.0, "unit": "usd_per_share", "band": None, "text_value": None, "column": None,
        "prior_low": None, "prior_high": None, "prior_band": None, "prior_source": "none", "prior_as_of": None,
        "quote": "Adjusted EPS | $19.50 to $20.00", "section_key": "EX-99.1",
    }
    base.update(changes)
    return base


def gold(items=None, **expected_changes) -> dict:
    expected = {"guidance_direction": "raised", "comparable_direction": "raised", "mixed": False,
                "note": None, "primary_item_index": 0, "prior_accession": "0000000001-26-000000"}
    expected.update(expected_changes)
    return {
        "accession": "0000000001-26-000001", "labeler": "arav", "guide_version": "0.3",
        "extraction": {"items": [item()] if items is None else items, "withdrawals": [], "rebased": False},
        "expected": expected,
    }


BAND = {"unit": "band", "low": None, "high": None}  # an item whose value is a band

# (case id, changed fields, should it validate?) One passing and one failing case per rule.
CASES = [
    ("metric_name null for eps", {}, True),
    ("metric_name set for eps", {"metric_name": "capex"}, False),
    ("metric_name set for other", {"metric_class": "other", "metric_name": "capex", "adjusted": False}, True),
    ("metric_name null for other", {"metric_class": "other", "metric_name": None}, False),
    ("revenue not adjusted", {"metric_class": "revenue", "adjusted": False}, True),
    ("revenue adjusted", {"metric_class": "revenue", "adjusted": True}, False),
    ("band with unit band", {**BAND, "band": "mid-single-digit growth"}, True),
    ("unit band without band", {**BAND, "band": None}, False),
    ("band without unit band", {"unit": "pct_growth", "band": "mid-single-digit growth"}, False),
    ("combined band", {**BAND, "band": "low-to-mid-single-digit growth"}, True),
    ("unknown band name", {**BAND, "band": "mid single digits"}, False),
    ("'at least' is not a band name", {**BAND, "band": "at least mid-single-digit growth"}, False),
    ("'at least' as pct_growth low (L9)", {"unit": "pct_growth", "low": 4, "high": None}, True),
    ("known prior_band", {"prior_source": "in_release", "prior_band": "high-single-digit growth"}, True),
    ("unknown prior_band", {"prior_source": "in_release", "prior_band": "high single digits"}, False),
    ("unit other with text_value", {"unit": "other", "low": None, "high": None, "text_value": "positive"}, True),
    ("unit other without text_value", {"unit": "other", "low": None, "high": None}, False),
    ("text_value without unit other", {"text_value": "positive"}, False),
    ("point estimate low = high", {"low": 3.0, "high": 3.0}, True),
    ("low > high", {"low": 20.0, "high": 19.5}, False),
    ("prior range", {"prior_source": "in_release", "prior_low": 17.0, "prior_high": 18.0}, True),
    ("prior_low > prior_high", {"prior_source": "in_release", "prior_low": 18.0, "prior_high": 17.0}, False),
    ("open bound, high only (L9)", {"low": None, "high": 18.25}, True),
    ("no low, high, band or text_value", {"low": None, "high": None}, False),
    ("prior with in_release", {"prior_source": "in_release", "prior_low": 17.75, "prior_as_of": "2026-01-27"}, True),
    ("prior_low with source none", {"prior_low": 17.75}, False),
    ("prior_as_of with source none", {"prior_as_of": "2026-01-27"}, False),
    ("section_key 2.02", {"section_key": "2.02"}, True),
    ("section_key 7.01 (out of scope)", {"section_key": "7.01"}, False),
    ("empty section_key", {"section_key": ""}, False),
    ("empty quote", {"quote": ""}, False),
    ("unknown unit", {"unit": "dollars"}, False),
    ("extra field", {"confidence": 0.9}, False),
]


@pytest.mark.parametrize("changes, ok", [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_guidance_item_rules(changes, ok):
    if ok:
        GuidanceItem.model_validate(item(**changes))
    else:
        with pytest.raises(ValidationError):
            GuidanceItem.model_validate(item(**changes))


@pytest.mark.parametrize("name, expected", [
    ("mid-single-digit growth", (4, 6)),
    ("double-digit growth", (10, None)),
    ("low-to-mid-single-digit growth", (1, 6)),
    ("mid-to-high-single-digit growth", (4, 9)),
    ("low-to-mid-single-digit decline", (-6, -1)),  # spans both ends for declines too
])
def test_band_range(name, expected):
    assert band_range(name) == expected


@pytest.mark.parametrize("name", ["mid-to-low-single-digit growth", "low-to-double-digit growth", "Mid-single-digit growth"])
def test_band_range_rejects_other_names(name):
    with pytest.raises(ValueError):
        band_range(name)


@pytest.mark.parametrize("period, ok", [
    ({"type": "quarter", "fiscal_year": 2026, "quarter": 3}, True),
    ({"type": "quarter", "fiscal_year": 2026, "quarter": None}, False),
    ({"type": "fiscal_year", "fiscal_year": 2026, "quarter": None}, True),
    ({"type": "fiscal_year", "fiscal_year": 2026, "quarter": 3}, False),
    ({"type": "other", "fiscal_year": 2028, "quarter": None}, True),  # "2028 targets"
    ({"type": "other", "quarter": None}, False),  # fiscal_year is always required
    ({"type": "fiscal_year", "fiscal_year": 2026, "quarter": None, "month": 1}, False),  # extra field
])
def test_period_rules(period, ok):
    if ok:
        Period.model_validate(period)
    else:
        with pytest.raises(ValidationError):
            Period.model_validate(period)


def test_withdrawal_and_stage_one_output():
    withdrawal = {"scope": "company", "period": {"type": "fiscal_year", "fiscal_year": 2025, "quarter": None},
                  "quote": "suspended its 2025 outlook", "section_key": "EX-99.1"}
    output = StageOneOutput.model_validate({"items": [], "withdrawals": [withdrawal], "rebased": False})
    assert output.withdrawals[0].scope == "company"
    for bad in [{**withdrawal, "quote": ""}, {**withdrawal, "section_key": "8.01"}]:
        with pytest.raises(ValidationError):
            Withdrawal.model_validate(bad)
    with pytest.raises(ValidationError):
        StageOneOutput.model_validate({"items": [], "withdrawals": [], "rebased": False, "direction": "raised"})


@pytest.mark.parametrize("data, ok", [
    (gold(), True),
    (gold(primary_item_index=None, guidance_direction="not_provided", comparable_direction=None), True),
    ({**gold(), "expected": None}, True),  # not labeled yet
    (gold(primary_item_index=1), False),  # only one item
    (gold(primary_item_index=-1), False),
    (gold(items=[], primary_item_index=0), False),
    ({**gold(), "guide_version": "0.2"}, False),
    ({**gold(), "accession": "0000000001-26-1"}, False),
    ({**gold(), "labeler": ""}, False),
    ({**gold(), "notes": "extra field"}, False),
    (gold(guidance_direction="raise"), False),
    (gold(comparable_direction="initiated"), False),
    (gold(confidence=1), False),  # extra field inside expected
])
def test_gold_file_rules(data, ok):
    if ok:
        GoldFile.model_validate(data)
    else:
        with pytest.raises(ValidationError):
            GoldFile.model_validate(data)


def test_constants_match_the_guide():
    assert METRIC_NAMES[0] == "operating_margin" and METRIC_NAMES[-1] == "other"  # C3 rank order
    assert len(BAND_NAMES) == 9
