"""
시장별 거래량 상위 종목 수집
- 미국: Yahoo Finance 스크리너 Most Active (거래량 기준)
- 한국: Naver Finance API (KOSPI+KOSDAQ 전체 거래량 TOP5)
- 일본: Yahoo Finance Japan 거래량 랭킹 파싱
- 중국: Yahoo Finance 스크리너 CN (거래량 기준)
"""

import asyncio
import re
import ssl
import certifi
import aiohttp
import logging

logger = logging.getLogger(__name__)
SSL_CTX = ssl.create_default_context(cafile=certifi.where())

TOP_N  = 5   # 시장별 반환 종목 수
POOL_N = 25  # 후보 풀 크기 (US/CN 스크리너)

COMMON_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "application/json",
}


# ──────────────────────────────────────────────
# 거래량 기준 정렬 유틸
# ──────────────────────────────────────────────
def _volume_top(stocks: list[dict]) -> list[dict]:
    stocks.sort(key=lambda x: x.get("volume", 0), reverse=True)
    return stocks[:TOP_N]


# ──────────────────────────────────────────────
# 미국: Yahoo Finance 스크리너 Most Active
# ──────────────────────────────────────────────
async def fetch_us_hot(session: aiohttp.ClientSession) -> list:
    url = (
        "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved"
        f"?formatted=false&scrIds=most_actives&start=0&count={POOL_N}"
    )
    try:
        async with session.get(
            url, headers=COMMON_HEADERS, timeout=aiohttp.ClientTimeout(total=10)
        ) as r:
            if r.status != 200:
                return []
            data = await r.json(content_type=None)
            quotes = (
                data.get("finance", {})
                    .get("result", [{}])[0]
                    .get("quotes", [])
            )
            pool = [
                {
                    "symbol":   q["symbol"],
                    "name":     q.get("shortName") or q.get("longName") or q["symbol"],
                    "price":    round(q.get("regularMarketPrice", 0), 2),
                    "change":   round(q.get("regularMarketChange", 0), 2),
                    "pct":      round(q.get("regularMarketChangePercent", 0), 2),
                    "volume":   int(q.get("regularMarketVolume", 0)),
                    "value":    round(q.get("regularMarketPrice", 0) * q.get("regularMarketVolume", 0)),
                    "currency": "USD",
                }
                for q in quotes
            ]
            return _volume_top(pool)
    except Exception as e:
        logger.warning(f"US hot stocks error: {e}")
    return []


# ──────────────────────────────────────────────
# 한국: Naver Finance API (KOSPI + KOSDAQ)
# ──────────────────────────────────────────────
def _parse_naver_num(v: str) -> float:
    try:
        return float(str(v).replace(",", "").replace("-", "0").strip())
    except Exception:
        return 0.0

async def _fetch_naver_market(session: aiohttp.ClientSession, market: str) -> list:
    stocks = []
    headers = {**COMMON_HEADERS, "Referer": "https://m.stock.naver.com/"}
    for page in range(1, 5):
        url = (
            f"https://m.stock.naver.com/api/stocks/marketValue/{market}"
            f"?page={page}&pageSize=50"
        )
        try:
            async with session.get(
                url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)
            ) as r:
                if r.status != 200:
                    break
                d = await r.json(content_type=None)
                batch = d.get("stocks", [])
                if not batch:
                    break
                stocks.extend(batch)
        except Exception as e:
            logger.warning(f"Naver {market} page {page} error: {e}")
            break
    return stocks

async def fetch_kr_hot(session: aiohttp.ClientSession) -> list:
    kospi, kosdaq = await asyncio.gather(
        _fetch_naver_market(session, "KOSPI"),
        _fetch_naver_market(session, "KOSDAQ"),
    )
    pool = []
    for st in kospi + kosdaq:
        code   = st.get("itemCode", "")
        suffix = ".KQ" if st.get("sosok") == "1" else ".KS"
        symbol = code + suffix

        close_raw = st.get("closePrice", "0").replace(",", "")
        prev_raw  = st.get("compareToPreviousClosePrice", "0").replace(",", "")
        try:
            price = float(close_raw)
            chg   = float(prev_raw) * (
                1 if st.get("compareToPreviousPrice", {}).get("code") == "2" else -1
            )
            pct = round((chg / (price - chg) * 100) if (price - chg) else 0, 2)
        except Exception:
            price, chg, pct = 0.0, 0.0, 0.0

        vol = _parse_naver_num(st.get("accumulatedTradingVolume", "0"))
        # accumulatedTradingValue 단위: 백만 원 → 원으로 변환
        val = _parse_naver_num(st.get("accumulatedTradingValue", "0")) * 1_000_000

        pool.append({
            "symbol":   symbol,
            "name":     st.get("stockName", code),
            "price":    price,
            "change":   round(chg, 2),
            "pct":      pct,
            "volume":   int(vol),
            "value":    val,
            "currency": "KRW",
        })

    return _volume_top(pool)


