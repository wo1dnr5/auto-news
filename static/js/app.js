/* ════════════════════════════════════════
   Auto News — 실시간 WebSocket 클라이언트
   ════════════════════════════════════════ */

const WS_URL = `ws://${location.host}/ws`;
const PING_INTERVAL = 20_000; // 20초마다 ping

let ws = null;
let pingTimer = null;
let allNewsData = [];
let currentFilter = "all";
let prevPrices = {};   // 가격 변동 감지용

// ──────────────────────────────────────────────
// WebSocket 연결
// ──────────────────────────────────────────────
function connect() {
  ws = new WebSocket(WS_URL);

  ws.onopen = () => {
    setStatus(true);
    pingTimer = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send("ping");
    }, PING_INTERVAL);
  };

  ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      render(data);
    } catch (err) {
      console.error("Parse error:", err);
    }
  };

  ws.onclose = () => {
    setStatus(false);
    clearInterval(pingTimer);
    // 3초 후 재연결
    setTimeout(connect, 3000);
  };

  ws.onerror = () => ws.close();
}

function setStatus(online) {
  const el = document.getElementById("ws-status");
  if (online) {
    el.textContent = "● 실시간";
    el.className = "badge badge-online";
  } else {
    el.textContent = "● 재연결 중";
    el.className = "badge badge-offline";
  }
}

// ──────────────────────────────────────────────
// 전체 렌더링
// ──────────────────────────────────────────────
function render(data) {
  // 로딩 오버레이 제거
  const overlay = document.getElementById("loading-overlay");
  if (!overlay.classList.contains("hidden")) overlay.classList.add("hidden");

  // 업데이트 시각
  document.getElementById("updated-at").textContent = "업데이트: " + (data.updated_at || "");

  // 공포탐욕
  renderFearGreed(data.fear_greed);

  // 시장 데이터
  if (data.market) {
    renderIndices(data.market.indices || {});
    renderFX(data.market.fx || {});
    renderCommodities(data.market.commodities || {});
  }

  // 코인
  if (data.crypto) renderCrypto(data.crypto);

  // 거래량 TOP
  if (data.hot_stocks) renderHotStocks(data.hot_stocks);

  // 경제지표
  if (data.indicators) renderIndicators(data.indicators);

  // 뉴스
  if (data.news) {
    allNewsData = data.news;
    renderNews();
  }
}

