import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import make_dev_set  # noqa: E402


def make_record(accession, ticker, accepted_at="2026-04-15T15:00:00+00:00", form="8-K", items=("2.02",), found=None):
    """A fake ingest record. `found` is the item list seen in the document (None = not recorded)."""
    record = {
        "filing": {"ticker": ticker, "accession": accession, "form": form, "accepted_at": accepted_at,
                   "items": list(items)},
        "sections": [],
    }
    if found is not None:
        record["item_keys_found"] = found
    return record


def acc(n: int) -> str:
    return f"{n:010d}-26-{n:06d}"


def fixture_files(tmp_path, records, doc_text):
    """Write filings.jsonl and one notes file under tmp_path. Returns their paths."""
    jsonl = tmp_path / "filings.jsonl"
    jsonl.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    doc = tmp_path / "guide.md"
    doc.write_text(doc_text, encoding="utf-8")
    return jsonl, doc


def thirty_releases():
    """30 tickers with one release each, plus an earlier release for T00: 31 in the population."""
    records = [make_record(acc(i), f"T{i:02d}") for i in range(1, 31)]
    records.append(make_record(acc(99), "T01", accepted_at="2026-01-15T15:00:00+00:00"))
    return records


def run(tmp_path, argv_extra=(), records=None, doc_text=""):
    jsonl, doc = fixture_files(tmp_path, records or thirty_releases(), doc_text)
    out = tmp_path / "dev-set.csv"
    code = make_dev_set.main(["--jsonl", str(jsonl), "--docs", str(doc), "--out", str(out), *argv_extra])
    return code, out


def test_population_excludes_10q_non_earnings_8k_and_metadata_mismatch():
    records = [
        make_record("0000000001-26-000001", "A"),                                  # earnings 8-K, no section list
        make_record("0000000002-26-000002", "A", found=["2.02", "9.01"]),          # document agrees with the SEC
        make_record("0000000003-26-000003", "A", form="10-Q", items=()),           # not an 8-K
        make_record("0000000004-26-000004", "A", items=("5.02",)),                 # not an earnings 8-K
        make_record("0000000005-26-000005", "A", found=["8.01", "9.01"]),          # SEC says 2.02, document has none
    ]
    pop = make_dev_set.population(records)
    assert [r["filing"]["accession"] for r in pop] == ["0000000001-26-000001", "0000000002-26-000002"]


def test_mentioned_accessions_are_found_and_split_into_three_groups():
    in_pop, in_data_only, typo = "0000000001-26-000001", "0000000003-26-000003", "0000000009-26-000009"
    records = [make_record(in_pop, "A"), make_record(in_data_only, "A", form="10-Q", items=())]
    text = f"See {in_pop} and {in_pop} again, also ({in_data_only}). Typo: {typo}. Not one: 12345-26-1."
    mentioned = make_dev_set.find_mentioned([text, "nothing here"])
    assert mentioned == {in_pop, in_data_only, typo}

    by_accession = {r["filing"]["accession"]: r for r in records}
    inside, outside, missing = make_dev_set.split_mentioned(mentioned, {in_pop}, by_accession)
    assert (inside, outside, missing) == ([in_pop], [in_data_only], [typo])


def test_same_seed_same_picks_different_seed_different_picks():
    candidates = [acc(i) for i in range(1, 51)]
    first = make_dev_set.pick_random(candidates, seed=1)
    assert first == make_dev_set.pick_random(list(reversed(candidates)), seed=1)  # input order does not matter
    assert len(first) == len(set(first)) == make_dev_set.RANDOM_COUNT
    assert set(first) != set(make_dev_set.pick_random(candidates, seed=2))


def test_prior_of_random_is_added_and_not_duplicated():
    a1, a2, a3, b1 = acc(1), acc(2), acc(3), acc(4)
    records = [
        make_record(a1, "A", "2026-01-15T15:00:00+00:00"),
        make_record(a2, "A", "2026-04-15T15:00:00+00:00"),
        make_record(a3, "A", "2026-07-15T15:00:00+00:00"),
        make_record(b1, "B", "2026-04-15T15:00:00+00:00"),  # first release of ticker B: no prior
    ]
    # a3 is picked: its prior a2 is added. a2 is also picked: its prior a1 is already mentioned.
    dev = make_dev_set.build_dev_set(records, mentioned_in_population=[a1], picks=[a3, a2, b1])
    assert dev == {a1: "mentioned", a3: "random", a2: "random", b1: "random"}

    dev = make_dev_set.build_dev_set(records, mentioned_in_population=[], picks=[a3])
    assert dev == {a3: "random", a2: "prior-of-random"}


def test_main_writes_a_sorted_csv_with_all_roles(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(make_dev_set, "EXPECTED_POPULATION", 31)
    code, out = run(tmp_path, doc_text=f"mentioned: {acc(5)}")
    assert code == 0

    with out.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ["accession", "ticker", "release_date", "role"]
    roles = [row["role"] for row in rows]
    assert roles.count("mentioned") == 1 and roles.count("random") == 20
    assert [(r["ticker"], r["release_date"], r["accession"]) for r in rows] == sorted(
        (r["ticker"], r["release_date"], r["accession"]) for r in rows)
    assert acc(5) in {r["accession"] for r in rows if r["role"] == "mentioned"}
    assert f"Total dev:         {len(rows)}" in capsys.readouterr().out


def test_main_stops_when_the_population_is_not_608(tmp_path, capsys):
    code, out = run(tmp_path)  # 31 releases, and the expected count is still 608
    assert code == 1
    assert "expected 608" in capsys.readouterr().err
    assert not out.exists()


def test_an_existing_dev_set_is_not_overwritten_without_force(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(make_dev_set, "EXPECTED_POPULATION", 31)
    jsonl, doc = fixture_files(tmp_path, thirty_releases(), "")
    out = tmp_path / "dev-set.csv"
    out.write_text("MY FROZEN DEV SET", encoding="utf-8")
    argv = ["--jsonl", str(jsonl), "--docs", str(doc), "--out", str(out)]

    assert make_dev_set.main(argv) == 1
    assert "already exists" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "MY FROZEN DEV SET"

    assert make_dev_set.main([*argv, "--force"]) == 0
    assert out.read_text(encoding="utf-8").startswith("accession,ticker,release_date,role")
