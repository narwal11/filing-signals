from datetime import date, datetime

import httpx
import pytest

import edgar

FAKE_TICKERS = {
    "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    "1": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT CORP"},
    "2": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"},
}

RECENT = {
    "accessionNumber": ["0000320193-22-000108", "0000320193-22-000050", "0000320193-21-000105"],
    "form": ["10-K", "8-K", "10-K"],
    "filingDate": ["2022-10-28", "2022-04-28", "2021-10-29"],
    "acceptanceDateTime": [
        "2022-10-27T18:01:14.000Z",
        "2022-04-28T16:30:00.000Z",
        "2021-10-28T18:04:28.000Z",
    ],
    "reportDate": ["2022-09-24", "", "2021-09-25"],
    "items": ["", "2.02,9.01", ""],
    "primaryDocument": ["aapl-20220924.htm", "aapl-8k.htm", "aapl-20210925.htm"],
}
OLD_PAGE = {
    "accessionNumber": ["0001193125-10-238044"],
    "form": ["10-K"],
    "filingDate": ["2010-10-27"],
    "acceptanceDateTime": ["2010-10-27T17:00:00.000Z"],
    "reportDate": ["2010-09-25"],
    "items": [""],
    "primaryDocument": ["d10k.htm"],
}

DOC_PATH = "/Archives/edgar/data/320193/000032019322000108/aapl-20220924.htm"
DOC_URL = "https://www.sec.gov" + DOC_PATH


@pytest.fixture(autouse=True)
def sleeps(monkeypatch):
    """Replace time.sleep so tests run fast. Returns the list of requested delays."""
    delays = []
    monkeypatch.setattr(edgar.time, "sleep", delays.append)
    return delays


def sec_handler(request: httpx.Request) -> httpx.Response:
    """A tiny fake SEC: tickers, Apple's submissions, one older page, one document."""
    path = request.url.path
    if path == "/files/company_tickers.json":
        return httpx.Response(200, json=FAKE_TICKERS)
    if path == "/submissions/CIK0000320193.json":
        return httpx.Response(
            200,
            json={
                "name": "Apple Inc.",
                "filings": {
                    "recent": RECENT,
                    "files": [
                        {
                            "name": "CIK0000320193-submissions-001.json",
                            "filingFrom": "1994-01-26",
                            "filingTo": "2015-12-31",
                        }
                    ],
                },
            },
        )
    if path == "/submissions/CIK0000320193-submissions-001.json":
        return httpx.Response(200, json=OLD_PAGE)
    if path == DOC_PATH:
        return httpx.Response(200, content=b"<html>10-K body</html>")
    return httpx.Response(404)


def make_edgar(tmp_path, handler=sec_handler):
    """Return (EdgarClient, paths). `paths` records the URL path of every network request."""
    paths = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return handler(request)

    http = httpx.Client(transport=httpx.MockTransport(recording_handler))
    return edgar.EdgarClient(http, cache_dir=tmp_path), paths


# ---- ticker_to_cik --------------------------------------------------------


def test_apple_lookup(tmp_path):
    client, _ = make_edgar(tmp_path)
    assert client.ticker_to_cik("AAPL") == 320193


def test_lowercase_lookup(tmp_path):
    client, _ = make_edgar(tmp_path)
    assert client.ticker_to_cik("aapl") == 320193


def test_dot_ticker_converted_to_dash(tmp_path):
    client, _ = make_edgar(tmp_path)
    assert client.ticker_to_cik("BRK.B") == 1067983


def test_unknown_ticker_raises(tmp_path):
    client, _ = make_edgar(tmp_path)
    with pytest.raises(ValueError, match="Unknown ticker"):
        client.ticker_to_cik("NOPE")


def test_tickers_file_fetched_only_once(tmp_path):
    client, paths = make_edgar(tmp_path)
    client.ticker_to_cik("AAPL")
    client.ticker_to_cik("MSFT")
    client.ticker_to_cik("aapl")
    assert paths == ["/files/company_tickers.json"]


# ---- list_filings ---------------------------------------------------------


def test_form_filtering(tmp_path):
    client, _ = make_edgar(tmp_path)
    result = client.list_filings("AAPL", ["8-K"])
    assert [f.form for f in result] == ["8-K"]