// ──────────────────────────────────────────────
// 공포&탐욕 — 헤더 배너 + 게이지 위젯 + 코인탭 배너
// ──────────────────────────────────────────────
function renderFearGreed(fg) {
  if (!fg || fg.value === undefined) return;

  const val = parseInt(fg.value) || 0;

  let clsSuffix, icon, color, labelKo;
  if (val <= 24)      { clsSuffix = "extreme-fear";  icon = "😱"; color = "#ff6b6b"; labelKo = "극도 공포"; }
  else if (val <= 44) { clsSuffix = "fear";           icon = "😨"; color = "#ffa657"; labelKo = "공포"; }
  else if (val <= 55) { clsSuffix = "neutral";        icon = "😐"; color = "#d29922"; labelKo = "중립"; }
  else if (val <= 74) { clsSuffix = "greed";          icon = "😏"; color = "#3fb950"; labelKo = "탐욕"; }
  else                { clsSuffix = "extreme-greed";  icon = "🤑"; color = "#58a6ff"; labelKo = "극도 탐욕"; }

  // ── 헤더 배너
  const bar = document.getElementById("fg-bar");
  const lbl = document.getElementById("fg-label");
  if (bar && lbl) {
    bar.className = `fg-bar fg-${clsSuffix}`;
    lbl.textContent = `${icon} 공포&탐욕 지수: ${val} / 100 — ${labelKo}`;
  }

  // ── 전체탭 게이지 위젯
  const valBig   = document.getElementById("fg-val-big");
  const valLabel = document.getElementById("fg-val-label");
  const arc      = document.getElementById("fg-arc");
  const needle   = document.getElementById("fg-needle");

  if (valBig)   { valBig.textContent = val; valBig.style.color = color; }
  if (valLabel) { valLabel.textContent = `${icon} ${labelKo}`; }

  // ── 수평 바 + 썸
  const barFill  = document.getElementById("fg-bar-fill");
  const barThumb = document.getElementById("fg-bar-thumb");
  if (barFill)  barFill.style.transform  = `scaleX(${(100 - val) / 100})`;
  if (barThumb) { barThumb.style.left = `${val}%`; barThumb.style.background = color; }

  // ── 단계 카드 하이라이트
  const stageMap = { "extreme-fear": 0, "fear": 1, "neutral": 2, "greed": 3, "extreme-greed": 4 };
  document.querySelectorAll(".fg-stage").forEach((el, i) => {
    el.classList.toggle("active", i === stageMap[clsSuffix]);
  });

  // ── 설명 텍스트
  const descMap = {
    "extreme-fear":  "투자자들이 극도로 불안해하고 있습니다. 역사적으로 좋은 매수 기회가 되기도 합니다.",
    "fear":          "시장에 공포 심리가 퍼져 있습니다. 과매도 가능성을 고려해볼 시점입니다.",
    "neutral":       "시장이 균형 상태입니다. 특별한 방향성 없이 관망세가 이어지고 있습니다.",
    "greed":         "투자자들의 탐욕이 커지고 있습니다. 고점 경계가 필요할 수 있습니다.",
    "extreme-greed": "시장이 과열 상태입니다. 급격한 조정 리스크가 높아지고 있습니다.",
  };
  const descEl = document.getElementById("fg-desc");
  if (descEl) {
    descEl.textContent = descMap[clsSuffix] || "—";
    descEl.style.borderColor = color;
  }

  if (arc) {
    // 반원 호 둘레 ≈ π * 80 ≈ 251
    const total  = 251;
    const filled = (val / 100) * total;
    arc.style.stroke = color;
    arc.setAttribute("stroke-dasharray", `${filled.toFixed(1)} ${(total - filled).toFixed(1)}`);
  }

  if (needle) {
    // val=0 → 왼쪽(-180°), val=100 → 오른쪽(0°)
    const deg = (val / 100) * 180 - 180;
    const rad = (deg * Math.PI) / 180;
    const nx  = 100 + 72 * Math.cos(rad);
    const ny  = 100 + 72 * Math.sin(rad);
    needle.setAttribute("x2", nx.toFixed(1));
    needle.setAttribute("y2", ny.toFixed(1));
  }

}

// ──────────────────────────────────────────────
// 주가 지수
// ──────────────────────────────────────────────
function renderIndices(indices) {
  renderMarketCards("overview-indices", indices, fmt2);
}

function renderFX(fx) {
  renderMarketCards("overview-fx", fx, fmt4);
}

function renderCommodities(comm) {
  renderMarketCards("overview-commodities", comm, fmt2);
}

// ──────────────────────────────────────────────
// 주가지수 / 환율 / 원자재 TradingView 링크
// ──────────────────────────────────────────────
const TV_MARKET_LINKS = {
  // 주가지수
  "KOSPI":   "https://www.tradingview.com/chart/?symbol=KRX:KOSPI",
  "KOSDAQ":  "https://www.tradingview.com/chart/?symbol=KRX:KOSDAQ",
  "S&P500":  "https://www.tradingview.com/chart/?symbol=SP:SPX",
  "NASDAQ":  "https://www.tradingview.com/chart/?symbol=NASDAQ:NDX",
  "DOW":     "https://www.tradingview.com/chart/?symbol=DJ:DJI",
  "NIKKEI":  "https://www.tradingview.com/chart/?symbol=TVC:NI225",
  "항셍":    "https://www.tradingview.com/chart/?symbol=TVC:HSI",
  "상해":    "https://www.tradingview.com/chart/?symbol=SSE:000001",
  // 환율
  "USD/KRW": "https://www.tradingview.com/chart/?symbol=FX_IDC:USDKRW",
  "USD/JPY": "https://www.tradingview.com/chart/?symbol=FX:USDJPY",
  "EUR/USD": "https://www.tradingview.com/chart/?symbol=FX:EURUSD",
  "USD/CNY": "https://www.tradingview.com/chart/?symbol=FX_IDC:USDCNY",
  // 원자재
  "금":      "https://www.tradingview.com/chart/?symbol=TVC:GOLD",
  "은":      "https://www.tradingview.com/chart/?symbol=TVC:SILVER",
  "WTI유가": "https://www.tradingview.com/chart/?symbol=TVC:USOIL",
  "브렌트유":"https://www.tradingview.com/chart/?symbol=TVC:UKOIL",
};

