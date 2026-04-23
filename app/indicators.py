"""
경제 지표 데이터 수집
- BLS API (키 불필요): 미국 CPI 지수·실업률·NFP
- FRED API (무료 키, .env): 미국 PCE·Fed금리·실업수당·GDP·PMI + 한국 CPI·BOK금리
- World Bank (키 불필요): 한국 연간 fallback
"""

import os
import json
import asyncio
import ssl
import certifi
import aiohttp
import logging
from datetime import datetime, date

from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

FRED_API_KEY = os.getenv("FRED_API_KEY", "")
SSL_CTX = ssl.create_default_context(cafile=certifi.where())
logger = logging.getLogger(__name__)

# ── 카테고리별 색상 키
CATEGORY_COLOR = {
    "물가": "orange",
    "금리": "blue",
    "고용": "green",
    "성장": "purple",
}

# ── 지표별 시장 영향 설명
MARKET_IMPACT = {
    "US_CPI":       ("예상 상회 → 금리 인상 압력 ↑ → 주가·코인 ▼", "예상 하회 → 완화 기대 → 주가·코인 ▲"),
    "US_CORE_CPI":  ("Fed가 중시하는 근원물가. 상회 시 긴축 강화 우려", "하회 시 피벗 기대 상승"),
    "US_PCE":       ("Fed의 공식 물가 목표 지표. 2%가 목표치", "CPI보다 변동성 낮음"),
    "US_CORE_PCE":  ("Fed 가장 중시. 2% 목표치 기준으로 판단", "0.1%p 차이도 시장 민감"),
    "US_FED_RATE":  ("금리 인상 → 달러 강세, 주가·코인 하락 압력", "인하 신호 → 위험자산 랠리"),
    "US_NFP":       ("강한 고용 → 인플레 우려 → 금리 인상 압력", "약한 고용 → 경기침체 우려"),
    "US_UNRATE":    ("실업률 상승 → 경기침체 신호", "3.5~4% 수준이 건강한 고용"),
    "US_CLAIMS":    ("증가 → 고용 냉각, 경기 둔화 신호", "20~25만 건이 정상 범위"),
    "US_GDP":       ("예상 하회 → 경기침체 우려 ↑", "잠재성장률(2%) 상회 시 긍정적"),
    "US_PMI":       ("50 이상 → 경기 확장, 이하 → 위축", "예상 대비 방향성이 핵심"),
    "KR_CPI":       ("상회 시 한국은행 금리 인상 압력", "목표치 2%. 코스피에 직결"),
    "KR_BASE_RATE": ("인상 → 성장주·부동산 부담", "인하 → 내수 부양, 주가 ▲"),
    "KR_UNRATE":    ("3% 내외가 정상. 급등 시 경기침체 신호", "한국은 계절성 강함"),
    "KR_GDP":       ("수출 의존도 높아 글로벌 수요에 민감", "2~3% 성장이 정상 범위"),
}

# ── 발표 주기 설명
RELEASE_SCHEDULE = {
    "US_CPI":       "매월 2~3주차 수요일 또는 목요일",
    "US_CORE_CPI":  "CPI와 동시 발표",
    "US_PCE":       "매월 말 (개인소득·지출 보고서)",
    "US_CORE_PCE":  "PCE와 동시 발표",
    "US_FED_RATE":  "연 8회 FOMC (1·3·5·6·7·9·11·12월)",
    "US_NFP":       "매월 첫째 주 금요일",
    "US_UNRATE":    "NFP와 동시 발표",
    "US_CLAIMS":    "매주 목요일 (전주 결과)",
    "US_GDP":       "분기별 (속보·잠정·확정 3회)",
    "US_PMI":       "매월 첫째 영업일",
    "KR_CPI":       "매월 초 (통계청 발표)",
    "KR_BASE_RATE": "연 8회 금통위 (한국은행)",
    "KR_UNRATE":    "매월 중순 (통계청 발표)",
    "KR_GDP":       "분기별 (한국은행 발표)",
}


# ─────────────────────────────────────────────────
# BLS API — 미국 지표 (키 불필요)
# ─────────────────────────────────────────────────
BLS_SERIES = {
    "CUSR0000SA0":    "CPI",       # CPI All Items (index)
    "CUSR0000SA0L1E": "CORE_CPI",  # Core CPI (index)
    "LNS14000000":    "UNRATE",    # Unemployment Rate (%)
    "CES0000000001":  "NFP",       # Nonfarm Payrolls (thousands)
}

