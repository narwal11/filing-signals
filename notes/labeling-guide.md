# Labeling guide v0.1: guidance_direction

Status: v0.1, 2026-11-24. Reviewed twice. No labels have been made with it yet. Changes since
v0 are listed at the end.

## Scope
- **Unit:** one label per earnings 8-K (one accession number).
- **Text read:** Item 2.02 plus every EX-99.* section of that 8-K. Items 7.01 and 8.01 are
  ignored for this field. Nothing outside the filing is used (calls, websites, unfiled slides).
- **Question answered:** "What did this release do to the company's own forward guidance?"

## Output fields
Each release gets two fields.

**`guidance_direction`** is the primary label. It is the direction of the **primary item**
(rules C3 and C5). This is the label Phase 4 tests.

| Label | Meaning |
|-------|---------|
| `raised` | The primary item's value is higher than the prior guidance for the same item. |
| `lowered` | The primary item's value is lower than the prior guidance for the same item. |
| `maintained` | The primary item's value is equal to the prior guidance. This covers "reaffirms", "continues to expect", narrowing around the same midpoint, and repeating the same numbers without comment. |
| `initiated` | The release gives guidance for a period that had no usable earlier guidance in our data. Examples: the first guidance for a new fiscal year or quarter, guidance brought back after a withdrawal (note "reinstated"), or guidance re-based after a spin-off (note "rebased"). |
| `prior_unknown` | The release is the company's **first release in our data window** and does not state its own prior. We cannot tell `initiated` from a change, so this case is **never** labeled `initiated`. Also used when the only prior is in a unit that cannot be compared (note "unit mismatch"). |
| `withdrawn` | The company withdraws or suspends company-level guidance for a period and gives nothing to replace it. **There are 0 examples in our data, so this class cannot be evaluated.** It is kept so the label set is complete. |
| `not_provided` | The release contains no guidance item. |

**`comparable_direction`** is a secondary field. It is the direction (`raised` / `lowered` /
`maintained`) of the **highest-priority item that has a comparable prior**, searched in the
same order as C3 (rule C8). It is `null` if no item has one.
- When the primary item has a prior, `comparable_direction` equals `guidance_direction`.
- It differs only when the primary item is new. Example: NFLX gives a quarterly EPS forecast
  (always new) plus a full-year revenue range. `guidance_direction` = `initiated`, while
  `comparable_direction` captures the revenue change.

## Pre-declared analysis plan (fixed 2026-11-24, before any returns analysis)
- Metric priority **EPS > revenue > other** and the rest of C3 are fixed now.
- **Phase 4 tests `guidance_direction`.** That is the main hypothesis.
- **`comparable_direction` is only a pre-declared secondary analysis.** It is reported whatever
  the result is, and it is not used in place of the primary result if the primary result is weak.
- Why: picking the definition or the field that gives the best backtest after seeing returns is
  data snooping. The results would then not hold out of sample.

## Two-stage design
1. **LLM (stage 1)** reads one release and extracts *guidance items* plus two release-level
   fields. It never outputs a direction.
2. **Code (stage 2)** computes both fields from those items, the earlier releases' items, and
   the release order. Stage 2 is deterministic and has unit tests (see Worked examples).

Why: the LLM does the reading and code applies the rules. Any error can then be traced to one
of two places: wrong items (stage 1) or a wrong rule (stage 2).

### Stage 1 output (per release)

```
{
  "items": [ GuidanceItem, ... ],          # empty list if the release has no guidance
  "withdrawals": [ {"scope": "company" | "segment", "period": Period, "quote": str} ],
  "rebased": bool                           # release says guidance was recast for a spin-off,
                                            # acquisition close or restatement
}
```

| Field | Values | Notes |
|-------|--------|-------|
| `metric` | str | Name as written in the release, e.g. "adjusted diluted EPS". |
| `metric_class` | `eps` \| `revenue` \| `other` | Revenue includes net sales, organic revenue and comparable sales. Everything else (margins, opex, capex, tax rate, unit growth, NCO ratio, operating leverage) is `other`. |
| `adjusted` | bool | True for non-GAAP adjusted / core / comparable EPS. False for GAAP or reported. Always false for revenue. |
| `basis` | `ex_fx_or_mna` \| `reported` | `ex_fx_or_mna` = constant currency, operational, organic, comparable or FX-neutral. |
| `scope` | `company` \| `segment` | Segment- or product-level guidance is `segment`. |
| `period` | `{"type": "fiscal_year" \| "quarter" \| "other", "fiscal_year": int, "quarter": int \| null}` | Uses the company's own fiscal labels. |
| `low`, `high` | number \| null | Point estimate: low = high. "At least X": low = X, high = null. "Up to X": low = null, high = X. |
| `unit` | `usd` \| `usd_per_share` \| `pct_growth` \| `pct` \| `bps` \| `band` \| `other` | |
| `band` | band name (table below) \| null | Only when `unit` = `band`. |
| `prior_low`, `prior_high`, `prior_band` | number / band \| null | Only filled when the release itself states the prior. |
| `prior_source` | `in_release` \| `none` | |
| `quote` | str | An exact substring of the section text. It becomes the citation. |