// ──────────────────────────────────────────────
// 공통 마켓 카드 렌더
// ──────────────────────────────────────────────
function renderMarketCards(containerId, dataObj, formatFn) {
  const el = document.getElementById(containerId);
  if (!el) return;

  for (const [name, info] of Object.entries(dataObj)) {
    const price  = info.price || 0;
    const pct    = info.pct   || 0;
    const chg    = info.change || 0;
    const key    = containerId + "_" + name;
    const cls    = chg > 0 ? "up" : chg < 0 ? "down" : "flat";
    const arrow  = chg > 0 ? "▲" : chg < 0 ? "▼" : "—";
    const tvLink = TV_MARKET_LINKS[name];

    let flashCls = "";
    if (prevPrices[key] !== undefined && prevPrices[key] !== price) {
      flashCls = price > prevPrices[key] ? "flash-up" : "flash-down";
    }
    prevPrices[key] = price;

    let card = el.querySelector(`[data-key="${key}"]`);
    if (!card) {
      if (tvLink) {
        card = document.createElement("a");
        card.href   = tvLink;
        card.target = "_blank";
        card.rel    = "noopener";
        card.className = "mcard mcard-link";
      } else {
        card = document.createElement("div");
        card.className = "mcard";
      }
      card.dataset.key = key;
      el.appendChild(card);
    }

    if (flashCls) {
      card.classList.remove("flash-up", "flash-down");
      void card.offsetWidth;
      card.classList.add(flashCls);
    }

    const tvBadge = tvLink ? `<span class="mcard-tv">TradingView ↗</span>` : "";
    card.innerHTML = `
      <div class="mcard-name">${name}${tvBadge}</div>
      <div class="mcard-price">${formatFn(price)}</div>
      <div class="mcard-change ${cls}">
        ${arrow} ${Math.abs(pct).toFixed(2)}%
        <span style="font-weight:400;font-size:12px">(${chg > 0 ? "+" : ""}${formatFn(chg)})</span>
      </div>
    `;
  }
}

// ──────────────────────────────────────────────
// 코인 TradingView 링크 맵
// ──────────────────────────────────────────────
const TV_LINKS = {
  "비트코인": "https://www.tradingview.com/chart/?symbol=BINANCE:BTCUSDT",
  "이더리움": "https://www.tradingview.com/chart/?symbol=BINANCE:ETHUSDT",
  "솔라나":   "https://www.tradingview.com/chart/?symbol=BINANCE:SOLUSDT",
  "테더":     "https://www.tradingview.com/chart/?symbol=CRYPTOCAP:USDT",
  "리플":     "https://www.tradingview.com/chart/?symbol=BINANCE:XRPUSDT",
  "도지코인": "https://www.tradingview.com/chart/?symbol=BINANCE:DOGEUSDT",
};

// ──────────────────────────────────────────────
// 코인 카드
// ──────────────────────────────────────────────
function renderCrypto(crypto) {
  const overviewEl = document.getElementById("overview-crypto");
  const entries    = Object.entries(crypto);
  renderCryptoCards(overviewEl, entries);
}

