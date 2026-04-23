"""
실시간 데이터 수집 모듈
- 주가지수: yfinance
- 코인: CoinGecko API (무료)
- 환율/원자재: yfinance
- 뉴스: RSS 피드 (연합뉴스, 한국경제, Reuters 등)
"""

import asyncio
import ssl
import certifi
import aiohttp
import feedparser
import yfinance as yf
from datetime import datetime
import logging

# macOS Python SSL 인증서 문제 해결
SSL_CTX = ssl.create_default_context(cafile=certifi.where())

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# 주가 지수 심볼
# ──────────────────────────────────────────────
STOCK_INDICES = {
    "KOSPI":   "^KS11",
    "KOSDAQ":  "^KQ11",
    "S&P500":  "^GSPC",
    "NASDAQ":  "^IXIC",
    "DOW":     "^DJI",
    "NIKKEI":  "^N225",
    "항셍":     "^HSI",
    "상해":     "000001.SS",
}

# 원자재 / 안전자산
COMMODITIES = {
    "금":       "GC=F",
    "은":       "SI=F",
    "WTI유가":  "CL=F",
    "브렌트유": "BZ=F",
}

# 환율 (USD 기준)
FX_PAIRS = {
    "USD/KRW": "KRW=X",
    "USD/JPY": "JPY=X",
    "EUR/USD": "EURUSD=X",
    "USD/CNY": "CNY=X",
}

# 코인 심볼 (Binance USDT 페어) — 표시 순서 유지
COIN_SYMBOLS = {
    "비트코인":  "BTCUSDT",
    "이더리움":  "ETHUSDT",
    "솔라나":    "SOLUSDT",
    # 테더(USDT)는 스테이블코인이라 별도 처리
    "리플":      "XRPUSDT",
    "도지코인":  "DOGEUSDT",
}

# 스테이블코인 — 항상 $1.00, 별도로 삽입
STABLE_COINS = {
    "테더": {"usd": 1.0, "change_24h": 0.0},
}

# 뉴스 RSS 피드 — 미국/해외 메인, 한국 서브
NEWS_FEEDS = {
    # ── 미국 · 해외 (메인) ──
    "WSJ":          "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain",
    "WSJ_Biz":      "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness",
    "Bloomberg":    "https://feeds.bloomberg.com/markets/news.rss",
    "CNBC_Markets": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069",
    "CNBC_Economy": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
    "MarketWatch":  "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines",
    "FT":           "https://www.ft.com/rss/home",
    "Economist":    "https://www.economist.com/finance-and-economics/rss.xml",
    "SeekingAlpha": "https://seekingalpha.com/market_currents.xml",
    "Fortune":      "https://fortune.com/feed/fortune-feeds/?id=3230629",
    # ── 한국 (서브) ──
    "한국경제":     "https://www.hankyung.com/feed/economy",
    "매일경제":     "https://www.mk.co.kr/rss/30100041/",
    "연합뉴스":     "https://www.yonhapnewstv.co.kr/category/news/economy/feed/",
}

# 피드별 최대 기사 수
NEWS_FEED_LIMIT = {
    "WSJ":          8,
    "WSJ_Biz":      6,
    "Bloomberg":    8,
    "CNBC_Markets": 6,
    "CNBC_Economy": 6,
    "MarketWatch":  6,
    "FT":           5,
    "Economist":    4,
    "SeekingAlpha": 4,
    "Fortune":      4,
    "한국경제":     5,
    "매일경제":     5,
    "연합뉴스":     5,
}

# 뉴스 정렬 우선순위 (낮을수록 앞에)
NEWS_ORDER = {
    "WSJ": 1, "WSJ_Biz": 2, "Bloomberg": 3,
    "CNBC_Markets": 4, "CNBC_Economy": 5, "MarketWatch": 6,
    "FT": 7, "Economist": 8, "SeekingAlpha": 9, "Fortune": 10,
    "한국경제": 20, "매일경제": 21, "연합뉴스": 22,
}


