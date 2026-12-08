import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import label_view  # noqa: E402

TARGET = "0000000009-26-000009"
FIRST_RELEASE_MESSAGE = "FIRST RELEASE FOR THIS TICKER IN OUR DATA"


def make_record(accession, ticker, accepted_at, form="8-K", items=("2.02",), sections=None):
    """A fake ingest record. `accepted_at` is an ISO string like "2026-07-17T01:30:00Z"."""
    if sections is None:
        sections = [
            {"key": "2.02", "text": f"Item 2.02 of {accession}", "source": "primary"},
            {"key": "EX-99.1", "text": f"Exhibit of {accession}", "source": "EX-99.1"},
        ]
    return {
        "filing": {
            "cik": 1, "ticker": ticker, "accession": accession, "form": form, "filed_date": accepted_at[:10],
            "accepted_at": accepted_at, "items": list(items), "primary_url": f"https://www.sec.gov/{accession}.htm",
        },
        "sections": sections,
    }


def iso(day: date) -> str:
    """15:00 UTC on a day (10:00 or 11:00 in New York, the same date)."""
    return datetime(day.year, day.month, day.day, 15, tzinfo=timezone.utc).isoformat()


def run(tmp_path, records, accession):
    """Write the records as filings.jsonl and run the script. Returns (exit code, view dir, labels dir)."""
    jsonl = tmp_path / "filings.jsonl"
    jsonl.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    view_dir, labels_dir = tmp_path / "views", tmp_path / "labels"
    args = [accession, "--jsonl", str(jsonl), "--view-dir", str(view_dir), "--labels-dir", str(labels_dir)]
    return label_view.main(args), view_dir, labels_dir


def read_view(view_dir, accession=TARGET):
    return (view_dir / f"{accession}.html").read_text(encoding="utf-8")


def test_previous_release_is_the_latest_earlier_earnings_8k_of_the_same_ticker():
    records = [
        make_record("0000000001-25-000001", "AAPL", "2025-01-30T21:00:00Z"),
        make_record("0000000002-25-000002", "AAPL", "2025-05-01T21:00:00Z"),
        make_record("0000000003-25-000003", "AAPL", "2025-07-31T21:00:00Z"),  # the previous release
        make_record("0000000004-25-000004", "AAPL", "2025-09-15T21:00:00Z", items=("5.02",)),  # not earnings
        make_record("0000000005-25-000005", "AAPL", "2025-08-10T21:00:00Z", form="10-Q", items=()),  # not an 8-K
        make_record("0000000006-25-000006", "MSFT", "2025-09-20T21:00:00Z"),  # another ticker
        make_record("0000000007-26-000007", "AAPL", "2026-01-29T21:00:00Z"),  # later than the target
        make_record(TARGET, "AAPL", "2025-10-30T21:00:00Z"),
    ]
    target = records[-1]
    earlier = label_view.earlier_releases(records, target)
    assert [r["filing"]["accession"] for r in earlier] == [
        "0000000003-25-000003", "0000000002-25-000002", "0000000001-25-000001",
    ]


def test_release_date_is_the_new_york_date():
    # 01:30 UTC on 07-17 is 21:30 on 07-16 in New York (EDT).
    record = make_record(TARGET, "UNH", "2026-07-17T01:30:00Z")
    assert label_view.release_date(record) == date(2026, 7, 16)
    assert label_view.release_date(make_record(TARGET, "UNH", "2026-07-17T01:30:00+00:00")) == date(2026, 7, 16)


@pytest.mark.parametrize("days, warns", [(130, True), (90, False), (40, True), (125, False), (45, False)])
def test_gap_warning_only_outside_45_to_125_days(tmp_path, capsys, days, warns):
    previous_day = date(2026, 1, 15)
    records = [
        make_record("0000000001-26-000001", "AAPL", iso(previous_day)),
        make_record(TARGET, "AAPL", iso(previous_day + timedelta(days=days))),
    ]
    code, views, _ = run(tmp_path, records, TARGET)
    assert code == 0
    assert f"Gap: {days} days" in capsys.readouterr().out
    assert ("WARNING" in read_view(views)) == warns