function renderCryptoCards(container, entries) {
  if (!container) return;
  for (const [name, info] of entries) {
    const usd     = info.usd  || 0;
    const krw     = info.krw  || 0;
    const pct     = info.change_24h || 0;
    const stable  = info.is_stable || false;
    const cls     = stable ? "flat" : pct > 0 ? "up" : pct < 0 ? "down" : "flat";
    const arrow   = stable ? "—" : pct > 0 ? "▲" : pct < 0 ? "▼" : "—";
    const tvLink  = TV_LINKS[name];
    const key     = container.id + "_" + name;

    let flashCls = "";
    if (!stable && prevPrices[key] !== undefined && prevPrices[key] !== usd) {
      flashCls = usd > prevPrices[key] ? "flash-up" : "flash-down";
    }
    prevPrices[key] = usd;

    // 카드가 없으면 생성 (링크 여부에 따라 a 또는 div)
    let card = container.querySelector(`[data-key="${key}"]`);
    if (!card) {
      if (tvLink) {
        card = document.createElement("a");
        card.href   = tvLink;
        card.target = "_blank";
        card.rel    = "noopener";
        card.className = "mcard mcard-link";
      } else {
        card = document.createElement("div");
        card.className = "mcard";
      }
      card.dataset.key = key;
      container.appendChild(card);
    }

    if (flashCls) {
      card.classList.remove("flash-up", "flash-down");
      void card.offsetWidth;
      card.classList.add(flashCls);
    }

    const tvBadge = tvLink ? `<span class="mcard-tv">TradingView ↗</span>` : "";
    const pctLine = stable
      ? `<div class="mcard-change flat">— 스테이블코인</div>`
      : `<div class="mcard-change ${cls}">${arrow} ${Math.abs(pct).toFixed(2)}%</div>`;

    card.innerHTML = `
      <div class="mcard-name">${name}${tvBadge}</div>
      <div class="mcard-price">$${fmtCrypto(usd)}</div>
      ${pctLine}
      <div class="mcard-krw">₩ ${krw.toLocaleString("ko-KR")}</div>
    `;
  }
}

// ──────────────────────────────────────────────
// Yahoo Finance 심볼 → TradingView 심볼 변환
// ──────────────────────────────────────────────
function toTVLink(symbol, market) {
  let tvSym;
  if (market === "미국") {
    tvSym = symbol;                                      // NVDA, AAPL 그대로
  } else if (market === "한국") {
    tvSym = "KRX:" + symbol.replace(/\.(KS|KQ)$/, "");  // 005930.KS → KRX:005930
  } else if (market === "일본") {
    tvSym = "TSE:" + symbol.replace(/\.T$/, "");         // 7203.T → TSE:7203
  } else if (market === "중국") {
    if (symbol.endsWith(".SS"))
      tvSym = "SSE:"  + symbol.replace(".SS", "");       // 600519.SS → SSE:600519
    else if (symbol.endsWith(".SZ"))
      tvSym = "SZSE:" + symbol.replace(".SZ", "");       // 000858.SZ → SZSE:000858
    else tvSym = symbol;
  } else {
    tvSym = symbol;
  }
  return `https://www.tradingview.com/chart/?symbol=${tvSym}`;
}

// ──────────────────────────────────────────────
// 거래량 TOP 렌더링
// ──────────────────────────────────────────────
function renderHotStocks(hot) {
  const idMap = { "미국": "hot-us", "한국": "hot-kr", "일본": "hot-jp", "중국": "hot-cn" };

  for (const [market, stocks] of Object.entries(hot)) {
    const el = document.getElementById(idMap[market]);
    if (!el || !stocks.length) continue;

    el.innerHTML = stocks.map((s, i) => {
      const rank    = i + 1;
      const rankCls = rank <= 3 ? `rank-${rank}` : "";
      const pct     = s.pct || 0;
      const cls     = pct > 0 ? "up" : pct < 0 ? "down" : "flat";
      const arrow   = pct > 0 ? "▲" : pct < 0 ? "▼" : "—";
      const price   = fmtHotPrice(s.price, s.currency);
      const vol     = fmtVolume(s.volume);
      const tvLink  = toTVLink(s.symbol, market);

      return `
        <a class="hot-row" href="${tvLink}" target="_blank" rel="noopener">
          <div class="hot-rank ${rankCls}">${rank}</div>
          <div class="hot-info">
            <div class="hot-name">${escHtml(s.name)}</div>
            <div class="hot-symbol">${s.symbol}</div>
          </div>
          <div class="hot-right">
            <div class="hot-price">${price}</div>
            <div class="hot-pct ${cls}">${arrow} ${Math.abs(pct).toFixed(2)}%</div>
            <div class="hot-vol">거래량 ${vol}</div>
          </div>
        </a>`;
    }).join("");
  }
}