async def _bls_fetch(session: aiohttp.ClientSession) -> dict:
    """BLS API: 최근 14개월치 조회 (YoY 계산용)"""
    headers = {"Content-type": "application/json"}
    payload  = json.dumps({
        "seriesid": list(BLS_SERIES.keys()),
        "startyear": str(datetime.now().year - 1),
        "endyear":   str(datetime.now().year),
    })
    result = {}
    try:
        async with session.post(
            "https://api.bls.gov/publicAPI/v1/timeseries/data/",
            data=payload,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=12),
        ) as r:
            text = await r.text()
            data = json.loads(text)
            if data.get("status") != "REQUEST_SUCCEEDED":
                return result
            for series in data["Results"]["series"]:
                sid   = series["seriesID"]
                label = BLS_SERIES.get(sid, sid)
                rows  = sorted(series["data"], key=lambda x: (x["year"], x["period"]), reverse=True)
                if not rows:
                    continue
                latest = float(rows[0]["value"])
                prev   = float(rows[1]["value"]) if len(rows) > 1 else latest

                if label in ("CPI", "CORE_CPI"):
                    # YoY 계산: 12개월 전 값과 비교
                    yoy_row = rows[12] if len(rows) > 12 else rows[-1]
                    yoy_base = float(yoy_row["value"])
                    value  = round((latest / yoy_base - 1) * 100, 2)
                    prev_v = round((prev   / (float(rows[13]["value"]) if len(rows) > 13 else yoy_base) - 1) * 100, 2)
                    unit   = "%"
                elif label == "NFP":
                    # MoM 변화 (천 명)
                    value  = int(latest - prev)
                    prev_v = int(prev - float(rows[2]["value"])) if len(rows) > 2 else 0
                    unit   = "K"
                else:
                    value  = round(latest, 2)
                    prev_v = round(prev, 2)
                    unit   = "%"

                result[label] = {
                    "value": value,
                    "prev":  prev_v,
                    "unit":  unit,
                    "period": f"{rows[0]['year']}.{rows[0]['period'].replace('M','').zfill(2)}",
                }
    except Exception as e:
        logger.warning(f"BLS fetch error: {e}")
    return result


# ─────────────────────────────────────────────────
# FRED API — 상세 지표 (무료 키 필요)
# ─────────────────────────────────────────────────
FRED_SERIES = {
    "PCEPI":             ("US_PCE",       "%",  True),   # PCE index → YoY
    "PCEPILFE":          ("US_CORE_PCE",  "%",  True),   # Core PCE → YoY
    "FEDFUNDS":          ("US_FED_RATE",  "%",  False),
    "ICSA":              ("US_CLAIMS",    "건", False),   # 주간실업수당
    "A191RL1Q225SBEA":   ("US_GDP",       "%",  False),  # 실질GDP 성장률
    "KORCPIALLMINMEI":   ("KR_CPI",       "%",  True),   # 한국 CPI index → YoY
    "IR3TIB01KRM156N":   ("KR_BASE_RATE", "%",  False),  # 한국 단기금리 (BOK 프록시)
    "LRUN64TTKOR156S":   ("KR_UNRATE",    "%",  False),  # 한국 실업률
    "KORGDPORGWTHPT":    ("KR_GDP",       "%",  False),  # 한국 GDP 성장률
}

async def _fred_fetch(session: aiohttp.ClientSession) -> dict:
    if not FRED_API_KEY:
        return {}
    result = {}
    tasks = []
    for sid, (label, unit, calc_yoy) in FRED_SERIES.items():
        limit = 14 if calc_yoy else 3
        url = (
            f"https://api.stlouisfed.org/fred/series/observations"
            f"?series_id={sid}&api_key={FRED_API_KEY}"
            f"&limit={limit}&sort_order=desc&file_type=json"
        )
        tasks.append((sid, label, unit, calc_yoy, url))

    async def fetch_one(sid, label, unit, calc_yoy, url):
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    return
                d = await r.json(content_type=None)
                obs = [o for o in d.get("observations", []) if o["value"] != "."]
                if not obs:
                    return
                latest_v = float(obs[0]["value"])
                prev_v   = float(obs[1]["value"]) if len(obs) > 1 else latest_v

                if calc_yoy and len(obs) >= 13:
                    base     = float(obs[12]["value"]) if obs[12]["value"] != "." else latest_v
                    prev_base= float(obs[13]["value"]) if len(obs) > 13 and obs[13]["value"] != "." else base
                    value  = round((latest_v / base - 1) * 100, 2)
                    prev_r = round((prev_v   / prev_base - 1) * 100, 2)
                else:
                    value  = round(latest_v, 2) if unit != "건" else int(latest_v)
                    prev_r = round(prev_v,   2) if unit != "건" else int(prev_v)

                result[label] = {
                    "value": value,
                    "prev":  prev_r,
                    "unit":  unit,
                    "period": obs[0]["date"][:7],
                }
        except Exception as e:
            logger.warning(f"FRED {sid} error: {e}")

    await asyncio.gather(*[fetch_one(*t) for t in tasks])
    return result