def test_first_release_for_a_ticker_says_so(tmp_path, capsys):
    records = [
        make_record("0000000001-26-000001", "MSFT", iso(date(2026, 1, 15))),  # another ticker
        make_record(TARGET, "AAPL", iso(date(2026, 4, 15))),
    ]
    code, views, _ = run(tmp_path, records, TARGET)
    assert code == 0
    assert FIRST_RELEASE_MESSAGE in capsys.readouterr().out
    assert FIRST_RELEASE_MESSAGE in read_view(views)


def test_earlier_releases_before_the_previous_one_are_listed(tmp_path, capsys):
    records = [make_record(f"000000000{i}-25-00000{i}", "AAPL", iso(date(2025, i, 10))) for i in range(1, 7)]
    records.append(make_record(TARGET, "AAPL", iso(date(2025, 8, 20))))
    run(tmp_path, records, TARGET)
    out = capsys.readouterr().out
    assert "Previous release: 0000000006-25-000006" in out
    assert out.count("Earlier:") == 4  # releases 5, 4, 3, 2; release 1 is not listed
    assert "0000000001-25-000001" not in out


def test_html_escapes_the_text_marks_terms_and_keeps_the_text_exact(tmp_path):
    text = "Outlook: <script>alert(1)</script> & we expect growth.\nSecond line  with   spaces\n\n"
    records = [
        make_record("0000000001-26-000001", "AAPL", iso(date(2026, 1, 15))),
        make_record(TARGET, "AAPL", iso(date(2026, 4, 15)), sections=[
            {"key": "2.02", "text": text, "source": "primary"},
            {"key": "7.01", "text": "NOT SHOWN: Regulation FD", "source": "primary"},
            {"key": "EX-99.1", "text": "Exhibit text, full year", "source": "EX-99.1"},
        ]),
    ]
    code, views, _ = run(tmp_path, records, TARGET)
    page = read_view(views)

    assert code == 0
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert "<mark>Outlook</mark>" in page and "<mark>expect</mark>" in page and "<mark>full year</mark>" in page
    assert "NOT SHOWN" not in page  # Item 7.01 is outside the guide's scope

    pres = re.findall(r"<pre>(.*?)</pre>", page, flags=re.DOTALL)
    assert len(pres) == 4  # this release: 2.02 and EX-99.1; previous release: 2.02 and EX-99.1
    restored = [html.unescape(re.sub(r"</?mark>", "", pre)) for pre in pres]
    assert restored[0] == text
    assert restored[1] == "Exhibit text, full year"
    assert page.index("PREVIOUS RELEASE") > page.index("Exhibit text")


def test_count_hits_is_case_insensitive():
    counts = label_view.count_hits("Outlook outlook OUTLOOK. Full year, full  year.")
    assert counts["outlook"] == 3
    assert counts["full year"] == 1  # the double space is a different text
    assert counts["guidance"] == 0


def test_template_is_created_once_and_never_overwritten(tmp_path, capsys):
    records = [
        make_record("0000000001-26-000001", "AAPL", iso(date(2026, 1, 15))),
        make_record(TARGET, "AAPL", iso(date(2026, 4, 15))),
    ]
    code, views, labels = run(tmp_path, records, TARGET)
    label = labels / f"{TARGET}.md"
    assert code == 0 and "template created" in capsys.readouterr().out
    assert (views / f"{TARGET}.html").exists()  # the view is in its own folder, not with the labels
    template = label.read_text(encoding="utf-8")
    assert TARGET in template and "AAPL" in template and "0000000001-26-000001" in template
    assert "started_at: 20" in template

    label.write_text("MY HAND LABEL", encoding="utf-8")
    code, _, _ = run(tmp_path, records, TARGET)
    assert code == 0 and "left untouched" in capsys.readouterr().out
    assert label.read_text(encoding="utf-8") == "MY HAND LABEL"


@pytest.mark.parametrize("accession", ["0000000099-26-000099", "0000000002-26-000002"])
def test_unknown_accession_and_a_10q_exit_with_code_1(tmp_path, capsys, accession):
    records = [
        make_record(TARGET, "AAPL", iso(date(2026, 4, 15))),
        make_record("0000000002-26-000002", "AAPL", iso(date(2026, 5, 1)), form="10-Q", items=()),
    ]
    code, views, labels = run(tmp_path, records, accession)
    assert code == 1
    assert "ERROR" in capsys.readouterr().err
    assert not views.exists() and not labels.exists()  # nothing was written
