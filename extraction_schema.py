"""The stage 1 output schema (notes/labeling-guide.md v0.3, "Stage 1 output") and the gold file.

One schema validates both:
  - the hand-written gold files in gold/<ACCESSION>.json (checked by scripts/check_gold.py), and
  - the LLM's stage 1 output (Part 10).
So a gold file and an LLM answer can always be compared field by field.

Every model forbids extra fields: a misspelled field name is an error, not silently ignored.
Each validator cites the guide rule it enforces.
"""

import re
from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# Allowed values, from the guide's stage 1 table. Kept as module constants so other code
# (stage 2, the prompt) can reuse them.
MetricClass = Literal["eps", "revenue", "other"]
MetricName = Literal[
    "operating_margin", "gross_margin", "operating_expenses", "sga", "tax_rate", "capex", "unit_growth", "other",
]
Basis = Literal["ex_fx_or_mna", "reported"]
Scope = Literal["company", "segment"]
PeriodType = Literal["fiscal_year", "quarter", "other"]
Unit = Literal["usd", "usd_per_share", "pct_growth", "pct", "bps", "band", "other"]
PriorSource = Literal["in_release", "none"]
Direction = Literal["raised", "lowered", "maintained", "initiated", "prior_unknown", "withdrawn", "not_provided"]
ComparableDirection = Literal["raised", "lowered", "maintained"]

METRIC_CLASSES = get_args(MetricClass)
METRIC_NAMES = get_args(MetricName)  # in C3 rank order (D2)
BASES = get_args(Basis)
SCOPES = get_args(Scope)
PERIOD_TYPES = get_args(PeriodType)
UNITS = get_args(Unit)
PRIOR_SOURCES = get_args(PriorSource)
DIRECTIONS = get_args(Direction)
COMPARABLE_DIRECTIONS = get_args(ComparableDirection)

# Band name -> (low, high) in % growth, from the band mapping table. None = open bound.
BANDS = {
    "double-digit decline": (None, -10),
    "high-single-digit decline": (-9, -7),
    "mid-single-digit decline": (-6, -4),
    "low-single-digit decline": (-3, -1),
    "approximately flat / even": (0, 0),
    "low-single-digit growth": (1, 3),
    "mid-single-digit growth": (4, 6),
    "high-single-digit growth": (7, 9),
    "double-digit growth": (10, None),
}
BAND_NAMES = tuple(BANDS)
SIZES = ("low", "mid", "high")  # the order <lower> and <upper> must follow in a combined band
COMBINED_BAND_RE = re.compile(r"^(low|mid|high)-to-(low|mid|high)-single-digit (growth|decline)$")


def band_range(name: str) -> tuple[float | None, float | None]:
    """(low, high) in % growth for a band name. Raises ValueError for an unknown name."""
    if name in BANDS:
        return BANDS[name]
    # Combined bands (v0.3 clarification): "<lower>-to-<upper>-single-digit growth|decline",
    # from the smaller low to the larger high of the two bands ("low-to-mid ... growth" = 1 to 6).
    match = COMBINED_BAND_RE.match(name)
    if match:
        lower, upper, direction = match.groups()
        if SIZES.index(lower) < SIZES.index(upper):
            low_a, high_a = BANDS[f"{lower}-single-digit {direction}"]
            low_b, high_b = BANDS[f"{upper}-single-digit {direction}"]
            return min(low_a, low_b), max(high_a, high_b)
    raise ValueError(f"{name!r} is not a band name (band mapping table)")


def in_scope_section(key: str) -> str:
    """Scope: only Item 2.02 and the EX-99.* exhibits are read, so quotes come only from them."""
    if key != "2.02" and not key.startswith("EX-99"):
        raise ValueError(f"section_key {key!r} is outside the scope (2.02 or EX-99.*)")
    return key


NonEmptyStr = Annotated[str, Field(min_length=1)]
SectionKey = Annotated[str, Field(min_length=1), AfterValidator(in_scope_section)]  # D8 + Scope


class Strict(BaseModel):
    """Base for every model here: unknown fields are an error."""
    model_config = ConfigDict(extra="forbid")


