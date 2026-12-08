"""Show one earnings release for hand-labeling, next to the same ticker's previous release.

What it does: reads data/filings.jsonl and, for one earnings 8-K (Item 2.02), writes
data/label_view/<ACCESSION>.html. The page has the release's Item 2.02 and EX-99.* sections with
the checklist search terms highlighted, a hit-count table, and the previous earnings release of
the same ticker (with the day gap, in America/New_York dates, and a WARNING if the gap is outside
45-125 days). It also creates an empty label template labels/<ACCESSION>.md at the repo root,
but never overwrites one that exists. The HTML views are throwaway (data/ is gitignored); the
labels are your hand-made data, so labels/ is tracked by git: commit them.

When to use it: when you hand-label a release (notes/labeling-guide.md, "Labeler checklist" step
1 and 3). It is READ-ONLY on the data: it reads only filings.jsonl and shows no extraction,
citation, prediction or label data, so nothing can anchor your label. No network.

Section text is shown unchanged, so a quote copied from the page matches the stored text exactly.
The only addition is <mark> around the search terms. Search terms match as plain text, so "expect"
also marks the start of "expected".

Example:
    python scripts/label_view.py 0000320193-21-000009
    python scripts/label_view.py 0000320193-21-000009 --open
"""

import argparse
import html
import json
import re
import sys
import webbrowser
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
NY = ZoneInfo("America/New_York")  # earnings releases are dated by New York time (guide, C4)

# Search terms from the labeler checklist, step 1.
SEARCH_TERMS = [
    "outlook", "guidance", "expect", "anticipate", "forecast", "full year",
    "fiscal", "continue to", "project", "previously", "prior", "unchanged",
]
# One pattern for all terms, so counting and highlighting always agree.
TERM_RE = re.compile("|".join(re.escape(term) for term in SEARCH_TERMS), re.IGNORECASE)

# The previous release should be about one quarter earlier; outside this range, warn (guide, step 3).
MIN_GAP_DAYS = 45
MAX_GAP_DAYS = 125
EARLIER_SHOWN = 4  # releases listed before the previous one

CSS = """
body { font-family: sans-serif; max-width: 70em; margin: 1em auto; padding: 0 1em; }
pre { white-space: pre-wrap; background: #f6f6f6; border: 1px solid #ccc; padding: 0.7em; }
mark { background: #ffe066; }
table { border-collapse: collapse; }
td, th { border: 1px solid #ccc; padding: 2px 6px; text-align: center; }
.box { border: 2px solid #888; padding: 0.5em 1em; margin: 1em 0; }
.warn { color: #b00020; font-weight: bold; }
"""


def load_records(path: Path) -> list[dict]:
    """Every record in filings.jsonl (one JSON object per line)."""
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def is_earnings_8k(record: dict) -> bool:
    """An 8-K that reports results (Item 2.02)."""
    filing = record["filing"]
    return filing["form"] == "8-K" and "2.02" in (filing.get("items") or [])


def accepted_at(record: dict) -> datetime:
    """When the SEC accepted the filing, as a timezone-aware datetime (UTC if none is stored)."""
    when = datetime.fromisoformat(record["filing"]["accepted_at"])
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def release_date(record: dict) -> date:
    """The release date in America/New_York: 01:30 UTC on 07-17 is still 07-16 in New York."""
    return accepted_at(record).astimezone(NY).date()


def earlier_releases(records: list[dict], record: dict) -> list[dict]:
    """Earlier earnings 8-Ks of the same ticker, newest first. The first one is the previous release."""
    ticker, accession = record["filing"]["ticker"], record["filing"]["accession"]
    when = accepted_at(record)
    earlier = [
        r for r in records
        if is_earnings_8k(r)
        and r["filing"]["ticker"] == ticker
        and r["filing"]["accession"] != accession
        and accepted_at(r) < when
    ]
    return sorted(earlier, key=accepted_at, reverse=True)


def gap_days(record: dict, previous: dict) -> int:
    """Days between the two New York release dates."""
    return (release_date(record) - release_date(previous)).days


