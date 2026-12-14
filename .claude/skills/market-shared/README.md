# market-shared

Not a skill: the US / NSE market switch the trader-* tools load at start
(`market.py`). Default US (NYSE). `"market": "NSE"` in `trader/config.json`, or
`TRADER_MARKET=NSE`, switches the clock to IST, the session to 9:15 to 15:30,
the holidays to NSE's, tickers to Yahoo's `.NS` form and printed amounts to
rupees. Keep this folder next to the trader-* folders.

The NSE 2026 holiday list was written from memory, not read from nseindia.com:
check it there, and add 2027 when NSE publishes it.