function fmtHotPrice(price, currency) {
  if (!price) return "—";
  const sym = currency === "KRW" ? "₩" : currency === "JPY" ? "¥" : currency === "CNY" ? "¥" : "$";
  if (currency === "KRW") return sym + price.toLocaleString("ko-KR", { maximumFractionDigits: 0 });
  if (currency === "JPY" || currency === "CNY") return sym + price.toLocaleString("ja-JP", { maximumFractionDigits: 2 });
  return sym + price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function fmtVolume(v) {
  if (!v) return "—";
  if (v >= 1_000_000_000) return (v / 1_000_000_000).toFixed(1) + "B";
  if (v >= 1_000_000)     return (v / 1_000_000).toFixed(1) + "M";
  if (v >= 1_000)         return (v / 1_000).toFixed(0) + "K";
  return v.toLocaleString();
}

// ──────────────────────────────────────────────
// 경제지표 렌더링
// ──────────────────────────────────────────────
const CAT_ORDER = ["물가", "금리", "고용", "성장"];
const CAT_ICON  = { "물가": "🔥", "금리": "🏦", "고용": "💼", "성장": "📈" };

function renderIndicators(indData) {
  if (!indData) return;
  renderIndSection("ind-us", indData.us || []);
  renderIndSection("ind-kr", indData.kr || []);
}

function renderIndSection(containerId, cards) {
  const el = document.getElementById(containerId);
  if (!el) return;

  // 카테고리별 그룹핑
  const groups = {};
  for (const card of cards) {
    if (!groups[card.category]) groups[card.category] = [];
    groups[card.category].push(card);
  }

  el.innerHTML = CAT_ORDER.map(cat => {
    if (!groups[cat]) return "";
    const cardHtml = groups[cat].map(buildIndCard).join("");
    return `
      <div class="ind-cat-group">
        <div class="ind-cat-header cat-${cat}">${CAT_ICON[cat] || ""} ${cat}</div>
        <div class="ind-cat-cards">${cardHtml}</div>
      </div>`;
  }).join("");
}

function buildIndCard(card) {
  const { has_data, value, prev, unit, change, trend,
          name_en, name_ko, source, period, desc, schedule } = card;

  const trendCls = has_data ? (trend === "up" ? "up" : trend === "down" ? "down" : "flat") : "flat";

  let valueHtml, changeHtml, prevHtml;
  if (has_data) {
    valueHtml  = `<span class="ind-value ${trendCls}">${fmtIndVal(value, unit)}</span>`;
    const arrow = trend === "up" ? "▲" : trend === "down" ? "▼" : "—";
    const chgStr = change !== null
      ? `${arrow} ${change > 0 ? "+" : ""}${fmtIndChg(change, unit)}`
      : "—";
    changeHtml = `<span class="ind-chg ${trendCls}">${chgStr}</span>`;
    prevHtml   = `<div class="ind-prev">전기 ${fmtIndVal(prev, unit)}</div>`;
  } else {
    valueHtml  = `<span class="ind-value flat ind-no-data">데이터 없음</span>`;
    changeHtml = "";
    prevHtml   = "";
  }

  return `
    <div class="ind-card">
      <div class="ind-meta">
        <span class="ind-source-badge">${escHtml(source)}</span>
        <span class="ind-period">${escHtml(period)}</span>
      </div>
      <div class="ind-name-en">${escHtml(name_en)}</div>
      <div class="ind-name-ko">${escHtml(name_ko)}</div>
      <div class="ind-value-row">${valueHtml}${changeHtml}</div>
      ${prevHtml}
      <div class="ind-desc">${escHtml(desc)}</div>
      <div class="ind-schedule">📅 ${escHtml(schedule)}</div>
    </div>`;
}

function fmtIndVal(v, unit) {
  if (v === null || v === undefined) return "—";
  if (unit === "%")  return v.toFixed(1) + "%";
  if (unit === "K")  return (v >= 0 ? "+" : "") + v.toLocaleString("en-US") + "K";
  if (unit === "건") return v.toLocaleString("ko-KR") + "건";
  if (unit === "")   return v.toFixed(1);
  return v + (unit || "");
}

function fmtIndChg(c, unit) {
  if (c === null || c === undefined) return "—";
  if (unit === "%")  return Math.abs(c).toFixed(2) + "%p";
  if (unit === "K")  return Math.abs(c).toLocaleString("en-US") + "K";
  if (unit === "건") return Math.abs(c).toLocaleString("ko-KR") + "건";
  if (unit === "")   return Math.abs(c).toFixed(2);
  return Math.abs(c) + (unit || "");
}

// ──────────────────────────────────────────────
// 뉴스 렌더링
// ──────────────────────────────────────────────
function renderNews() {
  // 전체 탭 미리보기 (최신 8개)
  renderNewsList("overview-news", allNewsData.slice(0, 8));

  // 뉴스 탭 전체 (필터 적용)
  const filtered = currentFilter === "all"
    ? allNewsData
    : allNewsData.filter(n => n.source === currentFilter);
  renderNewsList("news-full", filtered);
}

function renderNewsList(containerId, items) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = items.map(n => `
    <a class="news-item" href="${n.link}" target="_blank" rel="noopener">
      <span class="news-source src-${n.source}">${srcLabel(n.source)}</span>
      <div class="news-title">${escHtml(n.title)}</div>
      ${n.summary ? `<div class="news-summary">${escHtml(stripHtml(n.summary))}</div>` : ""}
      <div class="news-time">${n.published || ""}</div>
    </a>
  `).join("");
}