def test_date_filtering_and_sorting(tmp_path):
    client, _ = make_edgar(tmp_path)
    result = client.list_filings(
        "AAPL", ["10-K", "8-K"], since=date(2021, 11, 1), until=date(2022, 10, 27)
    )
    assert [f.filed_date for f in result] == [date(2022, 4, 28)]

    everything = client.list_filings("AAPL", ["10-K"])
    assert [f.filed_date for f in everything] == [
        date(2010, 10, 27),
        date(2021, 10, 29),
        date(2022, 10, 28),
    ]


def test_list_filings_for_cik_uses_the_given_cik_and_ticker_label(tmp_path):
    client, paths = make_edgar(tmp_path)
    result = client.list_filings_for_cik(320193, "OLD", ["10-K"], since=date(2021, 1, 1), until=date(2021, 12, 31))
    assert [(f.cik, f.ticker, f.filed_date) for f in result] == [(320193, "OLD", date(2021, 10, 29))]
    assert "/files/company_tickers.json" not in paths  # no ticker lookup needed


# ---- read_cik_history -----------------------------------------------------

HISTORY_HEADER = "ticker,cik,valid_from,valid_to,note\n"


def test_cik_history_parses_windows_oldest_first(tmp_path):
    path = tmp_path / "h.csv"
    path.write_text(HISTORY_HEADER + "xom,2115436,2026-07-01,,new\nXOM,34088,,2026-06-30,\"old, NJ\"\n", encoding="utf-8")
    assert edgar.read_cik_history(path) == {
        "XOM": [
            edgar.CikWindow(34088, None, date(2026, 6, 30)),
            edgar.CikWindow(2115436, date(2026, 7, 1), None),
        ]
    }


def test_missing_cik_history_file_means_no_history(tmp_path):
    assert edgar.read_cik_history(tmp_path / "nope.csv") == {}


