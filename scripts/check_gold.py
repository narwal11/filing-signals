"""Check the hand-written gold files in gold/<ACCESSION>.json.

What it does: for every gold file (or the paths given) it checks that
  (a) the accession is in notes/dev-set.csv (a test-pool release must never be read while tuning),
  (b) the file validates against extraction_schema.GoldFile in strict mode ("19.5" is not a
      number, 1 is not a boolean; ISO date strings still parse),
  (c) every item and withdrawal quote is an exact substring of the stored text of the section
      named by its section_key in data/filings.jsonl,
  (d) that quote occurs only once in the section (guide D8; otherwise it is "ambiguous"),
  (e) the file name matches the accession inside.
It prints one line per file (OK, UNLABELED if `expected` is still null, or ERROR) and a summary
with the labeled and unlabeled counts. It exits with code 1 if any file has an error.

When to use it: after writing or editing a gold file, and before committing it.
--new ACCESSION writes an empty skeleton gold/<ACCESSION>.json to fill in (dev releases only;
an existing file is never overwritten).

Example:
    python scripts/check_gold.py                              # check every gold/*.json
    python scripts/check_gold.py gold/0000731766-26-000191.json
    python scripts/check_gold.py --new 0000731766-26-000191   # write a skeleton
"""

import argparse
import csv
import json
import sys
from pathlib import Path

# This file lives in scripts/: add the repo root (for extraction_schema.py) and scripts/ (for label_view.py).
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pydantic import ValidationError  # noqa: E402

import label_view  # noqa: E402
from extraction_schema import GoldFile  # noqa: E402

LABELER = "arav"
GUIDE_VERSION = "0.3"


def load_dev_set(path: Path) -> set[str]:
    """The accessions in notes/dev-set.csv."""
    with path.open(encoding="utf-8", newline="") as f:
        return {row["accession"] for row in csv.DictReader(f)}


def load_sections(jsonl: Path) -> dict[str, dict[str, str]]:
    """accession -> {section key: stored text}."""
    return {
        r["filing"]["accession"]: {s["key"]: s["text"] for s in r["sections"]}
        for r in label_view.load_records(jsonl)
    }


def count_occurrences(text: str, quote: str) -> int:
    """How many times `quote` starts in `text`, overlaps included ("aa" is in "aaa" twice)."""
    count, start = 0, text.find(quote)
    while start != -1:
        count += 1
        start = text.find(quote, start + 1)
    return count


def quote_errors(gold: GoldFile, sections: dict[str, str]) -> list[str]:
    """Checks (c) and (d) for every item and withdrawal quote."""
    errors = []
    cited = [(f"item {i}", item) for i, item in enumerate(gold.extraction.items)]
    cited += [(f"withdrawal {i}", w) for i, w in enumerate(gold.extraction.withdrawals)]
    for where, entry in cited:
        if entry.section_key not in sections:
            errors.append(f"{where}: section {entry.section_key!r} is not in this filing")
            continue
        found = count_occurrences(sections[entry.section_key], entry.quote)
        if found == 0:
            errors.append(f"{where}: quote not found in section {entry.section_key!r}")
        elif found > 1:
            errors.append(f"{where}: ambiguous, quote found {found} times in section {entry.section_key!r} (D8)")
    return errors


