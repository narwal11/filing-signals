# Hand labels v0 (testing labeling guide v0.1)

> **Note (2026-12-04).** These 5 labels were made with guide v0.1 and used to write v0.2,
> so they are dev data and are excluded from Phase 3 accuracy. Their quotes were copied from
> the browser, not from the stored text, so some will not pass the citation matcher (NFLX: the
> stored text drops lone "$" cells; UNH: the stored text has a "(1)" footnote marker, per guide
> L9). Corrections as recorded in guide v0.2 (not re-checked against stored text): label 1
> (KO 0001628280-26-049922) was filed 2026-07-28, not 2026-07-16; label 4 (MCD) is maintained
> (worked example 26); label 5's prior is "Greater Than $18.25" from 0000731766-26-000121,
> not > $17.75.

## 1. Coca Cola | 0001628280-26-049922 (2026-07-16)
- label: raised
- primary item (metric, period, basis): comparable currency neutral EPS excl. acquisitions and divestitures, FY2026, ex-FX/M&A, adjusted
- value now: 7% to 8% growth (midpoint 7.5%)
- prior value: 6% to 7% growth (midpoint 6.5%)
- prior source: in this release ("Prior" column)
- quote: "Comparable currency neutral EPS excluding acquisitions and divestitures (non-GAAP) 7% to 8% growth"
- time spent: ~15 minutes
- where I hesitated: The guide is too long to use while labeling. I needed a short checklist. The quote comes from a table, and the stored text has a " | " between cells, so an exact-match citation check would fail on table quotes. The phase 2 matcher must handle this.
- assisted: yes, walked through with Claude

## 2. Walmart | 0000104169-26-000095 (2026-05-21)
- label: maintained
- primary item (metric, period, basis): Adjusted EPS; FY2027; adjusted; reported
- value now: 	$2.75 to $2.85 (midpoint $2.8)
- prior value: $2.75 to $2.85 (midpoint $2.8)
- prior source: in this release ("Original from 2.19.2026" column)
- quote: "Adjusted EPS	$2.75 to $2.85	Unchanged"
- time spent: 8 minutes
- where I hesitated: The current column had all values "unchanged" from the prior, so the LLM needs an explicit rule in Stage 1 otherwise it might leave the current value empty. Also, Walmart's fiscal year label (FY2027) differs from the calendar year which is easy to mix up.
- assisted: for unchanged part

## 3. Netflix | 0001065280-26-000211 (2026-07-16)
- label: initiated
- primary item (metric, period, basis): Diluted EPS; Q3 2026; GAAP; reported
- value now: $0.82 (from the Q3'26 forecast table)
- prior value: none
- prior source: none
- comparable direction: maintained — FY2026 revenue $51.0-51.4B (51.2) vs $50.7-51.7B (51.2) in 0001065280-26-000137
- quote: "Diluted EPS	$	0.72 		$	0.59 		$	0.56 		$	1.23 		$	0.80 		$	0.82"
- time spent: 6 minutes
- where I hesitated: The forecast is the LAST column of a table that also holds past quarters' actual (Q2'25-Q2'26). The quoted row mixes 5 actual values with 1 forecast, so the LLM must know which column is guidance (only "Q3'26 Forecast"), and the quote can't isolate just the forecast value. Also: the prior FY revenue range in the April release (0001065280-26-000137) is only in the opening summary bullet, not in the forecast table, so it's easy to miss, and I first checked the wrong (July) filing.
- assisted: assisted for the comparable direction

## 4. McDonald's | 0000063908-26-000067 (2026-08-04)
- label: not_provided
- primary item (metric, period, basis): none
- value now: none
- prior value: none
- prior source: none
- quote: none found; searched for 'outlook', 'guidance', expect', 'anticipate', 'full year', '2026, 'capital expenditures'
- time spent: 3 minutes
- where I hesitated: The only EPS numbers are actual Q2 results vs. the prior year (3.32 vs 3.14), which look like "now vs. prior" but are results, not guidance. The guide should warn explicitly that year-over-year result tables are not prior guidance.
- assisted: yes; corrected after review -> first attempt used results table

## 5. United Health | 0000731766-26-000191 (2026-07-16)
- label: raised
- primary item (metric, period, basis): Adjusted EPS; FY 2026; adjusted; reported
- value now: $19.50-$20 (midpoint $19.75)
- prior value: $17.75 (open bound)
- prior source: in this release "As of January 27, 2026" column
- quote:"Adjusted Earnings per Share > $17.75 $19.50 - $20.00" (came from image not copy and paste)
- time spent: 12 minutes
- where I hesitated: EX-99.1 shows as page images in the browser (no search/copy), but the pipeline has 48,617 chars of text from a hidden text layer; I read the guidance from the database. The text includes "Page 1 of 17" page markers that the footer filter doesn't remove. Also: (a) ">" isn't defined in the guide; I treated it as "at least". (b) Comparing a range midpoint (19.75) with an open bound (17.75) needs a rule. (c) The prior column is "As of January 27", skipping the April release, so the in-release prior may be stale.
- assisted: no