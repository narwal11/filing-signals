# Labeling guide v0.3: guidance_direction

Status: v0.3, 2026-12-07. v0.2 was tested on 5 hand labels (`notes/hand-labels-v0.md`; results
under "Hand-label check of v0.1" below). v0.3 records decisions made before any LLM extraction
or returns data. Changes by version are listed at the end.

## Labeler checklist (one page)
Read the text from the database (`sections.text`) or `data/filings.jsonl`, **not the browser**.
Some releases are page images in the browser (UNH), but the stored text layer is complete.
Copy quotes from the stored text, where table cells are separated by " | " (T1).

1. **Find the items** (L1-L4, T1-T3). Search Item 2.02 and every EX-99.* section, including
   the supplemental EX-99.2 (MCD's "Outlook" is only there). Search for: `outlook`, `guidance`,
   `expect`, `anticipate`, `forecast`, `full year`, `fiscal`, `continue to`, `project`,
   `previously`, `prior`, `unchanged`.
   - ⚠️ **A results table is not guidance.** "Q2 2026 vs Q2 2025 EPS" compares past periods (MCD
     0000063908-26-000067). It is neither a current value nor a prior (L2).
   - ⚠️ **Tables mix actuals and forecasts.** Only the forecast/outlook column counts (T2).
   - "Unchanged" in a table cell means "same as the prior column": copy those values (T3).
   - Periods use the company's own fiscal labels: WMT's "FY27" is `fiscal_year` 2027 (L8).
   - If nothing qualifies → `not_provided`. Stop.
2. **Pick the primary group** (C3): EPS > revenue > other; within that, the current fiscal year
   > next fiscal year > next quarter. "Other" items are ranked by `metric_name` first:
   operating_margin > gross_margin > operating_expenses > sga > tax_rate > capex > unit_growth
   > other (v0.3, D2).
3. **Pick the variant and its prior** (C3, C4):
   - Variant order: adjusted first, then ex-FX/organic.
   - Prior = the same item in the **most recent earlier release** for this ticker in our data.
     The prior stated in the release is only a fallback (C4, rule 8).
   - ✅ **Check the previous release's date:** it should be about one quarter before this one;
     **warn if the gap is outside 45-125 days** (v0.3), and it must be a different accession.
     (Labeling the wrong filing was a real mistake in the hand-label test.)
   - Compare `prior_as_of` with the earlier release's date in **America/New_York** (C4).
   - Priors can hide in summary bullets, not only in outlook sections or tables. NFLX
     0001065280-26-000137: "We continue to project 2026 revenue of $50.7-$51.7B" is in the
     first bullet.
   - No prior: is this the company's first release in our window? → `prior_unknown`. Else
     → `initiated`, with note "rebased" / "reinstated" if one applies (C5).
4. **Compare** (C6): midpoint vs midpoint. An open bound (">", "at least") counts as its
   bound. Bands use the band table. Write `mixed` if another EPS/revenue item moved the
   other way (C7).
5. **`comparable_direction`** (C8): if the primary item had no prior, find the
   highest-priority item that has one, and compare it the same way. Otherwise copy the label.
6. **Record:** label, primary item, prior + its source accession, quote(s) from the stored
   text, notes.

## Scope
- **Unit:** one label per earnings 8-K (one accession number).
- **Text read:** Item 2.02 plus every EX-99.* section of that 8-K. Items 7.01 and 8.01 are
  ignored for this field. Nothing outside the filing is used (calls, websites, unfiled slides).
- **Question answered:** "What did this release do to the company's own forward guidance?"
- **Dataset (v0.3, 2026-12-07):** frozen at RESULTS round 6 (1,204 filings). Filings released
  after round 6 (7 so far) are an out-of-sample holdout: they are run once, with the frozen
  pipeline, at the end.
- **Population (v0.3, 2026-12-07):** the 609 earnings 8-Ks minus the 1 SEC metadata mismatch
  (PFE 2023-12-14) = **608 releases**. Preliminary-results releases stay in (`not_provided`,
  worked example 23).

## Output fields
Each release gets two fields.

**`guidance_direction`** is the primary label. It is the direction of the **primary item**
(rules C3 and C5). This is the label Phase 4 tests.

| Label | Meaning |
|-------|---------|
| `raised` | The primary item's value is higher than the prior guidance for the same item. |
| `lowered` | The primary item's value is lower than the prior guidance for the same item. |
| `maintained` | The primary item's value is equal to the prior guidance. This covers "reaffirms", "continues to expect", "unchanged", narrowing around the same midpoint, and repeating the same numbers without comment. |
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
- The v0.2 change to the prior source (C4) was made on 2026-11-26, from 5 hand labels and
  before any returns were computed, so it does not break this plan.
- The v0.3 changes (C3 "other" ordering, dev split, dataset freeze, keyword baseline) were fixed
  on 2026-12-07, before any LLM output or returns.
- **Keyword baseline (pre-declared secondary comparison, 2026-12-07).** A rule-based classifier
  using headline and body verbs (raises / increases, reaffirms / maintains / unchanged, lowers /
  reduces, updates) predicts `guidance_direction` and is scored on the same Phase 3 labels as the
  pipeline. Its exact word lists are fixed before the Phase 3 labels are seen.

### Phase 4 draft (2026-12-07)
The event window, the benchmark and the statistical test will be fixed in writing before any
price data is downloaded.

Power analysis (committed 2026-12-08): before any price data is downloaded, the
pre-registration states the minimum detectable effect (MDE) for the primary comparison, given
the expected number of releases per class (about 30 lowered) and a stated return volatility
assumption. A null result is reported with that MDE, as 'effects smaller than X could not be
detected', not as 'no effect'. The test measures the reaction in a short window around the
release, not post-announcement drift.

## Dev set and test set (2026-12-07)
- **Dev set** (clarified 2026-12-07, stricter than the first v0.3 wording): every accession
  mentioned in this guide or in notes/hand-labels-v0.md (all were read while designing), plus 20
  releases drawn at random (seed 20261207) from the rest of the population, plus the previous
  release of each random pick (its prior is extracted during tuning too). The list is
  notes/dev-set.csv, made by scripts/make_dev_set.py.
- Prompt and rule tuning may only look at dev releases.
- The **Phase 3 test sample** is drawn after the prompt and rules are frozen, and it excludes
  every dev release.
- The dev list will be written to `notes/dev-set.csv` in Part 7.
- After the freeze (2026-12-07), the guide and notes may cite only releases in
  notes/dev-set.csv. Citing a test-pool release would contaminate it. make_dev_set.py is not
  re-run with --force.

## Gold files (dev set)
- One hand-written file per labeled dev release: `gold/<ACCESSION>.json`, tracked by git. Only
  releases in notes/dev-set.csv get one.
- Format, validated by `extraction_schema.GoldFile` (the same schema checks the LLM's stage 1
  output):

```
{
  "accession": str,
  "labeler": str,
  "guide_version": "0.3",
  "extraction": { "items": [...], "withdrawals": [...], "rebased": bool },   # Stage 1 output, below
  "expected": null | {                     # null until the release is labeled
    "guidance_direction": one of the 7 labels,
    "comparable_direction": "raised" | "lowered" | "maintained" | null,
    "mixed": bool,
    "note": str | null,
    "primary_item_index": int | null,      # index into extraction.items
    "prior_accession": str | null
  }
}
```

- Start a file: `python scripts/check_gold.py --new <ACCESSION>` (dev releases only; an existing
  file is never overwritten).
- Check every file: `python scripts/check_gold.py`. Errors: not a dev release, schema invalid
  (strict: numbers must be JSON numbers and booleans `true` / `false`), quote not an exact
  substring of its `section_key` section, quote found more than once (ambiguous, D8), file name
  not matching the accession. Exit code 1 if any file has an error. A valid file with
  `expected` = null is listed as UNLABELED, not OK; the summary counts labeled and unlabeled
  files.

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
  "withdrawals": [ {"scope": "company" | "segment", "period": Period, "quote": str,
                    "section_key": str} ],     # section_key: v0.3 clarification, 2026-12-07
  "rebased": bool                           # release says guidance was recast for a spin-off,
                                            # acquisition close or restatement
}
```

| Field | Values | Notes |
|-------|--------|-------|
| `metric` | str | Name as written in the release, e.g. "adjusted diluted EPS". |
| `metric_class` | `eps` \| `revenue` \| `other` | Revenue = the company's own revenue, net sales, organic revenue or comparable sales. Everything else is `other`: margins, opex, capex, tax rate, unit growth, NCO ratio, operating leverage, and also contributions to *Systemwide* sales (MCD), which include franchisees' sales. |
| `metric_name` (v0.3) | `operating_margin` \| `gross_margin` \| `operating_expenses` \| `sga` \| `tax_rate` \| `capex` \| `unit_growth` \| `other` \| null | Only for `metric_class` = `other`; null otherwise. C3 groups and orders "other" items by this field, in this list's order. |
| `adjusted` | bool | True for non-GAAP adjusted / core / comparable EPS. False for GAAP or reported. Always false for revenue. |
| `basis` | `ex_fx_or_mna` \| `reported` | `ex_fx_or_mna` = constant currency, operational, organic, comparable or FX-neutral. |
| `scope` | `company` \| `segment` | Segment- or product-level guidance is `segment`. |
| `period` | `{"type": "fiscal_year" \| "quarter" \| "other", "fiscal_year": int, "quarter": int \| null}` | Uses the company's own fiscal labels (L8). `fiscal_year` is always required; for `type` = `other` it is the last fiscal year the period covers, e.g. "2028 targets" → 2028 (v0.3 clarification, 2026-12-07). |
| `low`, `high` | number \| null | Point estimate: low = high. Open bounds: see L9. |
| `unit` | `usd` \| `usd_per_share` \| `pct_growth` \| `pct` \| `bps` \| `band` \| `other` | |
| `band` | band name (table below) \| null | Only when `unit` = `band`. |
| `text_value` (v0.3 clarification, 2026-12-07) | str \| null | Required when `unit` = `other` (the value as written, compared as text in C6); null otherwise. |
| `column` (new) | str \| null | For a table value: the header of its column, e.g. "Q3'26 Forecast" (T2). |
| `prior_low`, `prior_high`, `prior_band` | number / band \| null | Only filled when the release itself states the prior. |
| `prior_source` | `in_release` \| `none` | |
| `prior_as_of` (new) | date \| null | The date the release gives for its prior, e.g. "As of January 27, 2026" → 2026-01-27; "Original from 2.19.2026" → 2026-02-19. |
| `quote` | str | An exact substring of the stored section text, table separators included (T1). It becomes the citation. The quote must be unique within its section (v0.3); if it is not, stage 1 extends it. |
| `section_key` (v0.3) | str | The `sections.key` of the section the quote comes from, e.g. "2.02" or "EX-99.1". |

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
  **Names (v0.3 clarification, 2026-12-07):** `<lower>-to-<upper>-single-digit growth` (or
  `decline`), where `<lower>` comes before `<upper>` in low, mid, high. The range runs from the
  smaller low to the larger high of the two bands: "low-to-mid-single-digit growth" = 1 to 6,
  "mid-to-high-single-digit growth" = 4 to 9, "low-to-mid-single-digit decline" = -6 to -1. Any
  other band name is invalid.
- "At least mid-single-digit" = low 4, high null. **Storage (v0.3 clarification, 2026-12-07):**
  "At least <band>" has no band name. It is stored as `unit` = `pct_growth` with `low` = the
  band's low and `high` = null (L9).
- **Level bands (v0.3, D13).** A band for a percentage level, not growth (e.g. a "mid-to-high
  40% range" margin), maps to a numeric range in the same unit, so it compares numerically under
  C6. For a decade X0: "low X0s" = X0 to X3, "mid X0s" = X4 to X6, "high X0s" = X7 to X9.
  Combined bands span both ends: "mid-to-high 40%" = 44 to 49, value 46.5. Such items are stored
  with `unit` = `pct` and `low` / `high` set.

## Rules for the LLM (stage 1)

L1. **A guidance item is** a forward-looking statement by the company that gives a named metric
    for a specific **future** period, with a number, a range or a growth band.

L2. **These are not items, and not priors either:**
- Safe-harbor / forward-looking-statement boilerplate.
- **Results tables and year-over-year comparisons.** MCD 0000063908-26-000067 reports Q2 2026
  EPS against Q2 2025 EPS ($3.32 vs $3.14). That is "now vs a year ago" for results, not "new
  vs prior guidance". MCD's guidance is the separate "Outlook" section of EX-99.2.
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
    prior/original/"As of <earlier date>" column. Otherwise `prior_source` = `none`. Prior values
    are never inferred: "raised by $1.5 billion at the midpoint" does not fill them. If the
    release dates its prior, fill `prior_as_of`.
    **Prior unit (v0.3 clarification, 2026-12-07):** `prior_low` / `prior_high` are in the
    item's own `unit` (`prior_band` holds a band). A stated prior in a different non-band unit is
    not extracted: the prior fields stay null.

L6. **Withdrawals.** Each "withdraws", "suspends" or "no longer provides" is recorded with its
    scope. This includes a withdrawal the release says happened since the last earnings release:
    - UNH 0000731766-25-000228: "On May 13, 2025, UnitedHealth Group suspended its 2025
      outlook" → company scope, FY2025.
    - JNJ 0000200406-22-000038: "suspending COVID-19 Vaccine sales guidance, with no impact to
      adjusted operational earnings per share guidance" → segment scope.

L7. **`rebased` = true** only when the release says the guidance was recast for a structural
    change. JNJ 0000200406-23-000091 is an example: "providing updated financials and 2023
    guidance following completion of the Kenvue Separation".

L8. **Fiscal labels are the company's, not the calendar's.** WMT 0000104169-26-000095
    (2026-05-21) guides "Fiscal year 2027" and "Q2 FY27". WMT's fiscal 2027 ends in January
    2027, so it is mostly calendar 2026, but the item is `fiscal_year` = 2027. Priors are matched
    on the same labels, so the release and its prior must use the company's labels consistently.

L9. **Open bounds.** "At least X", "greater than X", "more than X", "> X" and "≥ X" all mean
    low = X, high = null. "Up to X", "less than X", "< X" and "≤ X" all mean low = null,
    high = X. The difference between strict and non-strict is ignored.
    UNH 0000731766-26-000191: "Adjusted Earnings per Share (1) > $17.75" → low 17.75, high null.

### Tables (stage 1)
T1. **Stored table text.** Phase 1 stores a table row as one line, with cells separated by " | "
    and rows separated by newlines:
    `Adjusted EPS | $2.75 to $2.85 | Unchanged` (WMT 0000104169-26-000095). The quote is the
    whole row, copied exactly as stored, " | " included. A browser copy (tabs, "$" in its own
    cell) will not match.

T2. **Only forecast columns are guidance.** A table can hold past actuals next to a forecast.
    NFLX 0001065280-26-000211's header is
    `(in millions except per share data) | Q2'25 | Q3'25 | Q4'25 | Q1'26 | Q2'26 | Q3'26 Forecast`.
    In the row `Diluted EPS | 0.72 | 0.59 | 0.56 | 1.23 | 0.80 | 0.82`, only the last value (0.82,
    the "Q3'26 Forecast" column) is an item. The first five are results.
    - The item records `column` = "Q3'26 Forecast", and its quote is the whole row, because a
      quote must be one contiguous piece of text.
    - A column is guidance only if its header names a future period with a word like Forecast,
      Outlook, Guidance, Expected or Current/"As of <this release's date>". A header that names
      an earlier date ("Prior", "Original from 2.19.2026", "As of January 27, 2026") holds the
      prior.

T3. **"Unchanged" cells copy the prior column.** WMT 0000104169-26-000095: header
    `Consolidated metric | Original from 2.19.2026 | As of 5.21.2026`, row
    `Adjusted EPS | $2.75 to $2.85 | Unchanged`. The item gets low 2.75, high 2.85 (the current
    value), prior_low 2.75, prior_high 2.85, prior_as_of 2026-02-19. Leaving the current value
    empty would turn a `maintained` into a missing item. Other relative cells are resolved the
    same way:
    - "Unchanged from original guidance": copy the original values.
    - "High-end of original": low = high = the original high.
    - "Lower-end of original": low = high = the original low.
    - "High-end or slightly above original guidance": low = the original high, high = null.
      This is WMT 0000104169-24-000088's adjusted EPS cell: "High-end or slightly above
      original guidance | $2.23 to $2.37" → low 2.37, high null.

### Citation matching for table quotes (for Phase 2's citation checker)
A citation's offsets are always relative to one section's stored text (see
`notes/data-notes.md`). The checker searches only the section named by the item's `section_key`
(v0.3). It:
1. Tries an **exact** substring match of the quote in the section text.
2. If that fails, tries a **normalized** match. Both strings are normalized the same way: Unicode
   NFKC, curly quotes → straight quotes, every "|" and tab → a space, then each run of
   whitespace → one space. The match is found in the normalized text, and its offsets are mapped
   back to the original text with an index map built during normalization.
3. Stores `match_type` = `exact` or `normalized` with the citation. Nothing looser (no edit
   distance): a quote that fails both steps counts as a **citation failure** in Phase 3.
4. Stores `match_type` = `ambiguous` if the quote still matches more than once in the section
   (v0.3). Stage 1 should already have extended a non-unique quote (see `quote` above).
   An `ambiguous` citation counts as a **citation failure** in the strict Phase 3 citation
   rate, but it is reported separately from "not found": Phase 3 reports four counts, exact /
   normalized / ambiguous / not found.

This makes a browser-copied row like `Adjusted EPS	$2.75 to $2.85	Unchanged` (tabs) match the
stored `Adjusted EPS | $2.75 to $2.85 | Unchanged`.

## Rules for code (stage 2)

Inputs: every release for one **ticker** (all its CIKs, see the XOM note), sorted by
`accepted_at`, each with its stage 1 output.

```
C1  if a withdrawal with scope = company exists for period P
       and the release has no company item for P          -> withdrawn
