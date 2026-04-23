# Auto News — 실시간 경제 대시보드

## 프로젝트 요약

주가·환율·코인·원자재·뉴스·경제지표를 한 화면에서 실시간으로 확인할 수 있는 웹 대시보드입니다.

| 항목 | 내용 |
|------|------|
| 프레임워크 | FastAPI + WebSocket (Python 3.12) |
| 데이터 갱신 | WebSocket으로 브라우저에 자동 push (코인 5초 / 주가 10초 / 뉴스 2분) |
| 접속 주소 | `http://localhost:8000` |
| 실행 환경 | **Docker 컨테이너** (docker compose로 관리) |
| 필요 API 키 | FRED API Key 1종 (선택 — 없으면 경제지표 일부 제한) |

---

## 제공 데이터

### 주가 지수 · 환율 · 원자재 (yfinance)

| 분류 | 항목 |
|------|------|
| 주가 지수 | KOSPI, KOSDAQ, S&P500, NASDAQ, DOW, 닛케이, 항셍, 상해 |
| 환율 | USD/KRW, USD/JPY, EUR/USD, USD/CNY |
| 원자재 | 금, 은, WTI유가, 브렌트유 |

### 암호화폐 (Binance 공개 API — 인증 불필요)

BTC, ETH, SOL, USDT, XRP, DOGE — 달러 및 원화 환산 가격, 24시간 등락률

### 공포·탐욕 지수 (Alternative.me 무료 API)

비트코인 Fear & Greed Index 실시간 조회

### 뉴스 RSS (API 키 불필요)

| 출처 | 미국/해외 |
|------|-----------|
| 메인 | WSJ, Bloomberg, CNBC, MarketWatch, FT, Economist, SeekingAlpha, Fortune |
| 서브 | 한국경제, 매일경제, 연합뉴스 |

### 거래량 상위 종목 (5분마다 갱신)

미국(Yahoo Finance), 한국(Naver Finance), 일본(Yahoo Finance Japan), 중국 — 각 시장 TOP 5

### 경제 지표 (1시간마다 갱신)

| 국가 | 지표 | 출처 |
|------|------|------|
| 미국 | CPI, Core CPI, PCE, Core PCE, Fed 기준금리, NFP, 실업률, 신규실업수당, 실질GDP, PMI | BLS API (키 불필요) + FRED API |
| 한국 | CPI, BOK 기준금리, 실업률, GDP 성장률 | FRED API + World Bank |

---

## 실행

### Docker 실행 (권장)

`.env` 파일을 먼저 생성한 뒤 실행합니다.

```bash
# .env 파일 생성
cp .env.example .env
# FRED_API_KEY 값 입력 (선택)

# 단독 실행
docker build -t auto-news .
docker run -d --name auto-news --env-file .env -p 8000:8000 auto-news

# docker compose로 실행 (프로젝트 루트에서)
docker compose up -d auto-news
```

컨테이너 로그 확인:

```bash
docker logs -f auto-news
```

브라우저에서 접속:

```
http://localhost:8000
```

### 로컬 실행

```bash
pip install -r requirements.txt
python run.py
```

---

## API 키 발급

| API 키 | 발급 경로 | 필수 여부 |
|--------|----------|----------|
| FRED API Key | [fred.stlouisfed.org](https://fred.stlouisfed.org/docs/api/api_key.html) (무료) | 선택 — 없으면 PCE, Fed금리 등 일부 지표 미표시 |

`.env` 파일을 생성하고 아래 내용을 입력합니다.

```
FRED_API_KEY=발급받은키
```

> `.env` 파일은 `.gitignore` 및 `.dockerignore`에 포함되어 있어 이미지에 포함되거나 GitHub에 올라가지 않습니다.

---

## REST API 엔드포인트

| 경로 | 설명 |
|------|------|
| `GET /api/all` | 전체 데이터 한 번에 조회 |
| `GET /api/market` | 주가지수 · 환율 · 원자재 |
| `GET /api/crypto` | 코인 가격 |
| `GET /api/news` | 뉴스 목록 |
| `GET /api/fear_greed` | 공포·탐욕 지수 |
| `GET /api/hot_stocks` | 거래량 상위 종목 |
| `GET /api/indicators` | 경제지표 |
| `WS /ws` | WebSocket 실시간 스트림 |

---

## 프로젝트 구조

```
auto-news/
├── app/
│   ├── main.py          # FastAPI 서버 · WebSocket · 백그라운드 루프
│   ├── data_fetcher.py  # 주가 · 코인 · 환율 · 뉴스 · 공포탐욕 수집
│   ├── hot_stocks.py    # 거래량 상위 종목 (미국 · 한국 · 일본 · 중국)
│   └── indicators.py    # 경제지표 (BLS · FRED · World Bank)
├── static/
│   ├── css/style.css
│   └── js/app.js
├── templates/
│   └── index.html
├── run.py               # uvicorn 실행 진입점
├── Dockerfile
├── .dockerignore
├── .env.example
└── requirements.txt
```

---

## 데이터 갱신 주기

| 데이터 | 갱신 주기 |
|--------|----------|
| 코인 가격 | 5초 |
| 주가 · 환율 · 원자재 | 10초 |
| 공포 · 탐욕 지수 | 30초 |
| 뉴스 | 2분 |
| 거래량 상위 종목 | 5분 |
| 경제지표 | 1시간 |

---

## 업데이트 내역

### 2026-04-23
- **최초 릴리즈**: 실시간 경제 대시보드 Docker 컨테이너 환경으로 배포
- **Docker 실행 환경 구성**: Dockerfile, .dockerignore, .env.example 추가
- **docker compose 지원**: 루트 docker-compose.yml에 서비스 등록 (포트 8000)
