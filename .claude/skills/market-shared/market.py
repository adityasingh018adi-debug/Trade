"""Market switch for the day-trader pack: US (NYSE, the default) or NSE (India).

Each tool calls apply(globals()) at import. In US mode nothing changes. In NSE
mode it swaps, inside that tool only:

- the clock: India time (IST, UTC+5:30, no daylight saving) wherever the tool
  says "New York" or "ET";
- the session: 9:15 a.m. to 3:30 p.m. IST, the NSE trading holidays below, no
  early closes;
- the defaults: no new entries before 9:30 or after 15:00, flat by 15:15
  (brokers square off intraday MIS positions from about 15:20);
- tickers: a bare NSE symbol (RELIANCE, M&M, BAJAJ-AUTO) becomes Yahoo's
  RELIANCE.NS; a symbol that already ends in .NS or .BO is kept;
- what it prints: $ becomes the rupee sign, ET becomes IST, NYSE becomes NSE.

Choose NSE with the environment variable TRADER_MARKET=NSE, or with
"market": "NSE" in trader/config.json. TRADER_MARKET wins when both are set.
"""
import datetime
import json
import os
import re
import sys

IST_OFFSET = 5.5  # hours east of UTC, all year

# NSE trading holidays (equity segment). 2026 from NSE's holiday circular as
# recalled, NOT re-read from nseindia.com (that host is not reachable from here):
# check it at https://www.nseindia.com/resources/exchange-communication-holidays
# and add 2027 once NSE publishes it. Weekend holidays are left out: the market
# is shut anyway.
NSE_HOLIDAYS = {
    "2026-01-15": "Municipal Corporation Election (Maharashtra)",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
}
CALENDAR_YEARS = (2026,)
OPEN = datetime.time(9, 15)
CLOSE = datetime.time(15, 30)
NSE_DEFAULTS = {"no_entries_before": "09:30", "no_entries_after": "15:00", "flat_by": "15:15"}

# The Nifty 50, for `scan.py universe` (NSE has no free symbol list this
# session can reach). As of the 2025 index changes; check niftyindices.com.
NIFTY50 = [
    ("ADANIENT", "Adani Enterprises"), ("ADANIPORTS", "Adani Ports and SEZ"),
    ("APOLLOHOSP", "Apollo Hospitals"), ("ASIANPAINT", "Asian Paints"),
    ("AXISBANK", "Axis Bank"), ("BAJAJ-AUTO", "Bajaj Auto"), ("BAJFINANCE", "Bajaj Finance"),
    ("BAJAJFINSV", "Bajaj Finserv"), ("BEL", "Bharat Electronics"), ("BHARTIARTL", "Bharti Airtel"),
    ("CIPLA", "Cipla"), ("COALINDIA", "Coal India"), ("DRREDDY", "Dr. Reddy's Laboratories"),
    ("EICHERMOT", "Eicher Motors"), ("ETERNAL", "Eternal"), ("GRASIM", "Grasim Industries"),
    ("HCLTECH", "HCL Technologies"), ("HDFCBANK", "HDFC Bank"), ("HDFCLIFE", "HDFC Life Insurance"),
    ("HINDALCO", "Hindalco Industries"), ("HINDUNILVR", "Hindustan Unilever"),
    ("ICICIBANK", "ICICI Bank"), ("INDIGO", "InterGlobe Aviation"), ("INFY", "Infosys"),
    ("ITC", "ITC"), ("JIOFIN", "Jio Financial Services"), ("JSWSTEEL", "JSW Steel"),
    ("KOTAKBANK", "Kotak Mahindra Bank"), ("LT", "Larsen & Toubro"), ("M&M", "Mahindra & Mahindra"),
    ("MARUTI", "Maruti Suzuki India"), ("MAXHEALTH", "Max Healthcare Institute"),
    ("NESTLEIND", "Nestle India"), ("NTPC", "NTPC"), ("ONGC", "Oil and Natural Gas Corporation"),
    ("POWERGRID", "Power Grid Corporation of India"), ("RELIANCE", "Reliance Industries"),
    ("SBILIFE", "SBI Life Insurance"), ("SBIN", "State Bank of India"),
    ("SHRIRAMFIN", "Shriram Finance"), ("SUNPHARMA", "Sun Pharmaceutical Industries"),
    ("TATACONSUM", "Tata Consumer Products"), ("TMPV", "Tata Motors Passenger Vehicles"),
    ("TATASTEEL", "Tata Steel"), ("TCS", "Tata Consultancy Services"), ("TECHM", "Tech Mahindra"),
    ("TITAN", "Titan Company"), ("TRENT", "Trent"), ("ULTRACEMCO", "UltraTech Cement"),
    ("WIPRO", "Wipro"),
]