### Band mapping (growth bands → % growth range)
Code maps every band to a `pct_growth` range, so bands and numbers can be compared. Declines
mirror growth with negative values.

| Band | low | high | value (midpoint) |
|------|-----|------|------------------|
| double-digit decline | null | -10 | -10 (open bound) |
| high-single-digit decline | -9 | -7 | -8 |
| mid-single-digit decline | -6 | -4 | -5 |
| low-single-digit decline | -3 | -1 | -2 |
| approximately flat / even | 0 | 0 | 0 |
| low-single-digit growth | 1 | 3 | 2 |
| mid-single-digit growth | 4 | 6 | 5 |
| high-single-digit growth | 7 | 9 | 8 |
| double-digit growth | 10 | null | 10 (open bound) |

- A combined band spans both ends. "Low-to-mid-single-digit" = 1 to 6, value 3.5.
- "At least mid-single-digit" = low 4, high null.
- A level band that is not about growth (e.g. "mid-to-high 40% range" margin) is not in this
  table. It is extracted with `unit` = `other`, and its text is kept.

## Rules for the LLM (stage 1)

L1. **A guidance item is** a forward-looking statement by the company that gives a named metric
    for a specific **future** period, with a number, a range or a growth band.

L2. **These are not items:**
- Safe-harbor / forward-looking-statement boilerplate.
- Results compared to old guidance. AMD 0000002488-22-000163: "Preliminary third quarter
  revenue of approximately $5.6 billion, lower than prior outlook of $6.7 billion" is a miss,
  not a guidance cut.
- Estimates for a period that has already ended. In the same AMD release, "Third quarter
  revenue is expected to be approximately $5.6 billion" is a preliminary result, not guidance.
- Macro "outlook" in bank reserve text. BAC 0000070858-21-000004: "reserve release ... due
  to the improved macroeconomic outlook".
- Tone with no number. AMD 0000002488-26-000188: "we expect growth to accelerate further in
  the fourth quarter". That release's numeric "Current Outlook" section *is* extracted.
- Pointers to guidance given elsewhere:
  - MSFT 0001193125-26-436122: "Microsoft will provide forward-looking guidance in connection
    with this quarterly earnings announcement on its earnings conference call and webcast."
  - GS 0000886982-26-000529 says the call will discuss "outlook".
  - CVX 0000093410-26-000196 points to a "Sensitivities and Forward Guidance" document on its
    website.

L3. **Headline verbs are not values.** "Raises", "Updates" and "Narrows" are ignored. The
    numbers are extracted from the body or table. ("Updates" was a cut at HD in 2023-05 and at
    PEP in 2025-04. "Narrows" left the midpoint unchanged at HD in 2023-11.)

L4. **One item per stated variant.** When a release gives both reported and constant-currency
    versions, or both adjusted and GAAP, all of them are extracted. The LLM does not choose.

L5. **Prior values come only from the release text.** They are filled only when the text states
    the prior value: "previously", "prior outlook of", "versus our previous guidance of", or a
    prior/original column. Otherwise `prior_source` = `none`. Prior values are never inferred:
    "raised by $1.5 billion at the midpoint" does not fill them.

L6. **Withdrawals.** Each "withdraws", "suspends" or "no longer provides" is recorded with its
    scope. This includes a withdrawal the release says happened since the last earnings release:
    - UNH 0000731766-25-000228: "On May 13, 2025, UnitedHealth Group suspended its 2025
      outlook" → company scope, FY2025.
    - JNJ 0000200406-22-000038: "suspending COVID-19 Vaccine sales guidance, with no impact to
      adjusted operational earnings per share guidance" → segment scope.

L7. **`rebased` = true** only when the release says the guidance was recast for a structural
    change. JNJ 0000200406-23-000091 is an example: "providing updated financials and 2023
    guidance following completion of the Kenvue Separation".

## Rules for code (stage 2)

Inputs: every release for one ticker, sorted by `accepted_at`, each with its stage 1 output.