# ─────────────────────────────────────────────────
# World Bank — 한국 연간 fallback
# ─────────────────────────────────────────────────
WB_KOREA = {
    "FP.CPI.TOTL.ZG":    ("KR_CPI",    "%"),
    "NY.GDP.MKTP.KD.ZG": ("KR_GDP",   "%"),
    "SL.UEM.TOTL.ZS":    ("KR_UNRATE","%"),
}

async def _wb_fetch(session: aiohttp.ClientSession) -> dict:
    result = {}
    for indicator, (label, unit) in WB_KOREA.items():
        try:
            url = f"https://api.worldbank.org/v2/country/KR/indicator/{indicator}?format=json&mrv=3"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                d = await r.json(content_type=None)
                items = [x for x in (d[1] or []) if x.get("value") is not None]
                if items:
                    result[label] = {
                        "value":  round(items[0]["value"], 2),
                        "prev":   round(items[1]["value"], 2) if len(items) > 1 else round(items[0]["value"], 2),
                        "unit":   unit,
                        "period": items[0]["date"],
                    }
        except Exception as e:
            logger.warning(f"WB {indicator}: {e}")
    return result


# ─────────────────────────────────────────────────
# 지표 카드 포맷 조립
# ─────────────────────────────────────────────────
INDICATOR_DEFS = {
    # ── 미국
    "US_CPI": {
        "key": "US_CPI", "country": "us",
        "name_en": "CPI", "name_ko": "소비자물가지수",
        "category": "물가", "source": "BLS",
        "threshold": None,
        "desc": "소비자가 체감하는 물가. Fed 금리 결정 핵심 지표. 전년 동월 대비 변화율.",
    },
    "US_CORE_CPI": {
        "key": "US_CORE_CPI", "country": "us",
        "name_en": "Core CPI", "name_ko": "근원 소비자물가",
        "category": "물가", "source": "BLS",
        "threshold": None,
        "desc": "식품·에너지 제외 CPI. 기조적 물가 흐름을 파악하는 데 적합.",
    },
    "US_PCE": {
        "key": "US_PCE", "country": "us",
        "name_en": "PCE", "name_ko": "개인소비지출 물가",
        "category": "물가", "source": "FRED",
        "threshold": 2.0,
        "desc": "Fed 공식 물가 목표(2%) 기준. CPI보다 소비 패턴 변화를 더 잘 반영.",
    },
    "US_CORE_PCE": {
        "key": "US_CORE_PCE", "country": "us",
        "name_en": "Core PCE", "name_ko": "근원 PCE",
        "category": "물가", "source": "FRED",
        "threshold": 2.0,
        "desc": "Fed가 가장 중시하는 근원 물가. 2%가 목표치. 0.1%p 차이에도 시장 민감.",
    },
    "US_FED_RATE": {
        "key": "US_FED_RATE", "country": "us",
        "name_en": "Fed Funds Rate", "name_ko": "기준금리",
        "category": "금리", "source": "FRED",
        "threshold": None,
        "desc": "FOMC 연 8회 결정. 금리 인상 시 달러 강세·위험자산 하락 압력.",
    },
    "US_NFP": {
        "key": "US_NFP", "country": "us",
        "name_en": "Non-Farm Payrolls", "name_ko": "비농업 고용",
        "category": "고용", "source": "BLS",
        "threshold": 0,
        "desc": "매월 첫째 주 금요일 발표. 예상 대비 크게 상회 시 금리 압박.",
    },
    "US_UNRATE": {
        "key": "US_UNRATE", "country": "us",
        "name_en": "Unemployment Rate", "name_ko": "실업률",
        "category": "고용", "source": "BLS",
        "threshold": 4.5,
        "desc": "3.5~4%가 완전고용 수준. 급등 시 경기침체 신호.",
    },
    "US_CLAIMS": {
        "key": "US_CLAIMS", "country": "us",
        "name_en": "Jobless Claims", "name_ko": "신규 실업수당 청구",
        "category": "고용", "source": "FRED",
        "threshold": 300000,
        "desc": "매주 목요일 발표. 20~25만 건이 정상. 증가 추세 시 고용 냉각 신호.",
    },
    "US_GDP": {
        "key": "US_GDP", "country": "us",
        "name_en": "Real GDP Growth", "name_ko": "실질 GDP 성장률",
        "category": "성장", "source": "FRED",
        "threshold": 0,
        "desc": "분기별 발표. 2% 내외가 잠재성장률. 음수(2분기 연속) 시 공식 침체.",
    },
    "US_PMI": {
        "key": "US_PMI", "country": "us",
        "name_en": "ISM Manufacturing PMI", "name_ko": "ISM 제조업 PMI",
        "category": "성장", "source": "FRED",
        "threshold": 50,
        "desc": "50 이상 경기 확장, 이하 위축. 기업 구매담당자 설문 기반.",
    },
    # ── 한국
    "KR_CPI": {
        "key": "KR_CPI", "country": "kr",
        "name_en": "Korea CPI", "name_ko": "소비자물가지수",
        "category": "물가", "source": "FRED/WB",
        "threshold": 2.0,
        "desc": "한국은행 물가 목표 2%. 상회 시 금통위 기준금리 인상 압력.",
    },
    "KR_BASE_RATE": {
        "key": "KR_BASE_RATE", "country": "kr",
        "name_en": "BOK Base Rate", "name_ko": "기준금리",
        "category": "금리", "source": "FRED",
        "threshold": None,
        "desc": "한국은행 금통위 연 8회 결정. 인하 시 내수 부양·코스피 호재.",
    },
    "KR_UNRATE": {
        "key": "KR_UNRATE", "country": "kr",
        "name_en": "Korea Unemployment", "name_ko": "실업률",
        "category": "고용", "source": "FRED/WB",
        "threshold": 4.0,
        "desc": "2~3% 수준이 한국 정상 범위. 계절성이 강함.",
    },
    "KR_GDP": {
        "key": "KR_GDP", "country": "kr",
        "name_en": "Korea GDP Growth", "name_ko": "GDP 성장률",
        "category": "성장", "source": "FRED/WB",
        "threshold": 0,
        "desc": "수출 의존도 높아 글로벌 수요에 민감. 2~3% 성장이 정상 범위.",
    },
}