C2  candidates = items with scope = company
    if candidates is empty: candidates = segment items, each treated as metric_class = other
                            and metric_name = other (v0.3)
    if candidates is empty                                 -> not_provided

C3  GROUP candidates by (metric_class, period), plus metric_name when metric_class = other
    (v0.3; was the lowercased metric text). Order the groups by:
      1. metric_class rank: eps = 0, revenue = 1, other = 2
      2. for other groups only, metric_name rank (v0.3): operating_margin, gross_margin,
         operating_expenses, sga, tax_rate, capex, unit_growth, other (last)
      3. period rank: fiscal_year groups, lowest fiscal_year first;
                      then quarter groups, lowest (fiscal_year, quarter) first;
                      then other
      4. first appearance in the release
    The primary group is the first group.
    Within a group, order the VARIANTS: adjusted = true first, then basis = ex_fx_or_mna first,
    then order of appearance.

C4  prior(variant):
      if the release lists a company withdrawal for this period (L6): none   ("reinstated")
      earlier  = the item with the same key (group key + adjusted + basis + unit; unit added
                 in v0.3) in the MOST RECENT
                 EARLIER release that has one (if that release has several same-key items,
                 match the n-th with the n-th, in order of appearance)
      stated   = the variant's own prior_* if prior_source = in_release
      if the release has rebased = true: stated, or none   (old releases are not like-for-like)
      elif earlier and stated and stated.prior_as_of is after earlier's release date: stated
                 (earlier's date is taken in America/New_York, v0.3)
                 (a guidance update we don't have, e.g. at an investor day)
      elif earlier: earlier; if stated exists and its value differs, note "stale in-release prior"
      elif stated: stated
      else: none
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
              (low + high) / 2 if both are set; else the one bound that is set (L9)
    Within-band rule: if exactly one side is a band and the other side's value lies inside
    the band's range (inclusive)                           -> maintained
    Otherwise compare value(new) with value(prior), both rounded to 4 decimals:
      higher -> raised     lower -> lowered     equal -> maintained
    unit = other: compare text_value (v0.3 clarification, 2026-12-07):
              equal text -> maintained, otherwise not comparable

C7  mixed = true when another company-level eps or revenue item with a comparable prior moved
    in the opposite direction (raised vs lowered).

C8  comparable_direction: walk ALL groups in C3 order, and the variants inside each group in
    order. The first variant with a comparable prior gives the direction (C6). If there is
    none, the field is null. not_provided and withdrawn releases get null.
```

Also stored for each label: the primary item, the prior it was compared with, where that prior
came from (`previous_release` + its accession, or `in_release`), the note, and `mixed`.

### What the rules mean
1. **Metric priority is fixed** (see Pre-declared analysis plan). Several EPS variants of the
   same period form one group. If the preferred variant is new, the code falls back to a variant
   in the same group that has a prior. Example: HD added adjusted EPS in 2024-08, and the label
   then comes from GAAP diluted EPS. The label never falls back to another metric or period;
   that is what `comparable_direction` is for.
2. **Full-year comes before quarterly within a metric.** Companies that only guide the next
   quarter (AMZN, NVDA, AMD, INTC; META for revenue) get `initiated` every quarter. For them,
   `comparable_direction` often still has a value (e.g. a full-year tax rate or expense range).
3. **Ranges are compared by midpoint. Any change counts; there is no tolerance in v0.2.**
   Narrowing around the same midpoint is `maintained`.
4. **Open bounds count as their bound (L9, C6).** A range against an open bound compares the
   range's midpoint with the bound. UNH 0000731766-26-000191: $19.50-20.00 (19.75) vs
   "Greater Than $18.25" (18.25) → `raised`. Known edge: if "at least $18.25" is replaced by
   $18.00-19.00, the midpoint 18.50 counts as `raised`, even though the new low end is below the
   old floor. Comparing the two floors instead would mislabel WMT 0000104169-24-000131
   ($2.35-2.43 after "high-end or slightly above" $2.37, a raise) as `lowered`. So v0.2 keeps
   the midpoint.
5. **Currency and M&A:** within a group, the ex-FX / organic variant is preferred (C3 variant
   order).
6. **Segment guidance** is used only when there is no company guidance (C2).
7. **Direction is numeric, not good or bad news.** Lower expense guidance is `lowered`.
8. **Which prior wins (C4): the most recent earlier release in our data, not the prior the
   release states.**
   - Why: Phase 4 measures how the market reacts to *new* information. Right before a release,
     the market knows the latest public guidance, not the one the company chooses to compare
     with.
   - UNH 0000731766-26-000191's prior column is "As of January 27, 2026" (> $17.75), and it
     skips the April release (0000731766-26-000121), which had already raised adjusted EPS to
     "Greater Than $18.25". Measured against January, July's raise looks bigger than it was. A
     stale column could even flip the direction.
   - The stated prior is still extracted. It is used when our data has no earlier match (e.g.
     the first release in our window), when it is dated after the earlier release (an update we
     don't have), or after a rebase. A difference from the earlier release is recorded as
     "stale in-release prior", so Phase 3 can count how often it happens.
   - Known limit: an *undated* stated prior from an update we don't have (e.g. "previously",
     after an investor day) loses to our older release.
9. **Prior lookup** goes back to the most recent earlier release with the same key, not only
   the release right before. A quarter with no guidance in between would otherwise make the
   next update look like `initiated`.

## Worked examples (future stage-2 unit tests)
How to use this table: each test hand-builds the stage 1 items from the quoted text, runs stage
2, and checks both fields. All numbers below were read from `data/filings.jsonl`. "Prior from"
is the release C4 uses.

| # | Ticker, accession | Expected `guidance_direction` | Expected `comparable_direction` | Why (primary item vs prior) |
|---|-------------------|-------------------------------|-------------------------------|-----------------------------|
| 1 | PEP 0000077476-21-000041 | raised | raised | FY2021 core cc EPS 11% vs "high-single-digit" (7-9, value 8); the release's "previous guidance" matches the April release |
| 2 | PEP 0000077476-23-000060 | raised | raised | FY2023 core cc EPS 13% vs 12% ("previously 12 percent"). The initial 2024 outlook ranks later (higher fiscal year). |
| 3 | PFE 0000078003-25-000149 | raised | raised | FY2025 adj EPS $3.00-3.15 (3.075) vs $2.90-3.10 (3.00), prior from 0000078003-25-000136 |
| 4 | WMT 0000104169-24-000131 | raised | raised | FY25 adj EPS $2.35-2.43 (2.39) vs "High-end or slightly above original guidance" ($2.23-2.37 → ≥ 2.37, T3), prior from 0000104169-24-000088 (C4: not the release's own "original" column). The new Q3 guidance ranks after FY. |
| 5 | JNJ 0000200406-22-000081 | raised | raised | FY2022 adj operational EPS $10.70-10.75 (10.725) vs $10.65-10.75 (10.70); the prior column matches 0000200406-22-000063. The operational variant beats reported adj EPS. |
| 6 | PEP 0000077476-25-000022 | lowered | lowered | FY2025 core cc EPS "approximately even" (0) vs "mid-single-digit" (5) |
| 7 | HD 0000354950-23-000110 | lowered | lowered | FY2023 diluted EPS -7% to -13% (-10) vs "mid-single digits" decline (-4 to -6; -10 is outside the band), prior from 0000354950-23-000025. Sales also lowered. `mixed` = false. |
| 8 | HD 0000354950-24-000189 | lowered, `mixed` = true | lowered | Adj EPS (-1% to -3%) has no prior, so the GAAP diluted EPS variant is used: -2% to -4% (-3) vs +1%, prior from 0000354950-24-000118. Total sales were raised (SRS acquisition). |
| 9 | HD 0000354950-23-000228 | maintained | maintained | FY2023 diluted EPS -9% to -11% vs -7% to -13% (both -10). Narrowed. |
| 10 | JNJ 0000200406-22-000063 | maintained | maintained | Adj operational EPS $10.65-10.75 vs $10.60-10.80 (both 10.70). Narrowed. |
| 11 | JNJ 0000200406-22-000038 | maintained | maintained | Adj operational EPS $10.60-10.80 in both columns. The COVID-19 vaccine withdrawal is segment scope. |
| 12 | PEP 0000077476-25-000046 | maintained | maintained | Core cc EPS "approximately even" vs the same in 0000077476-25-000022. The reported-FX core EPS variant (-1.5% vs -3%) is not used, because the ex-FX variant has a prior. |
| 13 | DIS 0001744489-26-000056 | maintained | maintained | Adj EPS growth ~12% (excluding 53rd week) and ~16% (including) vs the same in 0001744489-26-000036. Two same-key items, matched n-th to n-th. |
| 14 | HD 0000354950-22-000025 | initiated | null | First FY2022 guidance. No earlier HD release has FY2022 items. |
| 15 | NVDA 0001045810-26-000073 | to re-check in Part 7 (v0.2: initiated) | to re-check in Part 7 (v0.2: maintained) | Q3 FY2027 revenue is new. Comparable under v0.2: FY2027 tax rate 16.0-18.0% vs 16.0-18.0% in 0001045810-26-000051. v0.3's `metric_name` order (D2) may put a `gross_margin` or `operating_expenses` group with a prior before `tax_rate`, so both fields are to re-check in Part 7. |
| 16 | META 0001326801-22-000054 | initiated | lowered | Q2 2022 revenue is new. Comparable: FY2022 total expenses $87-92B vs $90-95B. |
| 17 | NFLX 0001065280-26-000211 | initiated | maintained | Q3 2026 diluted EPS 0.82 ("Q3'26 Forecast" column, T2) is new. Comparable: FY2026 revenue $51.0-51.4B (51.2) vs $50.7-51.7B (51.2) in 0001065280-26-000137 (prior verified by hand; also hand label 3). |
| 18 | UNH 0000731766-25-000228 | initiated, note "reinstated" | null | The release says the 2025 outlook was suspended on 2025-05-13, so the April items (0000731766-25-000123) are not used. |
| 19 | PEP 0000077476-21-000009 | prior_unknown | null | First PEP release in our window. It gives 2021 guidance with no stated prior. |
| 20 | JNJ 0000200406-21-000006 | prior_unknown | null | First JNJ release in our window, same situation. |
| 21 | MSFT 0001193125-26-436122 | not_provided | null | Guidance is only on the call. |
| 22 | AAPL 0000320193-26-000024 | not_provided | null | No forward-looking numbers. |
| 23 | AMD 0000002488-22-000163 | not_provided | null | A preliminary estimate for an ended quarter is not guidance (L2). |
| 24 | KO 0001628280-26-049922 (2026-07-28) | raised | raised | Hand label 1. FY2026 comparable cc EPS excl. A&D (adjusted, ex-FX): "7% to 8% growth" (7.5) vs 6% to 7% (6.5), prior from 0001628280-26-027723 ("growth of 6% to 7%"), the same as the release's "Prior" column. The reported-basis comparable EPS (9-10% vs 8-9%) also rose, so `mixed` = false. |
| 25 | WMT 0000104169-26-000095 (2026-05-21) | maintained | maintained | Hand label 2. FY2027 (L8) adjusted EPS "Unchanged" → $2.75-2.85 (T3) vs $2.75-2.85 in 0000104169-26-000032. The new Q2 FY27 guidance ranks after FY. |
| 26 | MCD 0000063908-26-000067 (2026-08-04) | to re-check in Part 7 (v0.2: maintained) | to re-check in Part 7 (v0.2: maintained) | Hand label 4, which said `not_provided`; corrected here. EX-99.2's "Outlook" gives FY2026 items: "net restaurant unit expansion will contribute approximately 2.5% to 2026 Systemwide sales growth", SG&A ~2.2% of Systemwide sales, operating margin "mid-to-high 40%", and more. All are `other`. Under v0.2 the first group was unit expansion (2.5%, equal to 2.5% in 0000063908-26-000048). **v0.3 (D2) changes the primary group:** `operating_margin` now ranks first, so the primary item is the FY2026 operating margin "mid-to-high 40%", which maps to 44-49 (`unit` = `pct`, value 46.5; D13) and compares numerically under C6. Its prior in 0000063908-26-000048 has not been read yet, so both expected fields are to re-check in Part 7. The Q2 2026 vs Q2 2025 EPS table is a result (L2). |
| 27 | UNH 0000731766-26-000191 (2026-07-16) | raised, note "stale in-release prior" | raised | Hand label 5. FY2026 adj EPS $19.50-20.00 (19.75) vs "Greater Than $18.25" (18.25, L9) from 0000731766-26-000121, **not** the release's "As of January 27, 2026" column (> $17.75; C4, rule 8). |

No real release exercises `withdrawn` or "unit mismatch". These two cases need synthetic test
items:
- a company withdrawal of FY guidance with no replacement → `withdrawn`;
- a prior in `usd` with a new value in `pct_growth` → `prior_unknown`, note "unit mismatch".

## Hand-label check of v0.1 (5 releases, 2026-11-26)
| Hand label | Your label | Expected under v0.2 | Agree? | What changed in the guide |
|------------|------------|---------------------|--------|---------------------------|
| 1 KO 0001628280-26-049922 | raised | raised | yes | T1 (" | " in quotes), citation matching. The filing date is 2026-07-28, not 07-16. |
| 2 WMT 0000104169-26-000095 | maintained | maintained | yes | T3 (Unchanged), L8 (fiscal labels) |
| 3 NFLX 0001065280-26-000211 | initiated / maintained | initiated / maintained | yes | T2 (forecast column), checklist step 3 (prior in a bullet; check the date) |
| 4 MCD 0000063908-26-000067 | not_provided | **maintained** | **no** | The guidance is in EX-99.2's "Outlook" section. Checklist step 1 now says to search EX-99.2. L2 (results tables) |
| 5 UNH 0000731766-26-000191 | raised (prior > $17.75) | raised (prior > $18.25) | label yes, prior no | L9 (open bounds), C4 and rule 8 (most recent release wins), image note |

Agreement on the label: 4/5. Agreement on label and prior: 3/5. This is too small a sample to
estimate accuracy; it was used to find gaps in the guide.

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
- `lowered` ~5% (about 30 releases)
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
  them. `lowered` has only ~30 releases in the whole population, which caps its quota.
- **The sample must include releases predicted `not_provided`, `initiated` and
  `prior_unknown`.** A raise or cut that the pipeline missed is hidden in those strata. Without
  them we can measure precision (are predicted raises real?), but not recall (how many real
  raises did we catch?). Hand label 4 (MCD) shows that real guidance can hide in a release that
  looks like `not_provided`.
  - To estimate recall for `raised`: count the true raises found in each stratum, weight each
    count by its stratum's share of all releases, and divide the correctly predicted raises by
    that weighted total.
  - **Weights (v0.3, 2026-12-07):** stratum s has N_s releases in the population and n_s in the
    sample, so each sampled release in s stands for N_s / n_s releases. The same weight is
    applied to the numerator (correctly predicted raises) and the denominator (all true raises):
    recall = Σ_s (N_s / n_s) · correct_s / Σ_s (N_s / n_s) · true_s.
  - Do the same for `lowered`.
- **Blind labeling (v0.3):** the labeler never sees a release's predicted class or stratum.
- **Second labeler (v0.3, 2026-12-07):** a classmate labels the same 30 releases independently,
  with the same guide and checklist, blind to my labels and to the predicted class. Agreement is
  reported as Cohen's kappa plus raw agreement. Fallback if no one is available when Phase 3
  starts: I re-label the same 30 myself at least 2 weeks later, reported as self-consistency,
  not as inter-annotator agreement.
- Report accuracy per class, and re-weight by the class shares to get the overall accuracy.
- `withdrawn` has no examples and cannot be evaluated. Say so in the results instead of
  reporting a number.
- A hand label records the primary item and the prior it was compared with. A disagreement can
  then be traced to stage 1 (wrong items) or stage 2 (a wrong rule).

### Labeling time (planning estimate)
**Measured:** 5 releases in ~44 minutes, mean 8.8 min (3 to 15). These were first attempts, 4 of
5 were partly assisted, and 1 label was wrong (MCD). So 8.8 min is a rough number, not a rate.

The two faster rates below are **assumptions**, not measurements; re-measure them on the first
20 Phase 3 labels.

| Labels | No checklist (8.8 min) | With checklist (assumed ~6 min) | Checklist + viewer tool (assumed ~4 min) |
|--------|------------------------|--------------------------------|------------------------------------------|
| 150 | 22.0 h | 15.0 h | 10.0 h |
| 100 | 14.7 h | 10.0 h | 6.7 h |
| 150 + 30 double-labeled (agreement check) | 26.4 h | 18.0 h | 12.0 h |

Options:
- **A. Smaller sample (100).** This saves about a third of the time. The cost is wider
  per-class intervals: with ~15-20 labels per class, a 95% Wilson interval around 85% is roughly
  ±15-18 points.
- **B. A read-only viewer script** (e.g. `scripts/label_view.py ACCESSION`, not built yet). It
  would print the release's sections with every search term from checklist step 1 highlighted,
  and the same for the ticker's previous release, with the day gap shown (step 3). It would
  also fill a label template with the accession numbers. Deliberately, it shows **no** LLM
  output: pre-filled answers would anchor the labeler, and the hand labels would no longer be
  an independent check.
- **C. Hand-label the stage 1 items, and let stage 2 code compute the label.** This is fastest
  and tests stage 1 directly. But the final label is then not checked independently of stage 2,
  which only has unit tests. It's better used for a subset than for everything.
- **Recommendation:** B, plus the checklist, at 150 labels (~10-12 h), with a double-labeled
  subset of 30 to measure agreement. Drop to 100 only if the measured time per label stays
  above ~6 min.

## Follow-ups (not part of the labeling rules)
- **Phase 1 footer filter: remove "Page N of M" markers.** UNH's releases carry "Page 1 of 17"
  style markers that `strip_page_noise` keeps: 196 markers in 23 sections, all UNH. parse.py is
  not changed in this step. When it is fixed, rerun the miss report and add a RESULTS.md round.
  - **Done in RESULTS round 6** (196 markers: 142 whole-line, 54 at a line start or end).
- Build the viewer script (option B above) before Phase 3 starts.
- **Schema plan (v0.3, 2026-12-07; to build later, `schema.sql` not changed now):**
  - Part 8: a `direction_labels` table for stage 2 output.
  - Part 9: `citations.match_type` (`exact` / `normalized` / `ambiguous`).
  - Part 12: the `labels` primary key gains a `labeler` column.
- **Local open-model comparison (2026-12-08; optional, decide in Part 10, before Phase 3
  starts):** if done, the model and its settings are fixed in the guide first; it uses the frozen
  prompt and schema with no test-set tuning, and is scored on the same Phase 3 labels (accuracy,
  citation pass rate, cost, latency). It is an add-on after the full Claude run and never blocks
  the main results.

## Known limitations
- If a period's guidance started before our window and the first in-window release does not
  mention it, a later update is labeled `initiated` instead of a direction (C5 only covers the
  first release).
- If stage 1 misses an item in an earlier release, stage 2 can label a later update `initiated`.
- A withdrawal made outside an earnings release is only seen if a later release mentions it (L6).
- An undated stated prior from an update outside our data loses to our older release (rule 8).
- Quarterly-only guiders always get `initiated`, so ~20% of releases carry no primary direction.
- Numbers near a band edge are coarse. "Low-single-digit" (1-3) vs a new 3.5% counts as `raised`.
- A range that replaces an open bound is compared by its midpoint (rule 4).
- **Survivorship (v0.3, 2026-12-07):** the 25 tickers are today's large caps; companies that
  were delisted or acquired during the window are not in the data. A survivorship-free universe
  (Phase 3.5) is not built.
- **Earnings-surprise confound (2026-12-08):** guidance is released together with quarterly
  results, and the dataset has no consensus estimates, so the Phase 4 price reaction mixes the
  guidance change with the earnings surprise. The event study cannot separate them; results are
  reported as associations, not as the effect of guidance alone.

## Changelog
- **v0.3 (2026-12-07)**, decisions made before any LLM extraction or returns data:
  - D1: dev set / test set split (new section); tuning looks only at dev releases.
  - D2: new stage 1 field `metric_name`; C3 groups and orders "other" items by it; example 26
    (MCD) primary group changes, to re-check in Part 7.
  - D3: C4 variant key = group key + adjusted + basis + unit.
  - D4: Phase 3 recall weights N_s / n_s; the labeler is blind to predicted class and stratum.
  - D5: second labeler on the same 30 releases (Cohen's kappa + raw agreement); fallback is
    self-consistency.
  - D6: dataset frozen at RESULTS round 6 (1,204 filings); later filings are a holdout.
  - D7: population = 608 releases (609 minus the PFE 2023-12-14 metadata mismatch).
  - D8: stage 1 `section_key`; quotes unique within their section; `match_type` `ambiguous`.
  - D9: keyword baseline as a pre-declared secondary comparison.
  - D10: survivorship listed under Known limitations.
  - D11: checklist date check is a warning at 45-125 days; America/New_York dates; Phase 4
    draft subsection.
  - D12: schema plan under Follow-ups (`match_type`, `direction_labels`, `labeler` key).
  - D13: level bands for percentage levels ("mid-to-high 40%" = 44 to 49) map to numeric ranges
    with `unit` = `pct`, replacing `unit` = `other` text values.
  - Clarifications (2026-12-07), found while building `extraction_schema.py`: combined band
    names and "at least <band>" storage (band mapping); new field `text_value` (stage 1 table,
    C6); prior unit (L5); `fiscal_year` for `type` = `other` (stage 1 table); `section_key` on
    withdrawals; new "Gold files (dev set)" section.
  - 2026-12-08: Phase 4 power-analysis commitment; earnings-surprise confound in Known
    limitations; local-model comparison follow-up.
- **v0.2 (2026-11-26)**, from 5 hand labels:
  - New one-page labeler checklist at the top.
  - Tables: T1 (" | " in stored text), T2 (only forecast columns; NFLX), T3 ("Unchanged" and
    other relative cells; WMT), plus the citation-matching spec (exact, then normalized).
  - L8 fiscal labels (WMT FY2027); L9 open bounds (">", "≥", "at least"), with rule 4 for a
    range vs an open bound.
  - L2: results tables and year-over-year comparisons are not guidance or priors (MCD).
  - **C4 changed:** the most recent earlier release now beats the release's own stated prior,
    unless the stated prior is dated later. New note "stale in-release prior". New stage 1
    fields `prior_as_of` and `column`.
  - `metric_class`: contributions to Systemwide sales are `other`.
  - Worked examples 24-27 added (hand labels 1, 2, 4, 5; hand label 3 = example 17).
    Example 4's prior now comes from the May 2024 release.
  - Hand-label check table, labeling-time estimate, follow-ups ("Page N of M", viewer script).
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