```
C1  if a withdrawal with scope = company exists for period P
       and the release has no company item for P          -> withdrawn
C2  candidates = items with scope = company
    if candidates is empty: candidates = segment items, each treated as metric_class = other
    if candidates is empty                                 -> not_provided

C3  GROUP candidates by (metric_class, period), plus the lowercased metric text when
    metric_class = other. Order the groups by:
      1. metric_class rank: eps = 0, revenue = 1, other = 2
      2. period rank: fiscal_year groups, lowest fiscal_year first;
                      then quarter groups, lowest (fiscal_year, quarter) first;
                      then other
      3. first appearance in the release
    The primary group is the first group.
    Within a group, order the VARIANTS: adjusted = true first, then basis = ex_fx_or_mna first,
    then order of appearance.

C4  prior(variant):
      if prior_source = in_release: use the variant's own prior_* values
      else if the release has rebased = true: none
      else if the release lists a company withdrawal for this period (L6): none   ("reinstated")
      else: the item with the same key (group key + adjusted + basis) in the MOST RECENT
            EARLIER release that has one. If an earlier release has several items with the
            same key, match the n-th with the n-th, in order of appearance.
    comparable(a, b): same unit, or one is band and the other pct_growth.

C5  For the primary group, walk its variants in order:
      the first variant with a comparable prior -> primary item; go to C6
    If no variant has a comparable prior:
      if this is the company's first release in our window -> prior_unknown
      elif some variant had a prior, but not comparable    -> prior_unknown, note "unit mismatch"
      elif the release has rebased = true                  -> initiated, note "rebased"
      elif reinstated (C4)                                 -> initiated, note "reinstated"
      else                                                 -> initiated

C6  value(x): bands are mapped to their range first (band mapping table);
              (low + high) / 2 if both are set, else whichever bound is set
    Within-band rule: if exactly one side is a band and the other side's value lies inside
    the band's range (inclusive)                           -> maintained
    Otherwise compare value(new) with value(prior), both rounded to 4 decimals:
      higher -> raised     lower -> lowered     equal -> maintained
    unit = other with text values: equal text -> maintained, otherwise not comparable

C7  mixed = true when another company-level eps or revenue item with a comparable prior moved
    in the opposite direction (raised vs lowered).

C8  comparable_direction: walk ALL groups in C3 order, and the variants inside each group in
    order. The first variant with a comparable prior gives the direction (C6). If there is
    none, the field is null. not_provided and withdrawn releases get null.
```

Also stored for each label: the primary item, the prior it was compared with, where that prior
came from (`in_release` / `previous_release`), the note, and `mixed`.

### What the rules mean
1. **Metric priority is fixed** (see Pre-declared analysis plan). Several EPS variants of the
   same period form one group. If the preferred variant is new, the code falls back to a variant
   in the same group that has a prior. Example: HD added adjusted EPS in 2024-08, and the label
   then comes from GAAP diluted EPS. The label never falls back to another metric or period;
   that is what `comparable_direction` is for.
2. **Full-year comes before quarterly within a metric.** Companies that only guide the next
   quarter (AMZN, NVDA, AMD, INTC; META for revenue) get `initiated` every quarter. For them,
   `comparable_direction` often still has a value (e.g. a full-year tax rate or expense range).
3. **Ranges are compared by midpoint. Any change counts; there is no tolerance in v0.1.**
   Narrowing around the same midpoint is `maintained`.
4. **Currency and M&A:** within a group, the ex-FX / organic variant is preferred (C3 variant
   order).
5. **Segment guidance** is used only when there is no company guidance (C2).
6. **Direction is numeric, not good or bad news.** Lower expense guidance is `lowered`.
7. **Prior lookup** goes back to the most recent earlier release with the same key, not only
   the release right before. A quarter with no guidance in between would otherwise make the
   next update look like `initiated`.

## Worked examples (future stage-2 unit tests)
How to use this table: each test hand-builds the stage 1 items from the quoted text, runs stage
2, and checks both fields. All numbers below were read from `data/filings.jsonl`.