def _build_card(def_: dict, raw: dict) -> dict:
    """지표 정의 + 원시 데이터 → 카드 딕셔너리"""
    key = def_["key"]
    data = raw.get(key)

    impact_pos, impact_neg = MARKET_IMPACT.get(key, ("—", "—"))

    card = {
        **def_,
        "schedule": RELEASE_SCHEDULE.get(key, "—"),
        "impact_up":   impact_pos,
        "impact_down": impact_neg,
        "color": CATEGORY_COLOR.get(def_["category"], "blue"),
        "has_data": False,
        "value": None,
        "prev":  None,
        "unit":  "",
        "period": "—",
        "change": None,
        "trend": "flat",
    }
    if data:
        v = data["value"]
        p = data["prev"]
        chg = round(v - p, 4) if v is not None and p is not None else None
        trend = "up" if chg and chg > 0 else ("down" if chg and chg < 0 else "flat")
        card.update({
            "has_data": True,
            "value":  v,
            "prev":   p,
            "unit":   data["unit"],
            "period": data.get("period", "—"),
            "change": chg,
            "trend":  trend,
        })
    return card


# ─────────────────────────────────────────────────
# 메인 진입점
# ─────────────────────────────────────────────────
async def fetch_indicators() -> dict:
    conn = aiohttp.TCPConnector(ssl=SSL_CTX)
    async with aiohttp.ClientSession(connector=conn) as session:
        bls_task  = _bls_fetch(session)
        fred_task = _fred_fetch(session)
        wb_task   = _wb_fetch(session)
        bls, fred, wb = await asyncio.gather(bls_task, fred_task, wb_task)

    # BLS 데이터를 정규화된 키로 변환
    raw = {}
    raw["US_CPI"]     = bls.get("CPI")
    raw["US_CORE_CPI"]= bls.get("CORE_CPI")
    raw["US_NFP"]     = bls.get("NFP")
    raw["US_UNRATE"]  = bls.get("UNRATE")

    # FRED 데이터 병합 (키가 있을 때만)
    raw.update(fred)

    # WB 데이터로 한국 지표 fallback
    for key, wb_val in wb.items():
        if key not in raw or raw[key] is None:
            raw[key] = wb_val

    # 카드 조립
    us_cards = [_build_card(d, raw) for d in INDICATOR_DEFS.values() if d["country"] == "us"]
    kr_cards = [_build_card(d, raw) for d in INDICATOR_DEFS.values() if d["country"] == "kr"]

    return {
        "us": us_cards,
        "kr": kr_cards,
        "fred_enabled": bool(FRED_API_KEY),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