def gap_warning(gap: int) -> str:
    """A WARNING line if the gap is outside 45-125 days, else an empty string."""
    if MIN_GAP_DAYS <= gap <= MAX_GAP_DAYS:
        return ""
    return f"WARNING: gap of {gap} days is outside {MIN_GAP_DAYS}-{MAX_GAP_DAYS} days. Check this is the right previous release."


def previous_lines(record: dict, earlier: list[dict]) -> list[str]:
    """The previous-release facts as plain lines, used for both the terminal and the HTML box."""
    if not earlier:
        return ["FIRST RELEASE FOR THIS TICKER IN OUR DATA"]
    previous = earlier[0]
    gap = gap_days(record, previous)
    lines = [
        f"Previous release: {previous['filing']['accession']} ({release_date(previous)})",
        f"Gap: {gap} days",
    ]
    if gap_warning(gap):
        lines.append(gap_warning(gap))
    for older in earlier[1 : 1 + EARLIER_SHOWN]:
        lines.append(f"Earlier: {older['filing']['accession']} ({release_date(older)})")
    return lines


def shown_sections(record: dict) -> list[dict]:
    """Item 2.02 and every EX-99.* section, in stored order (the guide's scope; 7.01 and 8.01 are not shown)."""
    return [s for s in record["sections"] if s["key"] == "2.02" or s["key"].startswith("EX-99")]


def count_hits(text: str) -> dict[str, int]:
    """How many times each search term appears in the text (case-insensitive)."""
    counts = dict.fromkeys(SEARCH_TERMS, 0)
    for match in TERM_RE.finditer(text):
        counts[match.group().lower()] += 1
    return counts


def highlight(text: str) -> str:
    """HTML for a section: escape the text FIRST, then wrap search terms in <mark>.

    Escaping first means nothing in a filing can inject HTML. Marking afterwards is safe: the
    only things escaping adds are &amp; &lt; &gt;, and no search term can match inside those.
    """
    escaped = html.escape(text, quote=False)
    return TERM_RE.sub(lambda match: f"<mark>{match.group()}</mark>", escaped)


def sections_html(sections: list[dict]) -> str:
    """One heading and one <pre> per section. The text inside <pre> is the stored text, nothing more."""
    if not sections:
        return "<p>No Item 2.02 or EX-99.* section is stored for this filing.</p>"
    parts = []
    for section in sections:
        key, text = html.escape(section["key"]), section["text"]
        parts.append(f"<h3>{key} ({len(text):,} characters)</h3>\n<pre>{highlight(text)}</pre>")
    return "\n".join(parts)


def hit_table_html(sections: list[dict]) -> str:
    """Rows = sections, columns = search terms. Zero hits are left blank."""
    head = "".join(f"<th>{html.escape(term)}</th>" for term in SEARCH_TERMS)
    rows = []
    for section in sections:
        counts = count_hits(section["text"])
        cells = "".join(f"<td>{counts[term] or ''}</td>" for term in SEARCH_TERMS)
        rows.append(f"<tr><th>{html.escape(section['key'])}</th>{cells}</tr>")
    return f"<table>\n<tr><th></th>{head}</tr>\n" + "\n".join(rows) + "\n</table>"


def render_html(record: dict, earlier: list[dict]) -> str:
    """The whole page, in the order the guide's checklist reads it."""
    filing = record["filing"]
    when = accepted_at(record)
    url = filing["primary_url"]
    link = f'<a href="{html.escape(url)}">{html.escape(url)}</a>' if url.startswith("https://") else html.escape(url)
    box = "\n".join(
        f'<p class="warn">{html.escape(line)}</p>' if line.startswith(("WARNING", "FIRST")) else f"<p>{html.escape(line)}</p>"
        for line in previous_lines(record, earlier)
    )
    sections = shown_sections(record)
    page = [
        f"<h1>{html.escape(filing['ticker'])} {html.escape(filing['accession'])}</h1>",
        f"<p>Form {html.escape(filing['form'])}. Release date (New York): <b>{release_date(record)}</b><br>",
        f"accepted_at: {when.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S} UTC = {when.astimezone(NY):%Y-%m-%d %H:%M:%S} New York<br>",
        f"{link}</p>",
        f'<div class="box">\n{box}\n</div>',
        "<h2>Search term hits</h2>",
        hit_table_html(sections),
        "<h2>This release</h2>",
        sections_html(sections),
    ]
    if earlier:
        page += ["<h2>PREVIOUS RELEASE</h2>", sections_html(shown_sections(earlier[0]))]
    title = html.escape(f"{filing['ticker']} {filing['accession']}")
    body = "\n".join(page)
    return f'<!doctype html>\n<html><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head>\n<body>\n{body}\n</body></html>\n'