# ──────────────────────────────────────────────
# 일본: Yahoo Finance Japan 거래량 랭킹 HTML 파싱
# ──────────────────────────────────────────────
def _strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html).strip()

async def fetch_jp_hot(session: aiohttp.ClientSession) -> list:
    url = "https://finance.yahoo.co.jp/stocks/ranking/volume?market=tse&term=daily"
    headers = {
        "User-Agent": COMMON_HEADERS["User-Agent"],
        "Accept": "text/html",
        "Accept-Language": "ja,en;q=0.9",
    }
    try:
        async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=12)) as r:
            if r.status != 200:
                return []
            html = await r.text()

        cells = re.findall(r"<td[^>]*>(.*?)</td>", html, re.DOTALL)
        pool = []
        i = 0
        while i + 3 < len(cells) and len(pool) < POOL_N:
            name_cell, price_cell, change_cell, vol_cell = (
                cells[i], cells[i+1], cells[i+2], cells[i+3]
            )

            sym_m = re.search(r"/quote/(\d{4}\.\w+)", name_cell)
            if not sym_m:
                i += 1
                continue
            symbol = sym_m.group(1)

            name_m   = re.search(r'<a[^>]+/quote/[^>]+>([^<]+)</a>', name_cell)
            raw_name = re.sub(r"\s+", " ", name_m.group(1)).strip() if name_m else symbol

            price_nums = re.findall(r"[\d,]+\.?\d*", _strip_tags(price_cell))
            price = float(price_nums[0].replace(",", "")) if price_nums else 0.0

            chg_text = _strip_tags(change_cell)
            nums     = re.findall(r"-?[\d,]+\.?\d*", chg_text)
            is_neg   = chg_text.lstrip().startswith("-")
            chg = float(nums[0].replace(",", "")) if nums else 0.0
            pct = float(nums[1].replace(",", "")) if len(nums) >= 2 else 0.0
            if is_neg:
                chg, pct = -abs(chg), -abs(pct)

            vol_nums = re.findall(r"[\d,]+", _strip_tags(vol_cell))
            vols = [int(v.replace(",", "")) for v in vol_nums if v.replace(",", "").isdigit()]
            vol  = max(vols) if vols else 0

            if vol == 0:
                i += 1
                continue

            pool.append({
                "symbol":   symbol,
                "name":     raw_name,
                "price":    price,
                "change":   round(chg, 2),
                "pct":      round(pct, 2),
                "volume":   vol,
                "value":    price * vol,   # 거래대금 = 가격 × 거래량
                "currency": "JPY",
            })
            i += 4

        return _volume_top(pool)

    except Exception as e:
        logger.warning(f"JP hot stocks error: {e}")
    return []


# ──────────────────────────────────────────────
# 중국: Yahoo Finance 스크리너 (marketRegion=CN)
# ──────────────────────────────────────────────
async def fetch_cn_hot(session: aiohttp.ClientSession) -> list:
    url = (
        "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved"
        f"?formatted=false&scrIds=most_actives&start=0&count={POOL_N}&marketRegion=CN"
    )
    try:
        async with session.get(
            url, headers=COMMON_HEADERS, timeout=aiohttp.ClientTimeout(total=10)
        ) as r:
            if r.status != 200:
                return []
            data = await r.json(content_type=None)
            quotes = (
                data.get("finance", {})
                    .get("result", [{}])[0]
                    .get("quotes", [])
            )
            pool = [
                {
                    "symbol":   q["symbol"],
                    "name":     q.get("shortName") or q.get("longName") or q["symbol"],
                    "price":    round(q.get("regularMarketPrice", 0), 2),
                    "change":   round(q.get("regularMarketChange", 0), 2),
                    "pct":      round(q.get("regularMarketChangePercent", 0), 2),
                    "volume":   int(q.get("regularMarketVolume", 0)),
                    "value":    round(q.get("regularMarketPrice", 0) * q.get("regularMarketVolume", 0)),
                    "currency": "CNY",
                }
                for q in quotes
            ]
            return _volume_top(pool)
    except Exception as e:
        logger.warning(f"CN hot stocks error: {e}")
    return []


# ──────────────────────────────────────────────
# 전체 수집 (병렬 실행)
# ──────────────────────────────────────────────
async def fetch_hot_stocks() -> dict:
    conn = aiohttp.TCPConnector(ssl=SSL_CTX)
    async with aiohttp.ClientSession(connector=conn) as session:
        us, kr, jp, cn = await asyncio.gather(
            fetch_us_hot(session),
            fetch_kr_hot(session),
            fetch_jp_hot(session),
            fetch_cn_hot(session),
        )
    return {"미국": us, "한국": kr, "일본": jp, "중국": cn}