# ──────────────────────────────────────────────
# 주가 지수 / 환율 / 원자재 fetch
# ──────────────────────────────────────────────
def fetch_market_data() -> dict:
    """yfinance로 주가지수, 환율, 원자재 가격 조회"""
    result = {"indices": {}, "fx": {}, "commodities": {}}

    all_symbols = {}
    all_symbols.update({k: v for k, v in STOCK_INDICES.items()})
    all_symbols.update({k: v for k, v in FX_PAIRS.items()})
    all_symbols.update({k: v for k, v in COMMODITIES.items()})

    ticker_str = " ".join(all_symbols.values())
    try:
        tickers = yf.Tickers(ticker_str)

        for name, symbol in STOCK_INDICES.items():
            try:
                t = tickers.tickers[symbol]
                info = t.fast_info
                price = float(info.last_price) if info.last_price else 0
                prev  = float(info.previous_close) if info.previous_close else price
                change = price - prev
                pct    = (change / prev * 100) if prev else 0
                result["indices"][name] = {
                    "price":  round(price, 2),
                    "change": round(change, 2),
                    "pct":    round(pct, 2),
                }
            except Exception as e:
                logger.warning(f"Index {name} error: {e}")

        for name, symbol in FX_PAIRS.items():
            try:
                t = tickers.tickers[symbol]
                info = t.fast_info
                price = float(info.last_price) if info.last_price else 0
                prev  = float(info.previous_close) if info.previous_close else price
                change = price - prev
                pct    = (change / prev * 100) if prev else 0
                result["fx"][name] = {
                    "price":  round(price, 4),
                    "change": round(change, 4),
                    "pct":    round(pct, 2),
                }
            except Exception as e:
                logger.warning(f"FX {name} error: {e}")

        for name, symbol in COMMODITIES.items():
            try:
                t = tickers.tickers[symbol]
                info = t.fast_info
                price = float(info.last_price) if info.last_price else 0
                prev  = float(info.previous_close) if info.previous_close else price
                change = price - prev
                pct    = (change / prev * 100) if prev else 0
                result["commodities"][name] = {
                    "price":  round(price, 2),
                    "change": round(change, 2),
                    "pct":    round(pct, 2),
                }
            except Exception as e:
                logger.warning(f"Commodity {name} error: {e}")

    except Exception as e:
        logger.error(f"Market data fetch error: {e}")

    return result


# ──────────────────────────────────────────────
# 코인 가격 (Binance 공개 API + USD/KRW 환율 적용)
# ──────────────────────────────────────────────
async def fetch_crypto_data() -> dict:
    """Binance 24hr ticker API로 코인 가격 조회 (인증 불필요)"""
    import json as _json
    import urllib.parse
    symbols_json = _json.dumps(list(COIN_SYMBOLS.values()), separators=(",", ":"))
    url = f"https://api.binance.com/api/v3/ticker/24hr?symbols={urllib.parse.quote(symbols_json)}"

    result = {}
    try:
        conn = aiohttp.TCPConnector(ssl=SSL_CTX)
        async with aiohttp.ClientSession(
            connector=conn,
            headers={"Accept": "application/json"}
        ) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    # 원화 환율 (USD/KRW) — yfinance fast_info
                    try:
                        t = yf.Ticker("KRW=X")
                        usd_krw = float(t.fast_info.last_price or 1380)
                    except Exception:
                        usd_krw = 1380

                    sym_to_name = {v: k for k, v in COIN_SYMBOLS.items()}
                    fetched = {}
                    for item in data:
                        sym  = item["symbol"]
                        name = sym_to_name.get(sym, sym)
                        usd  = float(item["lastPrice"])
                        pct  = float(item["priceChangePercent"])
                        fetched[name] = {
                            "usd":        round(usd, 6),
                            "krw":        int(usd * usd_krw),
                            "change_24h": round(pct, 2),
                            "volume":     float(item.get("quoteVolume", 0)),
                        }

                    # 표시 순서: 비트코인, 이더리움, 솔라나, 테더, 리플, 도지코인
                    display_order = ["비트코인", "이더리움", "솔라나", "테더", "리플", "도지코인"]

                    # 스테이블코인 삽입 (KRW 환율 적용)
                    for stable_name, stable_info in STABLE_COINS.items():
                        fetched[stable_name] = {
                            "usd":        stable_info["usd"],
                            "krw":        int(stable_info["usd"] * usd_krw),
                            "change_24h": stable_info["change_24h"],
                            "volume":     0,
                            "is_stable":  True,
                        }

                    for name in display_order:
                        if name in fetched:
                            result[name] = fetched[name]
                else:
                    logger.warning(f"Binance status: {resp.status}")
    except Exception as e:
        logger.error(f"Crypto fetch error: {e}")
    return result


