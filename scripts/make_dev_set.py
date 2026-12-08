"""Make the frozen dev set: the earnings releases that prompt and rule tuning may look at.

What it does: reads data/filings.jsonl, the guide and notes/hand-labels-v0.md, and writes
notes/dev-set.csv with three kinds of release (see "Dev set and test set" in
notes/labeling-guide.md):
  mentioned         every accession written in notes/labeling-guide.md or notes/hand-labels-v0.md
  random            20 releases drawn at random (seed 20261207) from the rest of the population
  prior-of-random   the previous release of each random pick
The population is the earnings 8-Ks (Item 2.02) whose SEC metadata agrees with the document
(classify.check_filing reports no mismatch). It must be 608 releases (guide D7), or the
script stops. Everything outside the dev set is the test pool.

When to use it: once. The dev set is frozen, so an existing notes/dev-set.csv is not
overwritten unless you pass --force.

Example:
    python scripts/make_dev_set.py
    python scripts/make_dev_set.py --force      # only if you really mean to redo the dev set
"""

import argparse
import csv
import random
import re
import sys
from pathlib import Path

# This file lives in scripts/: add the repo root (for classify.py) and scripts/ (for label_view.py).
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import label_view  # noqa: E402
from classify import check_filing  # noqa: E402

EXPECTED_POPULATION = 608  # guide D7: 608 earnings 8-Ks in the frozen dataset
SEED = 20261207
RANDOM_COUNT = 20
ACCESSION_RE = re.compile(r"\d{10}-\d{2}-\d{6}")
COLUMNS = ["accession", "ticker", "release_date", "role"]
MENTIONED, RANDOM, PRIOR = "mentioned", "random", "prior-of-random"


def population(records: list[dict]) -> list[dict]:
    """Earnings 8-Ks whose SEC metadata does not disagree with the document."""
    return [r for r in records if label_view.is_earnings_8k(r) and not check_filing(r)["mismatch"]]


def find_mentioned(texts: list[str]) -> set[str]:
    """Every accession number written in these texts."""
    return {accession for text in texts for accession in ACCESSION_RE.findall(text)}


def split_mentioned(mentioned: set[str], in_population: set[str], by_accession: dict[str, dict]):
    """Three sorted lists: in the population, in the data but not the population, not in the data."""
    inside = sorted(a for a in mentioned if a in in_population)
    outside = sorted(a for a in mentioned if a in by_accession and a not in in_population)
    missing = sorted(a for a in mentioned if a not in by_accession)
    return inside, outside, missing


def pick_random(candidates: list[str], seed: int, count: int = RANDOM_COUNT) -> list[str]:
    """`count` accessions drawn with a seeded generator. Sorting first makes the draw repeatable."""
    return random.Random(seed).sample(sorted(candidates), count)


def build_dev_set(records: list[dict], mentioned_in_population: list[str], picks: list[str]) -> dict[str, str]:
    """accession -> role. The previous release of each pick is added unless it is already in."""
    dev = {accession: MENTIONED for accession in mentioned_in_population}
    for accession in picks:
        dev.setdefault(accession, RANDOM)
    by_accession = {r["filing"]["accession"]: r for r in records}
    for accession in picks:
        earlier = label_view.earlier_releases(records, by_accession[accession])
        if earlier:  # a first release for its ticker has no previous release
            dev.setdefault(earlier[0]["filing"]["accession"], PRIOR)
    return dev


def csv_rows(dev: dict[str, str], by_accession: dict[str, dict]) -> list[list[str]]:
    """One row per dev release, sorted by ticker, then release date, then accession."""
    rows = []
    for accession, role in dev.items():
        record = by_accession[accession]
        rows.append([accession, record["filing"]["ticker"], label_view.release_date(record).isoformat(), role])
    return sorted(rows, key=lambda row: (row[1], row[2], row[0]))


def write_csv(path: Path, rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(rows)


def describe(accession: str, by_accession: dict[str, dict]) -> str:
    """For the report: the accession, plus its form and items if it is in the data."""
    if accession not in by_accession:
        return accession
    filing = by_accession[accession]["filing"]
    return f"{accession} ({filing['form']}, items {filing.get('items')})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the frozen dev set (notes/dev-set.csv).")
    parser.add_argument("--jsonl", type=Path, default=ROOT / "data" / "filings.jsonl")
    parser.add_argument("--out", type=Path, default=ROOT / "notes" / "dev-set.csv")
    parser.add_argument("--docs", type=Path, nargs="+", help="files to scan for accession numbers",
                        default=[ROOT / "notes" / "labeling-guide.md", ROOT / "notes" / "hand-labels-v0.md"])
    parser.add_argument("--force", action="store_true", help="overwrite an existing dev set")
    args = parser.parse_args(argv)

    if args.out.exists() and not args.force:
        print(f"ERROR: {args.out} already exists. The dev set is made once; use --force to redo it.", file=sys.stderr)
        return 1
    for path in [args.jsonl, *args.docs]:
        if not path.exists():
            print(f"ERROR: {path} not found.", file=sys.stderr)
            return 1

    records = label_view.load_records(args.jsonl)
    by_accession = {r["filing"]["accession"]: r for r in records}
    pop = population(records)
    pop_accessions = {r["filing"]["accession"] for r in pop}
    print(f"Population: {len(pop)} earnings 8-Ks without an SEC metadata mismatch")
    if len(pop) != EXPECTED_POPULATION:
        print(f"ERROR: expected {EXPECTED_POPULATION} (guide D7). Nothing was written.", file=sys.stderr)
        return 1

    mentioned = find_mentioned([path.read_text(encoding="utf-8") for path in args.docs])
    inside, outside, missing = split_mentioned(mentioned, pop_accessions, by_accession)
    print(f"\nMentioned in the guide or hand-labels-v0: {len(mentioned)} accessions")
    print(f"  in the population ({len(inside)}): {', '.join(inside)}")
    print(f"  in the data, not in the population ({len(outside)}):")
    for accession in outside:
        print(f"    {describe(accession, by_accession)}")
    print(f"  not in the data at all, possible typos ({len(missing)}): {', '.join(missing)}")

    candidates = sorted(pop_accessions - mentioned)
    picks = pick_random(candidates, SEED)
    dev = build_dev_set(records, inside, picks)
    write_csv(args.out, csv_rows(dev, by_accession))

    priors = [a for a, role in dev.items() if role == PRIOR]
    outside_pop = [a for a in priors if a not in pop_accessions]
    print(f"\nPopulation:        {len(pop)}")
    print(f"Mentioned (in population): {len(inside)}")
    print(f"Random:            {len(picks)}")
    print(f"Prior-of-random:   {len(priors)}")
    print(f"Total dev:         {len(dev)}")
    print(f"Test pool:         {len(pop_accessions - set(dev))}  (population minus dev)")
    if outside_pop:
        print(f"WARNING: {len(outside_pop)} prior-of-random release(s) are not in the population: {', '.join(outside_pop)}")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