| # | Ticker, accession | Expected `guidance_direction` | Expected `comparable_direction` | Why (primary item vs prior) |
|---|-------------------|-------------------------------|-------------------------------|-----------------------------|
| 1 | PEP 0000077476-21-000041 | raised | raised | FY2021 core cc EPS 11% vs "high-single-digit" (7-9, value 8), prior in release |
| 2 | PEP 0000077476-23-000060 | raised | raised | FY2023 core cc EPS 13% vs 12%, prior in release. The initial 2024 outlook ranks later (higher fiscal year). |
| 3 | PFE 0000078003-25-000149 | raised | raised | FY2025 adj EPS $3.00-3.15 (3.075) vs $2.90-3.10 (3.00) in 0000078003-25-000136 |
| 4 | WMT 0000104169-24-000131 | raised | raised | FY25 adj EPS $2.35-2.43 (2.39) vs $2.23-2.37 (2.30), prior column in release. The new Q3 guidance ranks after FY. |
| 5 | JNJ 0000200406-22-000081 | raised | raised | FY2022 adj operational EPS $10.70-10.75 (10.725) vs $10.65-10.75 (10.70), prior in release. The operational variant beats reported adj EPS. |
| 6 | PEP 0000077476-25-000022 | lowered | lowered | FY2025 core cc EPS "approximately even" (0) vs "mid-single-digit" (5), prior in release |
| 7 | HD 0000354950-23-000110 | lowered | lowered | FY2023 diluted EPS -7% to -13% (-10) vs "mid-single digits" decline (-4 to -6; -10 is outside the band) from 0000354950-23-000025. Sales also lowered (flat → -2% to -5%). `mixed` = false. |
| 8 | HD 0000354950-24-000189 | lowered, `mixed` = true | lowered | Adj EPS (-1% to -3%) has no prior, so the GAAP diluted EPS variant is used: -2% to -4% (-3) vs +1% in 0000354950-24-000118. Total sales were raised (SRS acquisition). |
| 9 | HD 0000354950-23-000228 | maintained | maintained | FY2023 diluted EPS -9% to -11% vs -7% to -13% (both -10). Narrowed. |
| 10 | JNJ 0000200406-22-000063 | maintained | maintained | Adj operational EPS $10.65-10.75 vs $10.60-10.80 (both 10.70), prior in release. Narrowed. |
| 11 | JNJ 0000200406-22-000038 | maintained | maintained | Adj operational EPS $10.60-10.80 in both columns. The COVID-19 vaccine withdrawal is segment scope. |
| 12 | PEP 0000077476-25-000046 | maintained | maintained | Core cc EPS "approximately even" vs the same in 0000077476-25-000022. The reported-FX core EPS variant (-1.5% vs -3%) is not used, because the ex-FX variant has a prior. |
| 13 | DIS 0001744489-26-000056 | maintained | maintained | Adj EPS growth ~12% (excluding 53rd week) and ~16% (including) vs the same in 0001744489-26-000036. These are two same-key items, matched n-th to n-th. |
| 14 | HD 0000354950-22-000025 | initiated | null | First FY2022 guidance. No earlier HD release has FY2022 items. |
| 15 | NVDA 0001045810-26-000073 | initiated | maintained | Q3 FY2027 revenue is new. Comparable: FY2027 tax rate 16.0-18.0% vs 16.0-18.0% in 0001045810-26-000051. |
| 16 | META 0001326801-22-000054 | initiated | lowered | Q2 2022 revenue is new. Comparable: FY2022 total expenses $87-92B vs $90-95B, prior in release. |
| 17 | NFLX 0001065280-26-000211 | initiated | maintained | Q3 2026 diluted EPS forecast is new. Comparable: FY2026 revenue $51.0-51.4B (51.2) vs $50.7-51.7B (51.2) in 0001065280-26-000137. |
| 18 | UNH 0000731766-25-000228 | initiated, note "reinstated" | null | The release says the 2025 outlook was suspended on 2025-05-13, so the April items (0000731766-25-000123) are not used. |
| 19 | PEP 0000077476-21-000009 | prior_unknown | null | First PEP release in our window. It gives 2021 guidance with no stated prior. |
| 20 | JNJ 0000200406-21-000006 | prior_unknown | null | First JNJ release in our window, same situation. |
| 21 | MSFT 0001193125-26-436122 | not_provided | null | Guidance is only on the call. |
| 22 | AAPL 0000320193-26-000024 | not_provided | null | No forward-looking numbers. |
| 23 | AMD 0000002488-22-000163 | not_provided | null | A preliminary estimate for an ended quarter is not guidance (L2). |

No real release exercises `withdrawn` or "unit mismatch". These two cases need synthetic test
items:
- a company withdrawal of FY guidance with no replacement → `withdrawn`;
- a prior in `usd` with a new value in `pct_growth` → `prior_unknown`, note "unit mismatch".

## Rough frequency across our companies (regex scan, NOT hand labels)
These numbers come from a keyword scan of headlines and EX-99 text, plus spot reads of 587
releases. The 22 XOM releases added in round 4 (609 in all) were scanned separately. Expect
errors of ±10 points.