class Period(Strict):
    type: PeriodType
    fiscal_year: int  # for type = "other": the last fiscal year the period covers (v0.3 clarification)
    quarter: int | None

    @model_validator(mode="after")
    def quarter_only_for_quarters(self):
        # Stage 1 table, `period`: quarter is an int for a quarter, null otherwise.
        if (self.type == "quarter") != (self.quarter is not None):
            raise ValueError("quarter must be set if and only if type is 'quarter'")
        return self


class GuidanceItem(Strict):
    metric: str
    metric_class: MetricClass
    metric_name: MetricName | None
    adjusted: bool
    basis: Basis
    scope: Scope
    period: Period
    low: float | None
    high: float | None
    unit: Unit
    band: str | None
    text_value: NonEmptyStr | None  # v0.3 clarification: the value of a unit = "other" item
    column: str | None
    prior_low: float | None  # in the item's own unit (L5, v0.3 clarification)
    prior_high: float | None
    prior_band: str | None
    prior_source: PriorSource
    prior_as_of: date | None
    quote: NonEmptyStr  # D8: the citation, an exact substring of the section
    section_key: SectionKey

    @model_validator(mode="after")
    def follow_the_guide(self):
        # metric_name (v0.3, D2): only for metric_class = other; null otherwise.
        if (self.metric_class == "other") != (self.metric_name is not None):
            raise ValueError("metric_name must be set if and only if metric_class is 'other'")
        # adjusted: "Always false for revenue."
        if self.metric_class == "revenue" and self.adjusted:
            raise ValueError("adjusted must be false for revenue")
        # band: "Only when unit = band." Names come from the band mapping table.
        if (self.unit == "band") != (self.band is not None):
            raise ValueError("band must be set if and only if unit is 'band'")
        for name in (self.band, self.prior_band):
            if name is not None:
                band_range(name)  # raises ValueError for an unknown name
        # text_value (v0.3 clarification): required when unit = other, null otherwise (C6).
        if (self.unit == "other") != (self.text_value is not None):
            raise ValueError("text_value must be set if and only if unit is 'other'")
        # low / high: a range; a point estimate has low = high; L9 open bounds leave one null.
        if self.low is not None and self.high is not None and self.low > self.high:
            raise ValueError("low must not be greater than high")
        if self.prior_low is not None and self.prior_high is not None and self.prior_low > self.prior_high:
            raise ValueError("prior_low must not be greater than prior_high")
        # L1: an item has "a number, a range or a growth band" (or, for unit = other, a text value).
        if all(v is None for v in (self.low, self.high, self.band, self.text_value)):
            raise ValueError("an item needs at least one of low, high, band or text_value")
        # prior_*: "Only filled when the release itself states the prior" (L5).
        has_prior = any(v is not None for v in (self.prior_low, self.prior_high, self.prior_band, self.prior_as_of))
        if has_prior and self.prior_source != "in_release":
            raise ValueError("prior_low, prior_high, prior_band and prior_as_of need prior_source 'in_release'")
        return self


class Withdrawal(Strict):
    scope: Scope
    period: Period
    quote: NonEmptyStr
    section_key: SectionKey  # v0.3 clarification: withdrawals cite one section too (D8)


class StageOneOutput(Strict):
    items: list[GuidanceItem]  # empty if the release has no guidance
    withdrawals: list[Withdrawal]
    rebased: bool  # L7


class Expected(Strict):
    """The hand label: what stage 2 should compute from the extraction."""
    guidance_direction: Direction
    comparable_direction: ComparableDirection | None
    mixed: bool
    note: str | None
    primary_item_index: int | None  # index into extraction.items
    prior_accession: str | None


class GoldFile(Strict):
    accession: str = Field(pattern=r"^\d{10}-\d{2}-\d{6}$")
    labeler: NonEmptyStr
    guide_version: Literal["0.3"]
    extraction: StageOneOutput
    expected: Expected | None  # null until the release is labeled

    @model_validator(mode="after")
    def primary_item_exists(self):
        # The primary item is one of this release's items.
        index = self.expected.primary_item_index if self.expected else None
        if index is not None and not 0 <= index < len(self.extraction.items):
            raise ValueError(f"primary_item_index {index} is not an index into extraction.items")
        return self