def template_text(record: dict, earlier: list[dict], now: datetime) -> str:
    """An empty label file with the fields from the guide (Record step and worked examples)."""
    filing = record["filing"]
    if earlier:
        previous = f"{earlier[0]['filing']['accession']} (gap {gap_days(record, earlier[0])} days)"
    else:
        previous = "none (first release for this ticker in our data)"
    return f"""# Label {filing['accession']}

- accession: {filing['accession']}
- ticker: {filing['ticker']}
- release date (New York): {release_date(record)}
- previous release: {previous}
- label:
- primary item:
  - metric:
  - metric_class:
  - metric_name:
  - period:
  - adjusted:
  - basis:
  - unit:
- value now:
- prior value:
- prior source:
- quote:
- section_key:
- comparable_direction:
- mixed:
- notes:
- started_at: {now.isoformat(timespec="seconds")}
- finished_at:
- minutes:
"""


def write_template(path: Path, record: dict, earlier: list[dict]) -> bool:
    """Create the label template. Returns False, and changes nothing, if the file already exists.

    Mode "x" fails if the file exists, so a label can never be overwritten, even by a race.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as f:
            f.write(template_text(record, earlier, datetime.now(NY)))
    except FileExistsError:
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show one earnings release for hand-labeling (read-only).")
    parser.add_argument("accession", help="accession number of an earnings 8-K, e.g. 0000320193-21-000009")
    parser.add_argument("--jsonl", type=Path, default=ROOT / "data" / "filings.jsonl")
    parser.add_argument("--view-dir", type=Path, default=ROOT / "data" / "label_view",
                        help="where the HTML view is written (default: data/label_view)")
    parser.add_argument("--labels-dir", type=Path, default=ROOT / "labels",
                        help="where the label template is written, tracked by git (default: labels)")
    parser.add_argument("--open", action="store_true", help="open the HTML page in the browser")
    args = parser.parse_args(argv)

    if not args.jsonl.exists():
        print(f"ERROR: {args.jsonl} not found", file=sys.stderr)
        return 1
    records = load_records(args.jsonl)
    record = next((r for r in records if r["filing"]["accession"] == args.accession), None)
    if record is None:
        print(f"ERROR: accession {args.accession} is not in {args.jsonl}", file=sys.stderr)
        return 1
    if not is_earnings_8k(record):
        filing = record["filing"]
        print(f"ERROR: {args.accession} is a {filing['form']} with items {filing.get('items') or []}, "
              "not an earnings 8-K (Item 2.02)", file=sys.stderr)
        return 1

    earlier = earlier_releases(records, record)
    view_path = args.view_dir / f"{args.accession}.html"
    label_path = args.labels_dir / f"{args.accession}.md"
    view_path.parent.mkdir(parents=True, exist_ok=True)
    view_path.write_text(render_html(record, earlier), encoding="utf-8")
    created = write_template(label_path, record, earlier)

    print(f"{record['filing']['ticker']} {args.accession} (release date {release_date(record)})")
    for line in previous_lines(record, earlier):
        print(f"  {line}")
    print(f"View:  {view_path}")
    print(f"Label: {label_path} ({'template created' if created else 'already exists, left untouched'})")
    if args.open:
        webbrowser.open(view_path.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