# ──────────────────────────────────────────────
# 뉴스 RSS 수집
# ──────────────────────────────────────────────
async def fetch_news() -> list:
    """RSS 피드에서 최신 뉴스 수집"""
    articles = []

    async def _fetch_feed(session, source_name, url):
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=8), ssl=SSL_CTX) as resp:
                if resp.status == 200:
                    content = await resp.text()
                    feed = feedparser.parse(content)
                    limit = NEWS_FEED_LIMIT.get(source_name, 5)
                    for entry in feed.entries[:limit]:
                        published = ""
                        if hasattr(entry, "published"):
                            published = entry.published
                        elif hasattr(entry, "updated"):
                            published = entry.updated
                        articles.append({
                            "source": source_name,
                            "title":  entry.get("title", ""),
                            "link":   entry.get("link", ""),
                            "summary": entry.get("summary", "")[:200],
                            "published": published,
                        })
        except Exception as e:
            logger.warning(f"RSS {source_name} error: {e}")

    conn = aiohttp.TCPConnector(ssl=SSL_CTX)
    async with aiohttp.ClientSession(connector=conn) as session:
        tasks = [
            _fetch_feed(session, name, url)
            for name, url in NEWS_FEEDS.items()
        ]
        await asyncio.gather(*tasks)

    # 중복 제거 후 미국→한국 순으로 정렬
    seen = set()
    unique = []
    for a in articles:
        if a["title"] and a["title"] not in seen:
            seen.add(a["title"])
            unique.append(a)

    unique.sort(key=lambda x: NEWS_ORDER.get(x["source"], 99))
    return unique[:70]  # 최대 70개


# ──────────────────────────────────────────────
# 공포/탐욕 지수 (Alternative.me 무료 API)
# ──────────────────────────────────────────────
async def fetch_fear_greed() -> dict:
    """비트코인 공포&탐욕 지수"""
    url = "https://api.alternative.me/fng/?limit=1"
    try:
        conn = aiohttp.TCPConnector(ssl=SSL_CTX)
        async with aiohttp.ClientSession(connector=conn) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    d = data["data"][0]
                    return {
                        "value": int(d["value"]),
                        "label": d["value_classification"],
                        "timestamp": d["timestamp"],
                    }
    except Exception as e:
        logger.warning(f"Fear&Greed error: {e}")
    return {"value": 0, "label": "N/A", "timestamp": ""}


# ──────────────────────────────────────────────
# 전체 데이터 통합 수집
# ──────────────────────────────────────────────
async def fetch_all_data() -> dict:
    """모든 데이터를 비동기로 병렬 수집"""
    loop = asyncio.get_event_loop()

    # yfinance는 동기 → executor에서 실행
    market_future = loop.run_in_executor(None, fetch_market_data)
    crypto_task   = fetch_crypto_data()
    news_task     = fetch_news()
    fg_task       = fetch_fear_greed()

    market, crypto, news, fear_greed = await asyncio.gather(
        market_future, crypto_task, news_task, fg_task
    )

    return {
        "market":      market,
        "crypto":      crypto,
        "news":        news,
        "fear_greed":  fear_greed,
        "updated_at":  datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