def check_file(path: Path, dev_set: set[str], sections_by_accession: dict[str, dict[str, str]]) -> tuple[list[str], bool]:
    """(every error in one gold file, is it labeled?). No errors means the file is OK.
    Labeled = `expected` is set; a file that cannot be read counts as unlabeled."""
    try:
        text = path.read_text(encoding="utf-8")
        raw = json.loads(text)
    except (OSError, json.JSONDecodeError) as e:
        return [f"cannot read JSON: {e}"], False
    labeled = isinstance(raw, dict) and raw.get("expected") is not None
    accession = raw.get("accession") if isinstance(raw, dict) else None
    if not isinstance(accession, str):
        accession = None  # missing or not text: the schema check below reports it

    errors = []
    if accession != path.stem:  # (e)
        errors.append(f"file name {path.name} does not match accession {accession!r}")
    if accession not in dev_set:  # (a)
        errors.append(f"{accession!r} is not a dev release (notes/dev-set.csv)")
    try:  # (b) strict: no "19.5" for a number, no 1 for a boolean
        gold = GoldFile.model_validate_json(text, strict=True)
    except ValidationError as e:
        for err in e.errors():
            location = ".".join(str(part) for part in err["loc"])
            errors.append(f"schema: {location}: {err['msg']}")
        return errors, labeled  # the quotes cannot be checked without a valid structure
    if accession not in sections_by_accession:
        errors.append(f"{accession} is not in filings.jsonl")
    else:  # (c) and (d)
        errors += quote_errors(gold, sections_by_accession[accession])
    return errors, labeled


def skeleton(accession: str) -> dict:
    """An empty gold file to fill in: no items, no withdrawals, no expected label yet."""
    return {
        "accession": accession,
        "labeler": LABELER,
        "guide_version": GUIDE_VERSION,
        "extraction": {"items": [], "withdrawals": [], "rebased": False},
        "expected": None,
    }


def write_skeleton(gold_dir: Path, accession: str) -> Path | None:
    """Write gold/<ACCESSION>.json. Returns None if the file already exists (it is left untouched)."""
    gold_dir.mkdir(parents=True, exist_ok=True)
    path = gold_dir / f"{accession}.json"
    try:
        with path.open("x", encoding="utf-8") as f:  # "x" fails if the file exists
            f.write(json.dumps(skeleton(accession), indent=2) + "\n")
    except FileExistsError:
        return None
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the gold files in gold/.")
    parser.add_argument("paths", type=Path, nargs="*", help="gold files to check (default: every gold/*.json)")
    parser.add_argument("--new", metavar="ACCESSION", help="write an empty skeleton gold/<ACCESSION>.json")
    parser.add_argument("--gold-dir", type=Path, default=ROOT / "gold")
    parser.add_argument("--dev-set", type=Path, default=ROOT / "notes" / "dev-set.csv")
    parser.add_argument("--jsonl", type=Path, default=ROOT / "data" / "filings.jsonl")
    args = parser.parse_args(argv)

    if not args.dev_set.exists():
        print(f"ERROR: {args.dev_set} not found.", file=sys.stderr)
        return 1
    dev_set = load_dev_set(args.dev_set)

    if args.new:
        if args.new not in dev_set:
            print(f"ERROR: {args.new} is not a dev release (notes/dev-set.csv). Nothing was written.", file=sys.stderr)
            return 1
        path = write_skeleton(args.gold_dir, args.new)
        if path is None:
            print(f"ERROR: {args.gold_dir / (args.new + '.json')} already exists, left untouched.", file=sys.stderr)
            return 1
        print(f"Wrote {path}")
        return 0

    if not args.jsonl.exists():
        print(f"ERROR: {args.jsonl} not found.", file=sys.stderr)
        return 1
    paths = args.paths or sorted(args.gold_dir.glob("*.json"))
    if not paths:
        print(f"No gold files in {args.gold_dir}.")
        return 0
    sections_by_accession = load_sections(args.jsonl)

    bad = labeled_count = 0
    for path in paths:
        errors, labeled = check_file(path, dev_set, sections_by_accession)
        labeled_count += labeled
        if errors:
            bad += 1
            print(f"ERROR     {path.name}")
            for error in errors:
                print(f"    {error}")
        elif labeled:
            print(f"OK        {path.name}")
        else:
            print(f"UNLABELED {path.name}")  # valid, but `expected` is still null
    print(f"\n{len(paths)} gold file(s): {labeled_count} labeled, {len(paths) - labeled_count} unlabeled; "
          f"{bad} with errors")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