| Group | Tickers | Releases | Typical label |
|-------|---------|----------|---------------|
| No guidance in the release | AAPL, GOOGL, COST, MSFT (call only), JPM, GS, CVX (website document) | ~172 | `not_provided` |
| Mostly no guidance; a few "other" items in slides (expense, NCO, operating leverage) | BAC | 25 | mostly `not_provided` |
| Next quarter only | AMZN, NVDA, AMD, INTC | ~99 | `initiated` |
| Next-quarter revenue plus full-year cost items | META | 24 | `initiated` |
| Full-year guidance, direction in the headline | HD, PEP, KO, PFE, JNJ, WMT, UNH | ~171 | mostly `raised` / `maintained`; `initiated` in Q4; some `lowered` hidden behind "Updates" |
| Full-year "other" items only: MCD (unit growth, SG&A, margin), XOM (capex, e.g. "full-year cash capital expenditures of $27 billion to $29 billion, consistent with previous guidance") | MCD, XOM | 48 | `initiated` in Q4, otherwise mostly `maintained`; XOM often `not_provided` |
| Started guiding during the window | DIS (from ~2024), NKE (recent), NFLX (quarterly forecast plus annual range) | ~71 | mixed |

Approximate overall shares:
- `not_provided` ~35%
- `initiated` ~30%
- `raised` ~15%
- `maintained` ~12%
- `lowered` ~5%
- `prior_unknown` ~3% (at most one per guiding company)
- `withdrawn` 0%

`comparable_direction` was not estimated.

**XOM CIK change (fixed in RESULTS round 4):** on 2026-07-01, Exxon Mobil Corporation (CIK
34088) completed a redomiciliation reorganization, and ExxonMobil Holdings Corporation (CIK
2115436) became the successor registrant. `cik_history.csv` now maps XOM to both CIKs with date
windows, so all 24 XOM earnings releases are in the data.
- For stage 2, "the company's releases" means all releases for the **ticker**, across both
  CIKs. Otherwise the first 2115436 release (2026-07-31) would wrongly count as XOM's first
  release in the window (`prior_unknown`).

## Notes for Phase 3 (hand labels)
- **Stratify the hand-label sample by predicted class**, with a fixed quota per class.
  `raised` + `lowered` are only about 20% of releases, so a uniform sample would contain few of
  them.
- **The sample must include releases predicted `not_provided`, `initiated` and
  `prior_unknown`.** A raise or cut that the pipeline missed is hidden in those strata. Without
  them we can measure precision (are predicted raises real?), but not recall (how many real
  raises did we catch?).
  - To estimate recall for `raised`: count the true raises found in each stratum, weight each
    count by its stratum's share of all releases, and divide the correctly predicted raises by
    that weighted total.
  - Do the same for `lowered`.
- Report accuracy per class, and re-weight by the class shares to get the overall accuracy.
- `withdrawn` has no examples and cannot be evaluated. Say so in the results instead of
  reporting a number.
- A hand label records the primary item and the prior it was compared with. A disagreement can
  then be traced to stage 1 (wrong items) or stage 2 (a wrong rule).

## Known limitations
- If a period's guidance started before our window and the first in-window release does not
  mention it, a later update is labeled `initiated` instead of a direction (C5 only covers the
  first release).
- If stage 1 misses an item in an earlier release, stage 2 can label a later update `initiated`.
- A withdrawal made outside an earnings release is only seen if a later release mentions it (L6).
- Quarterly-only guiders always get `initiated`, so ~20% of releases carry no primary direction.
- Numbers near a band edge are coarse. "Low-single-digit" (1-3) vs a new 3.5% counts as `raised`.

## Changelog
- **v0.1, data update (2026-11-24):** XOM's 22 older releases added (RESULTS round 4); XOM moved
  to the full-year "other" group; stage 2 groups releases by ticker across CIKs.
- **v0.1 (2026-11-24)**
  - Band ↔ `pct_growth` mapping and the within-band rule (fixes HD 0000354950-23-000110, which
    v0 would have labeled `prior_unknown`).
  - New `comparable_direction` field and the pre-declared analysis plan.
  - C5 notes "rebased" / "reinstated".
  - Phase 3 recall strata.
  - Worked examples table.
  - Fixes found while building the table:
    - C3/C5 now group variants of one metric and period, so a newly added variant no longer
      makes the label `initiated` (HD 0000354950-24-000189).
    - L6/C4 treat guidance as reinstated after a withdrawal that the release mentions (UNH
      0000731766-25-000228).
    - L2 now excludes estimates for ended periods (AMD 0000002488-22-000163).
    - Same-key items are matched n-th to n-th (DIS 0001744489-26-000056).
- **v0 (2026-11-24):** first draft.