function srcLabel(src) {
  const map = {
    "WSJ":          "WSJ",
    "WSJ_Biz":      "WSJ",
    "Bloomberg":    "Bloomberg",
    "CNBC_Markets": "CNBC",
    "CNBC_Economy": "CNBC",
    "MarketWatch":  "MarketWatch",
    "FT":           "FT",
    "Economist":    "Economist",
    "SeekingAlpha": "Seeking Alpha",
    "Fortune":      "Fortune",
    "한국경제":     "한국경제",
    "매일경제":     "매일경제",
    "연합뉴스":     "연합뉴스",
  };
  return map[src] || src;
}

// ──────────────────────────────────────────────
// 유틸
// ──────────────────────────────────────────────
function fmt2(n) {
  if (n >= 1000) return n.toLocaleString("ko-KR", { maximumFractionDigits: 2 });
  return n.toFixed(2);
}

function fmt4(n) { return n.toFixed(4); }

function fmtCrypto(n) {
  if (n >= 10000) return n.toLocaleString("en-US", { maximumFractionDigits: 0 });
  if (n >= 1)     return n.toLocaleString("en-US", { maximumFractionDigits: 2 });
  return n.toFixed(6);
}

function escHtml(s) {
  return (s || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function stripHtml(s) {
  return (s || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

// ──────────────────────────────────────────────
// 탭 전환
// ──────────────────────────────────────────────
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach(c => c.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
  });
});

// ──────────────────────────────────────────────
// 뉴스 필터 버튼
// ──────────────────────────────────────────────
document.querySelectorAll(".filter-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".filter-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    currentFilter = btn.dataset.source;
    renderNews();
  });
});

// ──────────────────────────────────────────────
// 시작
// ──────────────────────────────────────────────
connect();
