import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_gold  # noqa: E402
from extraction_schema import GoldFile  # noqa: E402

DEV = "0000000001-26-000001"
TEST_POOL = "0000000002-26-000002"
EXHIBIT = "Outlook\nAdjusted EPS | $19.50 to $20.00\nRevenue grew. Revenue grew.\n"
LABEL = {"guidance_direction": "initiated", "comparable_direction": None, "mixed": False,
         "note": None, "primary_item_index": 0, "prior_accession": None}


def make_item(**changes) -> dict:
    item = {
        "metric": "adjusted EPS", "metric_class": "eps", "metric_name": None, "adjusted": True,
        "basis": "reported", "scope": "company", "period": {"type": "fiscal_year", "fiscal_year": 2026, "quarter": None},
        "low": 19.5, "high": 20.0, "unit": "usd_per_share", "band": None, "text_value": None, "column": None,
        "prior_low": None, "prior_high": None, "prior_band": None, "prior_source": "none", "prior_as_of": None,
        "quote": "Adjusted EPS | $19.50 to $20.00", "section_key": "EX-99.1",
    }
    item.update(changes)
    return item


@pytest.fixture
def repo(tmp_path):
    """filings.jsonl with two releases, a dev set with only the first, and an empty gold dir."""
    records = [
        {"filing": {"accession": a, "ticker": "AAPL", "form": "8-K", "items": ["2.02"]},
         "sections": [{"key": "2.02", "text": "Item 2.02 text"}, {"key": "EX-99.1", "text": EXHIBIT}]}
        for a in (DEV, TEST_POOL)
    ]
    (tmp_path / "filings.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    (tmp_path / "dev-set.csv").write_text(f"accession,ticker,release_date,role\n{DEV},AAPL,2026-04-15,random\n",
                                          encoding="utf-8")
    (tmp_path / "gold").mkdir()
    return tmp_path


def write_gold(repo, accession=DEV, file_name=None, items=None, expected=LABEL) -> Path:
    gold = check_gold.skeleton(accession)
    gold["extraction"]["items"] = [make_item()] if items is None else items
    gold["expected"] = expected
    path = repo / "gold" / f"{file_name or accession}.json"
    path.write_text(json.dumps(gold), encoding="utf-8")
    return path


def run(repo, *argv):
    paths = ["--gold-dir", str(repo / "gold"), "--dev-set", str(repo / "dev-set.csv"),
             "--jsonl", str(repo / "filings.jsonl")]
    return check_gold.main([*argv, *paths])


def test_a_valid_labeled_file_is_ok(repo, capsys):
    # A date string still parses in strict mode.
    write_gold(repo, items=[make_item(prior_source="in_release", prior_low=17.75, prior_as_of="2026-01-27")])
    assert run(repo) == 0
    out = capsys.readouterr().out
    assert f"OK        {DEV}.json" in out and "1 labeled, 0 unlabeled; 0 with errors" in out


def test_a_valid_unlabeled_file_is_listed_as_unlabeled(repo, capsys):
    write_gold(repo, expected=None)
    assert run(repo) == 0
    out = capsys.readouterr().out
    assert f"UNLABELED {DEV}.json" in out and "OK " not in out
    assert "0 labeled, 1 unlabeled; 0 with errors" in out


@pytest.mark.parametrize("kwargs, message", [
    ({"accession": TEST_POOL}, "is not a dev release"),
    ({"items": [make_item(quote="Adjusted EPS $19.50 to $20.00")]}, "quote not found"),  # browser copy, no " | "
    ({"items": [make_item(section_key="EX-99.2")]}, "section 'EX-99.2' is not in this filing"),
    ({"items": [make_item(quote="Revenue grew.")]}, "ambiguous, quote found 2 times"),
    ({"file_name": "0000000001-26-000099"}, "does not match accession"),
    ({"items": [make_item(metric_class="sales")]}, "schema: extraction.items.0.metric_class"),
    ({"items": [make_item(low="19.5")]}, "schema: extraction.items.0.low"),  # strict: a string is not a number
    ({"items": [make_item(adjusted=1)]}, "schema: extraction.items.0.adjusted"),  # strict: 1 is not a boolean
])
def test_errors_are_reported_and_exit_code_is_1(repo, capsys, kwargs, message):
    path = write_gold(repo, **kwargs)
    assert run(repo, str(path)) == 1
    out = capsys.readouterr().out
    assert f"ERROR     {path.name}" in out and message in out


def test_count_occurrences_counts_overlaps():
    assert check_gold.count_occurrences("aaa", "aa") == 2
    assert check_gold.count_occurrences("abc", "x") == 0


def test_new_writes_a_valid_skeleton_and_never_overwrites(repo, capsys):
    assert run(repo, "--new", DEV) == 0
    path = repo / "gold" / f"{DEV}.json"
    skeleton = json.loads(path.read_text(encoding="utf-8"))
    assert skeleton["labeler"] == "arav" and skeleton["expected"] is None
    GoldFile.model_validate(skeleton)

    path.write_text("MY GOLD FILE", encoding="utf-8")
    assert run(repo, "--new", DEV) == 1
    assert "already exists" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == "MY GOLD FILE"


def test_new_refuses_a_test_pool_release(repo, capsys):
    assert run(repo, "--new", TEST_POOL) == 1
    assert "not a dev release" in capsys.readouterr().err
    assert not (repo / "gold" / f"{TEST_POOL}.json").exists()