def market(config="trader/config.json"):
    env = os.environ.get("TRADER_MARKET", "").strip().upper()
    if env:
        return "NSE" if env in ("NSE", "IN", "INDIA") else "US"
    try:
        with open(config, encoding="utf-8") as fh:
            m = str(json.load(fh).get("market", "")).strip().upper()
        return "NSE" if m in ("NSE", "IN", "INDIA") else "US"
    except (OSError, ValueError, AttributeError):
        return "US"


def yahoo_symbol(sym):
    """RELIANCE -> RELIANCE.NS; TCS.NS and 500325.BO stay as they are."""
    s = str(sym).strip().upper()
    if s.endswith((".NS", ".BO")) or s.startswith("^"):
        return s
    return s + ".NS"


def plain_symbol(ysym):
    """RELIANCE.NS -> RELIANCE (the NSE trading symbol, as Kite spells it)."""
    s = str(ysym).upper()
    return s[:-3] if s.endswith(".NS") else s


def ist_offset(utc=None):
    return IST_OFFSET


def ist_to_utc(local):
    return local - datetime.timedelta(hours=IST_OFFSET)


# What the tools print. Order matters: the longer phrases go first.
_SUBS = [
    (re.compile(r"nyse\.com"), "nseindia.com"),
    (re.compile(r"New York time"), "India time (IST)"),
    (re.compile(r"New York"), "India (IST)"),
    (re.compile(r"\bNYSE\b"), "NSE"),
    (re.compile(r"\bET\b"), "IST"),
    (re.compile(r"\$(?=[\d(+-])"), "₹"),
]


class _Rupees(object):
    def __init__(self, stream):
        self._s = stream
        enc = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        self._rupee = "₹" if enc.startswith("utf") else "Rs "

    def write(self, text):
        for rx, rep in _SUBS:
            text = rx.sub(rep.replace("₹", self._rupee), text)
        return self._s.write(text)

    def __getattr__(self, name):
        return getattr(self._s, name)


def apply(g):
    """Switch the calling tool's globals to NSE when that market is chosen.
    Returns "NSE" or "US" and stores it in g["MARKET"]."""
    m = market()
    g["MARKET"] = m
    if m != "NSE":
        return m
    if "NYSE_HOLIDAYS" in g:
        g["NYSE_HOLIDAYS"] = dict(NSE_HOLIDAYS)
    if "NYSE_EARLY_CLOSE" in g:
        g["NYSE_EARLY_CLOSE"] = {}
    if "CALENDAR_YEARS" in g:
        g["CALENDAR_YEARS"] = CALENDAR_YEARS
    if "OPEN" in g:
        g["OPEN"] = OPEN
    if "CLOSE" in g:
        g["CLOSE"] = CLOSE
    if "OPEN_MIN" in g:  # the time machine counts minutes and bars
        g["OPEN_MIN"] = OPEN.hour * 60 + OPEN.minute
        # Replays end at 15:15, the NSE flat-by: Yahoo's NSE 5-minute data
        # usually lacks the 15:20 and 15:25 bars, and brokers square off MIS
        # positions from about 15:20 anyway.
        g["CLOSE_MIN"] = 15 * 60 + 15
        g["SESSION_BARS"] = (g["CLOSE_MIN"] - g["OPEN_MIN"]) // 5
    for k in ("eastern_offset",):
        if k in g:
            g[k] = ist_offset
    if "eastern_to_utc" in g:
        g["eastern_to_utc"] = ist_to_utc
    for k in ("yahoo_symbol", "to_yahoo"):
        if k in g:
            g[k] = yahoo_symbol
    d = g.get("DEFAULTS")
    if isinstance(d, dict):
        for k, v in NSE_DEFAULTS.items():
            if k in d:
                d[k] = v
    if "YAHOO" in g and "region=US" in str(g["YAHOO"]):
        g["YAHOO"] = g["YAHOO"].replace("region=US", "region=IN").replace("lang=en-US", "lang=en-IN")
    if "NSE_UNIVERSE" in g:
        g["NSE_UNIVERSE"] = list(NIFTY50)
    for k, v in (("DEFAULT_FLAT_BY", NSE_DEFAULTS["flat_by"]),
                 ("DEFAULT_NO_ENTRIES_AFTER", NSE_DEFAULTS["no_entries_after"]),
                 ("DEFAULT_DAILY_MIN_VOLUME", 100000)):
        if k in g:
            g[k] = v
    if not isinstance(sys.stdout, _Rupees):
        sys.stdout = _Rupees(sys.stdout)
        sys.stderr = _Rupees(sys.stderr)
    return m

