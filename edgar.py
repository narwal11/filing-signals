import csv
import json
import os
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv

CIK_HISTORY_PATH = Path(__file__).with_name("cik_history.csv")

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/{name}"
SEC_BASE_URL = "https://www.sec.gov"

MAX_REQUESTS_PER_SECOND = 8  # SEC limit is 10; we stay under it
# 403 is not here: the SEC sends it for a bad User-Agent or a blocked IP, and retrying only
# keeps hitting the SEC while we are blocked. See SecAccessDeniedError.
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRIES = 5  # 1 first try + 5 retries = 6 attempts at most
MAX_RETRY_AFTER = 60  # never wait longer than this many seconds, even if the SEC asks for more


class SecAccessDeniedError(Exception):
    """The SEC answered 403. Callers should stop making requests, not skip to the next filing."""


@dataclass(frozen=True)
class Filing:
    cik: int
    ticker: str
    company: str
    accession: str  # e.g. "0000320193-21-000105" (with dashes)
    form: str  # e.g. "10-K"
    filed_date: date
    accepted_at: datetime | None
    report_date: date | None
    items: tuple[str, ...]  # 8-K item numbers, e.g. ("2.02", "9.01")
    primary_document: str
    # The exact acceptanceDateTime string from the SEC (e.g. "2021-01-27T21:30:35.000Z"),
    # kept next to the parsed accepted_at so the timestamp can be audited later.
    accepted_at_raw: str | None = None

    @property
    def primary_url(self) -> str:
        # In the Archives path, the accession number has its dashes removed.
        accession_no_dashes = self.accession.replace("-", "")
        return (
            f"https://www.sec.gov/Archives/edgar/data/"
            f"{self.cik}/{accession_no_dashes}/{self.primary_document}"
        )

    @property
    def index_url(self) -> str:
        # The filing's index page lists every document in it (main document, exhibits, XBRL).
        accession_no_dashes = self.accession.replace("-", "")
        return (
            f"https://www.sec.gov/Archives/edgar/data/"
            f"{self.cik}/{accession_no_dashes}/{self.accession}-index.htm"
        )


@dataclass(frozen=True)
class CikWindow:
    """One CIK a ticker used, and the filing dates it covers (inclusive; None = open-ended)."""

    cik: int
    valid_from: date | None
    valid_to: date | None