@pytest.mark.parametrize("old_to", ["", "2026-07-01"])  # open-ended, or ending on the new start day
def test_overlapping_cik_windows_are_rejected(tmp_path, old_to):
    path = tmp_path / "h.csv"
    path.write_text(HISTORY_HEADER + f"XOM,34088,,{old_to},\nXOM,2115436,2026-07-01,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="overlapping"):
        edgar.read_cik_history(path)


def test_the_repo_cik_history_file_is_valid():
    history = edgar.read_cik_history()  # the real cik_history.csv
    assert [w.cik for w in history["XOM"]] == [34088, 2115436]


def test_old_page_skipped_when_it_ends_before_since(tmp_path):
    client, paths = make_edgar(tmp_path)
    client.list_filings("AAPL", ["10-K"], since=date(2021, 1, 1))
    assert "/submissions/CIK0000320193-submissions-001.json" not in paths


def test_primary_url(tmp_path):
    client, _ = make_edgar(tmp_path)
    filing = client.list_filings("AAPL", ["10-K"], since=date(2022, 1, 1))[0]
    assert filing.primary_url == DOC_URL


def test_items_and_dates_parsing(tmp_path):
    client, _ = make_edgar(tmp_path)
    eight_k = client.list_filings("AAPL", ["8-K"])[0]
    assert eight_k.items == ("2.02", "9.01")
    assert eight_k.report_date is None
    assert eight_k.accepted_at == datetime.fromisoformat("2022-04-28T16:30:00+00:00")
    assert eight_k.accepted_at_raw == "2022-04-28T16:30:00.000Z"  # the exact SEC string, unparsed
    assert eight_k.company == "Apple Inc."

    ten_k = client.list_filings("AAPL", ["10-K"], since=date(2022, 1, 1))[0]
    assert ten_k.items == ()


# ---- caching --------------------------------------------------------------


def test_second_get_uses_disk_cache(tmp_path):
    client, paths = make_edgar(tmp_path)
    first = client.get(DOC_URL)
    second = client.get(DOC_URL)
    assert first == second == b"<html>10-K body</html>"
    assert paths == [DOC_PATH]  # only the first call hit the network
    assert (tmp_path / DOC_PATH.lstrip("/")).exists()


def test_crash_while_caching_leaves_no_cache_file(tmp_path, monkeypatch):
    client, paths = make_edgar(tmp_path)
    cached = tmp_path / DOC_PATH.lstrip("/")

    def crash(src, dst):
        raise OSError("simulated crash before the rename")

    monkeypatch.setattr(edgar.os, "replace", crash)
    with pytest.raises(OSError):
        client.get(DOC_URL)
    assert not cached.exists()  # the final path is never half-written

    monkeypatch.undo()
    assert client.get(DOC_URL) == b"<html>10-K body</html>"  # the next run downloads it again
    assert cached.read_bytes() == b"<html>10-K body</html>"
    assert paths == [DOC_PATH, DOC_PATH]


def test_submissions_are_not_cached(tmp_path):
    client, paths = make_edgar(tmp_path)
    client.list_filings("AAPL", ["10-K"], since=date(2021, 1, 1))
    client.list_filings("AAPL", ["10-K"], since=date(2021, 1, 1))
    assert paths.count("/submissions/CIK0000320193.json") == 2
    assert not (tmp_path / "submissions").exists()


def test_download_returns_document_bytes(tmp_path):
    client, paths = make_edgar(tmp_path)
    filing = client.list_filings("AAPL", ["10-K"], since=date(2022, 1, 1))[0]
    assert client.download(filing) == b"<html>10-K body</html>"
    assert client.download(filing) == b"<html>10-K body</html>"
    assert paths.count(DOC_PATH) == 1


def test_cache_path_cannot_escape_cache_dir(tmp_path):
    client, _ = make_edgar(tmp_path)
    with pytest.raises(ValueError, match="Unsafe cache path"):
        client.get("https://www.sec.gov/Archives/../../outside.htm")


# ---- retries --------------------------------------------------------------


def test_429_then_200_succeeds_after_retry(tmp_path, sleeps):
    responses = [httpx.Response(429), httpx.Response(200, content=b"ok")]
    client, paths = make_edgar(tmp_path, handler=lambda request: responses.pop(0))
    assert client.get(DOC_URL) == b"ok"
    assert len(paths) == 2
    assert 1 in sleeps  # waited 1 second before the retry


def test_gives_up_after_max_retries(tmp_path, sleeps):
    client, paths = make_edgar(tmp_path, handler=lambda request: httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        client.get(DOC_URL)
    assert len(paths) == 6  # 1 try + 5 retries
    assert [s for s in sleeps if s >= 1] == [1, 2, 4, 8, 16]


def test_403_is_not_retried_and_says_what_to_check(tmp_path, sleeps):
    client, paths = make_edgar(tmp_path, handler=lambda request: httpx.Response(403))
    with pytest.raises(edgar.SecAccessDeniedError, match="SEC_USER_AGENT"):
        client.get(DOC_URL)
    assert len(paths) == 1  # one request only: retrying while blocked makes it worse
    assert [s for s in sleeps if s >= 1] == []


def test_retry_after_longer_than_the_backoff_is_waited(tmp_path, sleeps):
    responses = [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, content=b"ok")]
    client, _ = make_edgar(tmp_path, handler=lambda request: responses.pop(0))
    assert client.get(DOC_URL) == b"ok"
    assert [s for s in sleeps if s >= 1] == [7]  # the normal backoff would have been 1


def test_retry_after_is_capped(tmp_path, sleeps):
    responses = [httpx.Response(503, headers={"Retry-After": "3600"}), httpx.Response(200, content=b"ok")]
    client, _ = make_edgar(tmp_path, handler=lambda request: responses.pop(0))
    client.get(DOC_URL)
    assert [s for s in sleeps if s >= 1] == [edgar.MAX_RETRY_AFTER]


def test_retry_after_as_a_date_falls_back_to_the_normal_backoff(tmp_path, sleeps):
    date_header = {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}
    responses = [httpx.Response(429, headers=date_header), httpx.Response(200, content=b"ok")]
    client, _ = make_edgar(tmp_path, handler=lambda request: responses.pop(0))
    client.get(DOC_URL)
    assert [s for s in sleeps if s >= 1] == [1]


def test_connection_error_is_retried(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, content=b"ok")

    client, _ = make_edgar(tmp_path, handler=handler)
    assert client.get(DOC_URL) == b"ok"
    assert len(calls) == 2


def test_404_is_not_retried(tmp_path):
    client, paths = make_edgar(tmp_path, handler=lambda request: httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        client.get(DOC_URL)
    assert len(paths) == 1


# ---- rate limiting --------------------------------------------------------


def test_rate_limit_applies_to_network_requests_only(tmp_path, sleeps, monkeypatch):
    monkeypatch.setattr(edgar.time, "monotonic", lambda: 100.0)  # time stands still
    client, _ = make_edgar(tmp_path)

    client.get(DOC_URL)  # 1st request: nothing to wait for
    assert sleeps == []

    client.get(DOC_URL)  # cache hit: still no waiting
    assert sleeps == []

    client.get(DOC_URL, cache=False)  # 2nd real request, 0s after the first
    assert sleeps == [pytest.approx(1 / 8)]


# ---- exhibits -------------------------------------------------------------

EARNINGS_8K = edgar.Filing(
    cik=320193,
    ticker="AAPL",
    company="Apple Inc.",
    accession="0000320193-25-000077",
    form="8-K",
    filed_date=date(2025, 10, 30),
    accepted_at=None,
    report_date=date(2025, 10, 30),
    items=("2.02", "9.01"),
    primary_document="aapl-20251030.htm",
)
INDEX_PATH = "/Archives/edgar/data/320193/000032019325000077/0000320193-25-000077-index.htm"

# Trimmed copy of a real EDGAR filing index page.
INDEX_HTML = """<html><body>
<table class="tableFile" summary="Document Format Files">
  <tr><th scope="col">Seq</th><th scope="col">Description</th><th scope="col">Document</th>
      <th scope="col">Type</th><th scope="col">Size</th></tr>
  <tr><td>1</td><td>8-K</td>
      <td><a href="/ix?doc=/Archives/edgar/data/320193/000032019325000077/aapl-20251030.htm">aapl-20251030.htm</a></td>
      <td>8-K</td><td>31207</td></tr>
  <tr><td>2</td><td>EX-99.1</td>
      <td><a href="/Archives/edgar/data/320193/000032019325000077/a8-kex991q4202509272025.htm">a8-kex991q4202509272025.htm</a></td>
      <td>EX-99.1</td><td>123456</td></tr>
  <tr><td>3</td><td>GRAPHIC</td>
      <td><a href="/Archives/edgar/data/320193/000032019325000077/logo.jpg">logo.jpg</a></td>
      <td>GRAPHIC</td><td>2048</td></tr>
  <tr><td>&nbsp;</td><td>Complete submission text file</td>
      <td>&nbsp;</td><td>&nbsp;</td><td>99999</td></tr>
</table>
</body></html>"""


def test_index_url():
    assert EARNINGS_8K.index_url == "https://www.sec.gov" + INDEX_PATH


def test_exhibits_parses_index_page(tmp_path):
    def handler(request):
        if request.url.path == INDEX_PATH:
            return httpx.Response(200, text=INDEX_HTML)
        return httpx.Response(404)

    client, paths = make_edgar(tmp_path, handler=handler)
    base = "https://www.sec.gov/Archives/edgar/data/320193/000032019325000077/"
    assert client.exhibits(EARNINGS_8K) == [
        ("8-K", base + "aapl-20251030.htm"),  # "/ix?doc=" prefix stripped
        ("EX-99.1", base + "a8-kex991q4202509272025.htm"),
        ("GRAPHIC", base + "logo.jpg"),
    ]
    assert paths == [INDEX_PATH]


# ---- SEC_USER_AGENT -------------------------------------------------------


def test_a_real_client_sends_the_user_agent_from_the_environment(tmp_path):
    client = edgar.EdgarClient(cache_dir=tmp_path)  # no mocked client: it builds its own httpx.Client
    assert client._http.headers["User-Agent"] == "test-agent test@example.com"
    client.close()


def test_missing_user_agent_is_a_clear_error_when_the_client_is_created(tmp_path, monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT")
    monkeypatch.setattr(edgar, "load_dotenv", lambda: None)  # a real .env on this machine must not fill it in
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT is not set"):
        edgar.EdgarClient(cache_dir=tmp_path)


def test_a_mocked_client_needs_no_user_agent(tmp_path, monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT")
    monkeypatch.setattr(edgar, "load_dotenv", lambda: None)
    client, _ = make_edgar(tmp_path)
    assert client.ticker_to_cik("AAPL") == 320193
