"""
FastAPI 메인 서버
- REST API: /api/market, /api/crypto, /api/news
- WebSocket: /ws  (실시간 5초 간격 푸시)
- 정적 페이지: /
"""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from app.data_fetcher import fetch_all_data
from app.hot_stocks import fetch_hot_stocks
from app.indicators import fetch_indicators

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# 전역 상태
# ──────────────────────────────────────────────
cached_data: dict = {}
connected_clients: Set[WebSocket] = set()

MARKET_REFRESH_SEC = 10    # 주가/환율 갱신 주기 (초)
CRYPTO_REFRESH_SEC = 5     # 코인 갱신 주기
NEWS_REFRESH_SEC   = 120   # 뉴스 갱신 주기

refresh_counters = {"market": 0, "crypto": 0, "news": 0}


# ──────────────────────────────────────────────
# 백그라운드 데이터 수집 루프
# ──────────────────────────────────────────────
async def data_refresh_loop():
    """주기적으로 데이터 갱신 후 모든 WS 클라이언트에 브로드캐스트"""
    global cached_data, refresh_counters

    from app.data_fetcher import (
        fetch_all_data, fetch_crypto_data,
        fetch_market_data, fetch_news, fetch_fear_greed,
    )

    # 최초 전체 로드
    logger.info("Initial data load...")
    cached_data = await fetch_all_data()
    logger.info("Hot stocks initial load...")
    cached_data["hot_stocks"] = await fetch_hot_stocks()
    logger.info("Indicators initial load...")
    cached_data["indicators"] = await fetch_indicators()
    logger.info("Initial load complete.")

    tick = 0
    while True:
        await asyncio.sleep(5)
        tick += 1

        changed = False
        loop = asyncio.get_event_loop()

        # 코인 5초마다
        try:
            crypto = await fetch_crypto_data()
            if crypto:
                cached_data["crypto"] = crypto
                changed = True
        except Exception as e:
            logger.warning(f"Crypto refresh error: {e}")

        # 주가/환율 10초마다
        if tick % 2 == 0:
            try:
                market = await loop.run_in_executor(None, fetch_market_data)
                if market:
                    cached_data["market"] = market
                    changed = True
            except Exception as e:
                logger.warning(f"Market refresh error: {e}")

        # 공포탐욕 30초마다 (tick * 5초 = 30초 → tick % 6)
        if tick % 6 == 0:
            try:
                fg = await fetch_fear_greed()
                if fg:
                    cached_data["fear_greed"] = fg
                    changed = True
            except Exception as e:
                logger.warning(f"FearGreed refresh error: {e}")

        # 경제지표 1시간마다 (tick % 720)
        if tick % 720 == 0:
            try:
                indicators = await fetch_indicators()
                if indicators:
                    cached_data["indicators"] = indicators
                    changed = True
            except Exception as e:
                logger.warning(f"Indicators refresh error: {e}")

        # 거래량 상위 종목 5분마다 (tick % 60)
        if tick % 60 == 0:
            try:
                hot = await fetch_hot_stocks()
                if hot:
                    cached_data["hot_stocks"] = hot
                    changed = True
            except Exception as e:
                logger.warning(f"Hot stocks refresh error: {e}")

        # 뉴스 2분마다
        if tick % 24 == 0:
            try:
                news = await fetch_news()
                if news:
                    cached_data["news"] = news
                changed = True
            except Exception as e:
                logger.warning(f"News refresh error: {e}")

        if changed:
            from datetime import datetime
            cached_data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            await broadcast(json.dumps(cached_data, ensure_ascii=False))


async def broadcast(message: str):
    """연결된 모든 WebSocket 클라이언트에 메시지 전송"""
    dead = set()
    for ws in connected_clients:
        try:
            await ws.send_text(message)
        except Exception:
            dead.add(ws)
    for ws in dead:
        connected_clients.discard(ws)


# ──────────────────────────────────────────────
# FastAPI 앱 설정
# ──────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(data_refresh_loop())
    yield
    task.cancel()


app = FastAPI(title="Auto News - 실시간 경제 대시보드", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


# ──────────────────────────────────────────────
# REST API
# ──────────────────────────────────────────────
@app.get("/api/all")
async def api_all():
    return cached_data


@app.get("/api/market")
async def api_market():
    return cached_data.get("market", {})


@app.get("/api/crypto")
async def api_crypto():
    return cached_data.get("crypto", {})


@app.get("/api/news")
async def api_news():
    return cached_data.get("news", [])


@app.get("/api/fear_greed")
async def api_fear_greed():
    return cached_data.get("fear_greed", {})


@app.get("/api/hot_stocks")
async def api_hot_stocks():
    return cached_data.get("hot_stocks", {})


@app.get("/api/indicators")
async def api_indicators():
    return cached_data.get("indicators", {})


# ──────────────────────────────────────────────
# WebSocket 엔드포인트
# ──────────────────────────────────────────────
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.add(websocket)
    logger.info(f"WS connected. Total: {len(connected_clients)}")

    # 접속 즉시 현재 캐시 전송
    if cached_data:
        await websocket.send_text(json.dumps(cached_data, ensure_ascii=False))

    try:
        while True:
            # 클라이언트 ping 수신 대기 (연결 유지)
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients.discard(websocket)
        logger.info(f"WS disconnected. Total: {len(connected_clients)}")


# ──────────────────────────────────────────────
# 메인 페이지
# ──────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def index():
    with open("templates/index.html", encoding="utf-8") as f:
        return f.read()