def read_cik_history(path: Path = CIK_HISTORY_PATH) -> dict[str, list[CikWindow]]:
    """Read cik_history.csv: tickers whose company moved to a new CIK during our window.

    The SEC ticker file only knows today's CIK. When a company re-registers (e.g. ExxonMobil's
    2026 holding-company reorganization), its older filings sit under the old CIK. This file
    lists each CIK with the dates it was the filer. Returns {ticker: [windows, oldest first]},
    or {} if the file does not exist. Raises ValueError for windows that overlap.
    """
    if not path.exists():
        return {}
    history: dict[str, list[CikWindow]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            window = CikWindow(
                cik=int(row["cik"]),
                valid_from=date.fromisoformat(row["valid_from"]) if row["valid_from"] else None,
                valid_to=date.fromisoformat(row["valid_to"]) if row["valid_to"] else None,
            )
            history.setdefault(row["ticker"].strip().upper(), []).append(window)

    for ticker, windows in history.items():
        windows.sort(key=lambda w: w.valid_from or date.min)  # None = from the beginning
        for earlier, later in zip(windows, windows[1:]):
            # Windows must not overlap: otherwise one filing date would map to two CIKs.
            if earlier.valid_to is None or later.valid_from is None or earlier.valid_to >= later.valid_from:
                raise ValueError(f"{path.name}: {ticker} has overlapping CIK windows {earlier} and {later}")
    return history


def _parse_filings(columns: dict, cik: int, ticker: str, company: str) -> list[Filing]:
    """Turn one columnar block of the submissions JSON into Filing objects.

    The SEC stores filings as parallel lists, one list per field:
        {"accessionNumber": ["A1", "A2"], "form": ["10-K", "8-K"], ...}
    The value at index 0 of every list describes filing #1, index 1 describes
    filing #2, and so on. zip() walks all the lists in lockstep, so each loop
    pass hands us one filing's worth of values.
    """
    filings = []
    for accession, form, filed, accepted, report, items, document in zip(
        columns["accessionNumber"],
        columns["form"],
        columns["filingDate"],
        columns["acceptanceDateTime"],
        columns["reportDate"],
        columns["items"],
        columns["primaryDocument"],
    ):
        filings.append(
            Filing(
                cik=cik,
                ticker=ticker,
                company=company,
                accession=accession,
                form=form,
                filed_date=date.fromisoformat(filed),
                # Missing values come through as empty strings.
                accepted_at=datetime.fromisoformat(accepted) if accepted else None,
                report_date=date.fromisoformat(report) if report else None,
                # "2.02,9.01" -> ("2.02", "9.01"); "" -> ()
                items=tuple(i.strip() for i in items.split(",") if i.strip()),
                primary_document=document,
                accepted_at_raw=accepted or None,
            )
        )
    return filings


def _user_agent() -> str:
    """The contact string the SEC requires on every request, from SEC_USER_AGENT (or the .env file).

    Read when a client is created, not when this module is imported, so importing edgar
    (for example in a test) never needs the variable.
    """
    load_dotenv()  # fills in variables from .env; never overrides ones already set
    value = os.environ.get("SEC_USER_AGENT", "").strip()
    if not value:
        raise RuntimeError(
            "SEC_USER_AGENT is not set. Put a line like 'SEC_USER_AGENT=Your Name your.email@example.com' "
            "in .env: the SEC requires a contact string on every request."
        )
    return value


def _retry_after_seconds(response: httpx.Response) -> int:
    """Seconds the server asked us to wait (Retry-After header), capped; 0 if absent or not a number.

    The header can also be a date; that form is ignored and the normal backoff applies.
    """
    value = response.headers.get("Retry-After", "")
    return min(int(value), MAX_RETRY_AFTER) if value.isdigit() else 0


class EdgarClient:
    """Talks to the SEC. Every request goes through get(), which handles
    the disk cache, rate limit, and retries in one place."""

    def __init__(self, client: httpx.Client | None = None, cache_dir: Path = Path("data/cache")):
        # `client` and `cache_dir` are parameters so tests can pass in a mocked
        # client and a temporary folder.
        self._http = client or httpx.Client(headers={"User-Agent": _user_agent()}, timeout=30)
        self._cache_dir = cache_dir
        self._last_request = 0.0  # time.monotonic() of the last real request
        self._ticker_map = None  # {ticker: cik}, filled on first lookup

    def close(self):
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    # ---- low-level network access ------------------------------------

    def _cache_path(self, url: str) -> Path:
        """Map a URL to a file, e.g. https://www.sec.gov/Archives/x.htm -> <cache_dir>/Archives/x.htm"""
        path = (self._cache_dir / urlparse(url).path.lstrip("/")).resolve()
        # The file name comes from SEC data, so make sure it can't escape the cache folder.
        if not path.is_relative_to(self._cache_dir.resolve()):
            raise ValueError(f"Unsafe cache path for {url}")
        return path

    def get(self, url: str, cache: bool = True) -> bytes:
        """Return the response body for `url`, using the disk cache if `cache` is True."""
        if cache:
            path = self._cache_path(url)
            if path.exists():
                return path.read_bytes()  # cache hit: no network, no rate limit

        body = self._fetch(url)

        if cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Write to a temp file, then rename it into place. The rename is all-or-nothing, so an
            # interrupted run can never leave a half-written file that a later run reads as a cache hit.
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_bytes(body)
            os.replace(tmp, path)
        return body

    def _wait_for_slot(self):
        """Sleep if needed so real requests are at least 1/8 second apart."""
        min_gap = 1 / MAX_REQUESTS_PER_SECOND
        wait = min_gap - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def _fetch(self, url: str) -> bytes:
        """Download `url`, retrying temporary failures with exponential backoff."""
        for attempt in range(MAX_RETRIES + 1):
            last_attempt = attempt == MAX_RETRIES
            # Wait 1s, 2s, 4s, 8s, 16s: the delay doubles after every failure.
            delay = 2**attempt
            self._wait_for_slot()
            try:
                response = self._http.get(url)
            except httpx.TransportError:  # connection error, timeout, ...
                if last_attempt:
                    raise
            else:
                if response.status_code == 403:
                    raise SecAccessDeniedError(
                        f"HTTP 403 from {url}. Check that SEC_USER_AGENT is 'Your Name email@example.com'. "
                        "If it is, the SEC may have blocked this IP for going over its rate limit "
                        "(usually lifted after about 10 minutes)."
                    )
                if response.status_code not in RETRY_STATUSES:
                    response.raise_for_status()  # e.g. 404: retrying won't help
                    return response.content
                if last_attempt:
                    response.raise_for_status()
                # If the server says how long to wait, wait at least that long.
                delay = max(delay, _retry_after_seconds(response))
            time.sleep(delay)

    def _get_json(self, url: str) -> dict:
        # Submissions change daily, so they are never cached on disk.
        return json.loads(self.get(url, cache=False))

    # ---- SEC-specific helpers ----------------------------------------

    def _load_ticker_map(self) -> dict[str, int]:
        """Download the SEC tickers file once and keep it as a {ticker: cik} dict."""
        if self._ticker_map is None:
            # The file looks like {"0": {"cik_str": 320193, "ticker": "AAPL", ...}, "1": {...}}
            data = self._get_json(TICKERS_URL)
            self._ticker_map = {
                entry["ticker"].upper(): int(entry["cik_str"]) for entry in data.values()
            }
        return self._ticker_map

    def ticker_to_cik(self, ticker: str) -> int:
        """Return the SEC CIK number for a stock ticker, e.g. 'AAPL' -> 320193."""
        # The SEC writes share classes with a dash ("BRK-B"), people write "BRK.B".
        normalized = ticker.strip().upper().replace(".", "-")
        ticker_map = self._load_ticker_map()
        if normalized not in ticker_map:
            raise ValueError(f"Unknown ticker: {ticker!r}")
        return ticker_map[normalized]

    def list_filings(
        self,
        ticker: str,
        forms: list[str],
        since: date | None = None,
        until: date | None = None,
    ) -> list[Filing]:
        """Return filings of the given form types for the ticker's current CIK, oldest first.

        `since` and `until` are inclusive bounds on the filing date.
        """
        return self.list_filings_for_cik(self.ticker_to_cik(ticker), ticker, forms, since, until)

    def list_filings_for_cik(
        self,
        cik: int,
        ticker: str,
        forms: list[str],
        since: date | None = None,
        until: date | None = None,
    ) -> list[Filing]:
        """Like list_filings, but for a given CIK (e.g. a predecessor company's old CIK).

        `ticker` is only a label copied onto each Filing.
        """
        data = self._get_json(SUBMISSIONS_URL.format(name=f"CIK{cik:010d}.json"))
        company = data["name"]
        clean_ticker = ticker.strip().upper()

        # Recent filings are inline; older ones live in extra pages listed in "files".
        all_filings = _parse_filings(data["filings"]["recent"], cik, clean_ticker, company)
        for page in data["filings"]["files"]:
            # filingTo is the newest filing in the page. If that is before `since`,
            # nothing in the page can match, so don't download it.
            if since is not None and date.fromisoformat(page["filingTo"]) < since:
                continue
            page_data = self._get_json(SUBMISSIONS_URL.format(name=page["name"]))
            all_filings += _parse_filings(page_data, cik, clean_ticker, company)

        wanted = set(forms)
        results = [
            f
            for f in all_filings
            if f.form in wanted
            and (since is None or f.filed_date >= since)
            and (until is None or f.filed_date <= until)
        ]
        results.sort(key=lambda f: f.filed_date)
        return results

    def download(self, filing: Filing) -> bytes:
        """Return the bytes of the filing's primary document (cached on disk)."""
        return self.get(filing.primary_url)

    def exhibits(self, filing: Filing) -> list[tuple[str, str]]:
        """Return (document type, url) for every document on the filing's index page.

        e.g. [("8-K", ".../aapl-20251030.htm"), ("EX-99.1", ".../a8-kex991.htm"), ...]
        """
        # Cached like any document: an index page never changes once filed.
        soup = BeautifulSoup(self.get(filing.index_url), "lxml")
        results = []
        for table in soup.find_all("table", class_="tableFile"):
            rows = table.find_all("tr")
            if not rows:
                continue
            # Find the columns by header name instead of assuming positions.
            headers = [th.get_text(strip=True) for th in rows[0].find_all("th")]
            if "Document" not in headers or "Type" not in headers:
                continue
            doc_col, type_col = headers.index("Document"), headers.index("Type")
            for row in rows[1:]:
                cells = row.find_all("td")
                if len(cells) <= max(doc_col, type_col):
                    continue
                link = cells[doc_col].find("a")
                if link is None:
                    continue
                # Inline XBRL documents link to the SEC's viewer: "/ix?doc=/Archives/...".
                # Strip that prefix to get the document itself.
                href = link["href"].removeprefix("/ix?doc=")
                results.append((cells[type_col].get_text(strip=True), urljoin(SEC_BASE_URL, href)))
        return results


if __name__ == "__main__":
    with EdgarClient() as edgar:
        latest = edgar.list_filings("AAPL", ["10-K"], since=date(2021, 1, 1))[-1]
        data = edgar.download(latest)
        print(f"{latest.form} filed {latest.filed_date}: {len(data):,} bytes")
