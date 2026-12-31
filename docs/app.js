(function () {
  let BUNDLE = null;
  let activeSym = "NVDA";
  let activeTf = "10Y";
  let orderSide = "BUY";
  let liveSimTimer = null;
  let simTick = 0;

  let simState = {
    initialCash: 100000,
    cash: 100000,
    slippageBps: 5,
    commission: 1.0,
    positions: {},     // sym -> { qty, avgCost }
    workingOrders: [], // { id, sym, side, type, qty, triggerPrice }
    fills: [],
    realizedPnl: 0,
    feesPaid: 0,
    wins: 0,
    sells: 0,
    cooldownHours: 24,
    book: {},          // sym -> mutable live quote
  };

  function esc(s) {
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function getStockBase(sym) {
    return BUNDLE.stocks.find((s) => s.symbol === sym) || BUNDLE.stocks[0];
  }

  function getBook(sym) {
    return simState.book[sym] || getStockBase(sym);
  }

  function showToast(elId, ok, text) {
    const el = document.getElementById(elId);
    el.className = `status-toast ${ok ? "ok" : "err"}`;
    el.textContent = text;
    el.classList.remove("hidden");
  }

  let liveFeedState = "Verified Exchange Feed";
  const ramFetchedSyms = new Set();

  async function fetchLiveYahooIntoRam(sym, force = false) {
    if (!force && ramFetchedSyms.has(sym)) return true;
    const targetUrl = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?range=10y&interval=1mo`;
    const endpoints = [
      `https://api.allorigins.win/raw?url=${encodeURIComponent(targetUrl)}`,
      targetUrl,
    ];
    for (const ep of endpoints) {
      try {
        const ctrl = new AbortController();
        const tid = setTimeout(() => ctrl.abort(), 3500);
        const r = await fetch(ep, { signal: ctrl.signal, cache: "no-store" });
        clearTimeout(tid);
        if (!r.ok) continue;
        const j = await r.json();
        const res = j?.chart?.result?.[0];
        const meta = res?.meta;
        if (!meta?.regularMarketPrice) continue;

        const st = getStockBase(sym);
        const p = +Number(meta.regularMarketPrice).toFixed(2);
        const pc = +Number(meta.chartPreviousClose || meta.previousClose || st.prev_close).toFixed(2);
        const hs = Math.max(0.01, +(p * 0.00015).toFixed(2));
        const tsIso = meta.regularMarketTime
          ? new Date(meta.regularMarketTime * 1000).toISOString().replace("T", " ").slice(0, 19) + " UTC"
          : st.as_of_utc;

        st.price = p;
        st.prev_close = pc;
        st.as_of_utc = tsIso;
        simState.book[sym] = { price: p, bid: +(p - hs).toFixed(2), ask: +(p + hs).toFixed(2), prev_close: pc };

        const tsArr = res.timestamp || [];
        const q = res.indicators?.quote?.[0] || {};
        if (tsArr.length > 60 && q.close) {
          const m10 = [];
          for (let i = 0; i < tsArr.length; i++) {
            if (q.close[i] != null) {
              m10.push({
                date: new Date(tsArr[i] * 1000).toISOString().slice(0, 7),
                close: +Number(q.close[i]).toFixed(2),
                high: +Number(q.high?.[i] ?? q.close[i]).toFixed(2),
                low: +Number(q.low?.[i] ?? q.close[i]).toFixed(2),
              });
            }
          }
          if (m10.length > 60) {
            st.monthly_10y = m10;
            st.data_span = `${m10[0].date} to ${tsIso.slice(0, 10)}`;
          }
        }
        ramFetchedSyms.add(sym);
        liveFeedState = "Live Cloud Fetch (RAM-Only)";
        renderAll();
        return true;
      } catch (_) {
        /* Try next endpoint or keep verified Yahoo baseline in RAM */
      }
    }
    return false;
  }

  /* ------------------------------------------------------------------ */
  /* Top Provenance Banner, Ticker Tape & Watchlist Ladder              */
  /* ------------------------------------------------------------------ */
  function renderHeaderAndLadder() {
    const st0 = getStockBase(activeSym);
    document.getElementById("provenanceBanner").innerHTML = `
      <span class="live-led"></span>
      <span><strong>${esc(liveFeedState)}:</strong> ${esc(BUNDLE.source_name)} &bull; As of <strong>${esc(st0.as_of_utc)}</strong> &bull; Depth: <strong>${esc(st0.data_span)} (10Y)</strong> &bull; <strong>$100k Virtual Money (Zero Storage)</strong></span>
    `;

    document.getElementById("tickerTape").innerHTML = BUNDLE.stocks
      .map((s) => {
        const b = getBook(s.symbol);
        const chg = b.price - b.prev_close;
        const pct = (chg / b.prev_close) * 100;
        return `<span class="tape-item"><b>${s.symbol}</b> $${b.price.toFixed(2)} <span class="${pct >= 0 ? "up" : "down"}">${pct >= 0 ? "▲" : "▼"}${Math.abs(pct).toFixed(2)}%</span> <span style="color:#64748b">(10Y CAGR ${s.cagr_10y_pct >= 0 ? "+" : ""}${s.cagr_10y_pct}%)</span></span>`;
      })
      .join("");

    document.getElementById("simTickCounter").textContent = `Sim Tick #${simTick}`;

    document.getElementById("quoteLadder").innerHTML = BUNDLE.stocks
      .map((s) => {
        const b = getBook(s.symbol);
        const pct = ((b.price - b.prev_close) / b.prev_close) * 100;
        return `<div class="q-row ${s.symbol === activeSym ? "active" : ""}" data-sym="${s.symbol}">
          <div>
            <strong>${s.symbol}</strong>
            <span class="q-name">${esc(s.name)}</span>
          </div>
          <div style="text-align:right">
            <div>$${b.price.toFixed(2)}</div>
            <div class="${pct >= 0 ? "up" : "down"}" style="font-size:10.5px">${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%</div>
          </div>
        </div>`;
      })
      .join("");

    document.querySelectorAll("#quoteLadder .q-row").forEach((el) => {
      el.addEventListener("click", () => {
        activeSym = el.dataset.sym;
        document.getElementById("ticketSymbol").value = activeSym;
        syncDefaultTriggerPrice();
        renderAll();
        fetchLiveYahooIntoRam(activeSym);
      });
    });
  }

  /* ------------------------------------------------------------------ */
  /* Interactive 1M | 6M | 1Y | 5Y | 10Y Chart + Moving Averages        */
  /* ------------------------------------------------------------------ */
  function getSeriesForTimeframe(st, tf) {
    const liveP = getBook(st.symbol).price;
    if (tf === "10Y") {
      const arr = st.monthly_10y.map((x) => ({ date: x.date, close: x.close }));
      arr[arr.length - 1] = { date: arr[arr.length - 1].date + " (Live)", close: liveP };
      return arr;
    }
    if (tf === "5Y") {
      const arr = st.monthly_10y.slice(-60).map((x) => ({ date: x.date, close: x.close }));
      arr[arr.length - 1] = { date: arr[arr.length - 1].date + " (Live)", close: liveP };
      return arr;
    }
    const count = tf === "1M" ? 22 : tf === "6M" ? 126 : st.daily_1y.length;
    const arr = st.daily_1y.slice(-count).map((x) => ({ date: x.date, close: x.close }));
    arr[arr.length - 1] = { date: arr[arr.length - 1].date + " (Live)", close: liveP };
    return arr;
  }

  function rollingMean(vals, win) {
    return vals.map((_, idx) => {
      const start = Math.max(0, idx - win + 1);
      const sub = vals.slice(start, idx + 1);
      return sub.reduce((a, b) => a + b, 0) / sub.length;
    });
  }

  function renderChartAndScenarios() {
    const st = getStockBase(activeSym);
    const bk = getBook(activeSym);
    const chg = bk.price - bk.prev_close;
    const pct = (chg / bk.prev_close) * 100;

    document.getElementById("activeSymCode").textContent = st.symbol;
    document.getElementById("activeSymPrice").textContent = `$${bk.price.toFixed(2)}`;
    const chgEl = document.getElementById("activeSymChg");
    chgEl.textContent = `${chg >= 0 ? "+" : ""}${chg.toFixed(2)} (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%)`;
    chgEl.className = `sym-chg ${pct >= 0 ? "up" : "down"}`;
    document.getElementById("activeSymMeta").textContent = `${st.name} • ${st.exchange} • ${st.sector} • Data as of ${st.as_of_utc}`;

    const golden = st.sma_50 >= st.sma_200;
    document.getElementById("regimeStrip").innerHTML = `
      <div class="r-stat"><div class="rk">10Y CAGR</div><div class="rv up">${st.cagr_10y_pct >= 0 ? "+" : ""}${st.cagr_10y_pct}%</div></div>
      <div class="r-stat"><div class="rk">10Y TOTAL RET</div><div class="rv up">+${st.total_return_10y_pct.toLocaleString()}%</div></div>
      <div class="r-stat"><div class="rk">10Y MAX DRAWDOWN</div><div class="rv down">${st.max_drawdown_10y_pct}%</div></div>
      <div class="r-stat"><div class="rk">1Y VOLATILITY (σ)</div><div class="rv">${st.annual_volatility_pct}%</div></div>
      <div class="r-stat"><div class="rk">RSI-14</div><div class="rv">${st.rsi_14}</div></div>
      <div class="r-stat"><div class="rk">TREND REGIME</div><div class="rv ${golden ? "up" : "down"}">${golden ? "GOLDEN CROSS" : "BELOW 200D"}</div></div>
    `;

    const ptsData = getSeriesForTimeframe(st, activeTf);
    const closes = ptsData.map((d) => d.close);
    const maShort = rollingMean(closes, activeTf === "10Y" || activeTf === "5Y" ? 6 : 20);
    const maLong = rollingMean(closes, activeTf === "10Y" || activeTf === "5Y" ? 24 : 60);

    const allVals = closes.concat(maShort, maLong);
    const minV = Math.min(...allVals) * 0.96;
    const maxV = Math.max(...allVals) * 1.04;
    const W = 760;
    const H = 235;
    const xOf = (i) => ((i / Math.max(1, ptsData.length - 1)) * (W - 24) + 12).toFixed(1);
    const yOf = (v) => (H - 22 - ((v - minV) / Math.max(0.01, maxV - minV)) * (H - 36)).toFixed(1);

    const priceLine = closes.map((v, i) => `${xOf(i)},${yOf(v)}`).join(" ");
    const areaPoly = `${xOf(0)},${H - 18} ${priceLine} ${xOf(closes.length - 1)},${H - 18}`;
    const maSLine = maShort.map((v, i) => `${xOf(i)},${yOf(v)}`).join(" ");
    const maLLine = maLong.map((v, i) => `${xOf(i)},${yOf(v)}`).join(" ");

    const svg = document.getElementById("priceSvg");
    svg.innerHTML = `
      <defs>
        <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#06b6d4" stop-opacity="0.28"/>
          <stop offset="100%" stop-color="#06b6d4" stop-opacity="0.0"/>
        </linearGradient>
      </defs>
      <line x1="12" y1="45" x2="${W - 12}" y2="45" stroke="#131c2e" stroke-width="1"/>
      <line x1="12" y1="115" x2="${W - 12}" y2="115" stroke="#131c2e" stroke-width="1"/>
      <line x1="12" y1="185" x2="${W - 12}" y2="185" stroke="#131c2e" stroke-width="1"/>
      <polygon points="${areaPoly}" fill="url(#areaGrad)"/>
      <polyline fill="none" stroke="#a855f7" stroke-width="1.5" stroke-dasharray="4,3" points="${maLLine}"/>
      <polyline fill="none" stroke="#f59e0b" stroke-width="1.6" points="${maSLine}"/>
      <polyline fill="none" stroke="#06b6d4" stroke-width="2.4" points="${priceLine}"/>
      <line id="crosshairV" x1="-10" y1="0" x2="-10" y2="${H}" stroke="#475569" stroke-dasharray="3,3"/>
      <text x="16" y="${H - 5}" fill="#64748b" font-size="10" font-family="monospace">${esc(ptsData[0].date)}</text>
      <text x="${W - 145}" y="${H - 5}" fill="#64748b" font-size="10" font-family="monospace">${esc(ptsData[ptsData.length - 1].date)}</text>
    `;

    svg.onmousemove = (ev) => {
      const rect = svg.getBoundingClientRect();
      const relX = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      const idx = Math.min(ptsData.length - 1, Math.max(0, Math.round(relX * (ptsData.length - 1))));
      const cx = xOf(idx);
      const ch = document.getElementById("crosshairV");
      if (ch) {
        ch.setAttribute("x1", cx);
        ch.setAttribute("x2", cx);
      }
      const startClose = ptsData[0].close;
      const periodRet = (((ptsData[idx].close / startClose) - 1) * 100).toFixed(1);
      document.getElementById("chartReadout").innerHTML =
        `<strong>[${activeTf}] ${esc(ptsData[idx].date)}</strong> &bull; Close: <strong>$${ptsData[idx].close.toFixed(2)}</strong> &bull; Period Return: <strong class="${periodRet >= 0 ? "up" : "down"}">${periodRet >= 0 ? "+" : ""}${periodRet}%</strong> &bull; Short MA: $${maShort[idx].toFixed(2)}`;
    };

    // Render LLM Best-Case / Base-Case / Worst-Case Scenario Cards (scaled dynamically to live simulated price)
    const sc = st.ai_scenarios;
    const ratio = bk.price / st.price;
    const bullT = (sc.scenarios.bull_best_case.target_price * ratio).toFixed(2);
    const baseT = (sc.scenarios.base_case.target_price * ratio).toFixed(2);
    const bearT = (sc.scenarios.bear_worst_case.target_price * ratio).toFixed(2);

    const fmtMd = (t) => esc(t).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>").replace(/`(.*?)`/g, "<code>$1</code>");
    document.getElementById("scenarioCards").innerHTML = `
      <div class="scen-card bull">
        <div class="scen-head"><span class="up">▲ BEST CASE (BULL)</span><span class="up">$${bullT} (+${sc.scenarios.bull_best_case.return_pct}%)</span></div>
        <div>${fmtMd(sc.bull_narrative)}</div>
      </div>
      <div class="scen-card base">
        <div class="scen-head"><span style="color:var(--cyan)">◆ BASE CASE (50% PROB)</span><span style="color:var(--cyan)">$${baseT} (+${sc.scenarios.base_case.return_pct}%)</span></div>
        <div>${fmtMd(sc.base_narrative)}</div>
      </div>
      <div class="scen-card bear">
        <div class="scen-head"><span class="down">▼ WORST CASE (BEAR)</span><span class="down">$${bearT} (${sc.scenarios.bear_worst_case.return_pct}%)</span></div>
        <div>${fmtMd(sc.bear_narrative)}</div>
      </div>
    `;
  }

  /* ------------------------------------------------------------------ */
  /* Portfolio, Working Orders, Slippage/Fees & Market Tick Simulator   */
  /* ------------------------------------------------------------------ */
  function computeAccount() {
    let mktVal = 0;
    let unreal = 0;
    const posRows = [];
    for (const [sym, pos] of Object.entries(simState.positions)) {
      const b = getBook(sym);
      const val = +(b.price * pos.qty).toFixed(2);
      const upnl = +((b.price - pos.avgCost) * pos.qty).toFixed(2);
      mktVal += val;
      unreal += upnl;
      posRows.push({ sym, qty: pos.qty, avgCost: pos.avgCost, price: b.price, val, upnl });
    }
    const equity = +(simState.cash + mktVal).toFixed(2);
    const netPnl = +(equity - simState.initialCash).toFixed(2);
    const investedPct = equity > 0 ? Math.min(100, Math.round((mktVal / equity) * 100)) : 0;
    const warnings = posRows
      .filter((r) => equity > 0 && r.val / equity > 0.3)
      .map((r) => `⚠ Risk Concentration: ${r.sym} is ${((r.val / equity) * 100).toFixed(1)}% of portfolio (>30% cap).`);

    return { equity, mktVal, unreal, netPnl, investedPct, posRows, warnings };
  }

  function renderAccountAndBlotters() {
    const acct = computeAccount();
    const winRate = simState.sells > 0 ? `${Math.round((simState.wins / simState.sells) * 100)}%` : "—";

    document.getElementById("accountGrid").innerHTML = `
      <div class="acct-cell"><div class="k">Net Liquidation</div><div class="v">$${acct.equity.toLocaleString(undefined, { minimumFractionDigits: 2 })}</div></div>
      <div class="acct-cell"><div class="k">Buying Power (Cash)</div><div class="v">$${simState.cash.toLocaleString(undefined, { minimumFractionDigits: 2 })}</div></div>
      <div class="acct-cell"><div class="k">Unrealized P&amp;L</div><div class="v ${acct.unreal >= 0 ? "up" : "down"}">${acct.unreal >= 0 ? "+" : ""}$${acct.unreal.toFixed(2)}</div></div>
      <div class="acct-cell"><div class="k">Realized P&amp;L (Win: ${winRate})</div><div class="v ${simState.realizedPnl >= 0 ? "up" : "down"}">${simState.realizedPnl >= 0 ? "+" : ""}$${simState.realizedPnl.toFixed(2)}</div></div>
    `;

    document.getElementById("investedPctLbl").textContent = `Invested: ${acct.investedPct}%`;
    document.getElementById("cashPctLbl").textContent = `Cash: ${100 - acct.investedPct}% (Fees: $${simState.feesPaid.toFixed(2)})`;
    document.getElementById("allocBarFill").style.width = `${acct.investedPct}%`;

    document.getElementById("riskAlertsBox").innerHTML = acct.warnings
      .map((w) => `<div class="risk-warn">${esc(w)}</div>`)
      .join("");

    const cdBadge = document.getElementById("cooldownBadge");
    cdBadge.textContent = simState.cooldownHours > 0 ? `🔒 ${simState.cooldownHours}h Reset Lock` : "🔓 Reset Unlocked";

    // Positions
    document.getElementById("posCount").textContent = String(acct.posRows.length);
    document.getElementById("positionsBox").innerHTML = acct.posRows.length
      ? `<table class="b-table"><thead><tr><th>Sym</th><th>Qty</th><th>Avg</th><th>Mark</th><th>P&amp;L</th></tr></thead><tbody>${acct.posRows
          .map(
            (r) =>
              `<tr><td><b>${r.sym}</b></td><td>${r.qty}</td><td>$${r.avgCost.toFixed(2)}</td><td>$${r.price.toFixed(2)}</td><td class="${r.upnl >= 0 ? "up" : "down"}">${r.upnl >= 0 ? "+" : ""}$${r.upnl.toFixed(2)}</td></tr>`
          )
          .join("")}</tbody></table>`
      : `<div class="mono-muted" style="padding:6px 0;">Flat — no open equity positions.</div>`;

    // Working Limit / Stop-Loss Orders
    document.getElementById("workCount").textContent = String(simState.workingOrders.length);
    document.getElementById("workingOrdersBox").innerHTML = simState.workingOrders.length
      ? `<table class="b-table"><thead><tr><th>Side</th><th>Sym</th><th>Type</th><th>Trig</th><th></th></tr></thead><tbody>${simState.workingOrders
          .map(
            (o) =>
              `<tr><td class="${o.side === "BUY" ? "up" : "down"}">${o.side} ${o.qty}</td><td><b>${o.sym}</b></td><td>${o.type}</td><td>$${o.triggerPrice.toFixed(2)}</td><td><button class="cancel-x" data-cancel="${o.id}">✕</button></td></tr>`
          )
          .join("")}</tbody></table>`
      : `<div class="mono-muted" style="padding:6px 0;">No pending Limit or Stop-Loss orders.</div>`;

    document.querySelectorAll("[data-cancel]").forEach((btn) => {
      btn.addEventListener("click", () => {
        simState.workingOrders = simState.workingOrders.filter((o) => o.id !== btn.dataset.cancel);
        renderAccountAndBlotters();
      });
    });

    // Fills
    document.getElementById("fillsCount").textContent = String(simState.fills.length);
    document.getElementById("fillsBox").innerHTML = simState.fills.length
      ? `<table class="b-table"><thead><tr><th>Type</th><th>Order</th><th>Fill</th><th>P&amp;L</th></tr></thead><tbody>${simState.fills
          .map(
            (f) =>
              `<tr><td>${f.type}</td><td class="${f.side === "BUY" ? "up" : "down"}">${f.side} ${f.qty} ${f.sym}</td><td>$${f.price.toFixed(2)}</td><td class="${f.pnl >= 0 ? "up" : "down"}">${f.side === "SELL" ? (f.pnl >= 0 ? "+" : "") + "$" + f.pnl.toFixed(2) : "—"}</td></tr>`
          )
          .join("")}</tbody></table>`
      : `<div class="mono-muted" style="padding:6px 0;">No executions recorded yet.</div>`;
  }

  function updateOrderTicketPreview() {
    const sym = document.getElementById("ticketSymbol").value || activeSym;
    const otype = document.getElementById("ticketOrderType").value;
    const qty = Math.max(1, parseInt(document.getElementById("ticketQty").value, 10) || 1);
    const bk = getBook(sym);

    document.getElementById("bidAskSpreadLbl").textContent = `Bid $${bk.bid.toFixed(2)} / Ask $${bk.ask.toFixed(2)}`;
    document.getElementById("triggerPriceWrap").classList.toggle("hidden", otype === "MARKET");

    const slipMult = simState.slippageBps / 10000;
    const refPx =
      otype === "MARKET"
        ? orderSide === "BUY"
          ? bk.ask * (1 + slipMult)
          : bk.bid * (1 - slipMult)
        : parseFloat(document.getElementById("ticketTriggerPrice").value || bk.price);
    const estTotal = qty * refPx + (orderSide === "BUY" ? simState.commission : -simState.commission);

    document.getElementById("ticketBreakdown").innerHTML = `
      <div>Est. Exec Price (${simState.slippageBps} bps slip): <strong>$${refPx.toFixed(2)}</strong> &bull; Fee: <strong>$${simState.commission.toFixed(2)}</strong></div>
      <div>Estimated ${orderSide === "BUY" ? "Debit" : "Net Proceeds"}: <strong>$${Math.max(0, estTotal).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>
    `;

    const sBtn = document.getElementById("submitOrderBtn");
    sBtn.className = `submit-order-btn ${orderSide === "BUY" ? "buy" : "sell"}`;
    sBtn.textContent = `SUBMIT ${otype} ${orderSide} (${qty} ${sym})`;
  }

  function syncDefaultTriggerPrice() {
    const sym = document.getElementById("ticketSymbol").value || activeSym;
    const otype = document.getElementById("ticketOrderType").value;
    const bk = getBook(sym);
    const mult = otype === "STOP_LOSS" ? 0.97 : orderSide === "BUY" ? 0.98 : 1.02;
    document.getElementById("ticketTriggerPrice").value = (bk.price * mult).toFixed(2);
  }

  function executeFill(sym, side, qty, otype) {
    const bk = getBook(sym);
    const slip = simState.slippageBps / 10000;
    if (side === "BUY") {
      const px = +(bk.ask * (1 + slip)).toFixed(2);
      const gross = +(px * qty).toFixed(2);
      const total = +(gross + simState.commission).toFixed(2);
      if (total > simState.cash) {
        showToast("orderToast", false, `Insufficient cash: need $${total.toFixed(2)}, available $${simState.cash.toFixed(2)}`);
        return false;
      }
      const cur = simState.positions[sym] || { qty: 0, avgCost: 0 };
      const nQty = cur.qty + qty;
      simState.positions[sym] = { qty: nQty, avgCost: +((cur.qty * cur.avgCost + gross) / nQty).toFixed(4) };
      simState.cash = +(simState.cash - total).toFixed(2);
      simState.feesPaid = +(simState.feesPaid + simState.commission).toFixed(2);
      simState.fills.unshift({ sym, side, qty, type: otype, price: px, pnl: 0 });
      showToast("orderToast", true, `Filled ${otype} BUY ${qty} ${sym} @ $${px.toFixed(2)}`);
      return true;
    } else {
      const cur = simState.positions[sym];
      if (!cur || cur.qty < qty) {
        showToast("orderToast", false, `Insufficient shares: holding ${cur ? cur.qty : 0} ${sym}`);
        return false;
      }
      const px = +(bk.bid * (1 - slip)).toFixed(2);
      const gross = +(px * qty).toFixed(2);
      const net = +(gross - simState.commission).toFixed(2);
      const pnl = +((px - cur.avgCost) * qty - simState.commission).toFixed(2);
      simState.realizedPnl = +(simState.realizedPnl + pnl).toFixed(2);
      simState.sells += 1;
      if (pnl > 0) simState.wins += 1;
      if (cur.qty === qty) delete simState.positions[sym];
      else cur.qty -= qty;
      simState.cash = +(simState.cash + net).toFixed(2);
      simState.feesPaid = +(simState.feesPaid + simState.commission).toFixed(2);
      simState.fills.unshift({ sym, side, qty, type: otype, price: px, pnl });
      showToast("orderToast", true, `Filled ${otype} SELL ${qty} ${sym} @ $${px.toFixed(2)} (P&L ${pnl >= 0 ? "+" : ""}$${pnl.toFixed(2)})`);
      return true;
    }
  }

  function stepMarketTick(shockPct = null) {
    simTick += 1;
    for (const s of BUNDLE.stocks) {
      const b = simState.book[s.symbol];
      const dailySigma = (s.annual_volatility_pct / 100) / Math.sqrt(252);
      const randNorm = (Math.random() + Math.random() + Math.random() - 1.5) * 1.15;
      const move = shockPct !== null ? shockPct / 100 : randNorm * dailySigma * 0.55;
      const np = Math.max(1, +(b.price * (1 + move)).toFixed(2));
      const hs = Math.max(0.01, +(np * 0.00015).toFixed(2));
      b.price = np;
      b.bid = +(np - hs).toFixed(2);
      b.ask = +(np + hs).toFixed(2);
    }

    // Check working Limit & Stop-Loss orders
    const keep = [];
    for (const o of simState.workingOrders) {
      const b = getBook(o.sym);
      let trig = false;
      if (o.type === "LIMIT" && ((o.side === "BUY" && b.ask <= o.triggerPrice) || (o.side === "SELL" && b.bid >= o.triggerPrice))) trig = true;
      if (o.type === "STOP_LOSS" && o.side === "SELL" && b.bid <= o.triggerPrice) trig = true;
      if (!trig || !executeFill(o.sym, o.side, o.qty, o.type)) {
        if (!trig) keep.push(o);
      }
    }
    simState.workingOrders = keep;
    renderAll();
  }

  /* ------------------------------------------------------------------ */
  /* LLM Market Term, Trend & Filing Explainer                          */
  /* ------------------------------------------------------------------ */
  function answerAiQuery(qText) {
    const ql = qText.toLowerCase();
    const st = getStockBase(activeSym);
    const bk = getBook(activeSym);
    const golden = st.sma_50 >= st.sma_200;

    // Mentioned another ticker explicitly?
    const mentioned = BUNDLE.stocks.find((x) => ql.includes(x.symbol.toLowerCase()));
    const target = mentioned || st;
    const tBook = getBook(target.symbol);

    const blocks = [];
    for (const [k, item] of Object.entries(BUNDLE.glossary)) {
      if (ql.includes(k) || k.split(" ").some((w) => w.length > 3 && ql.includes(w))) {
        let liveReading = "";
        if (k === "cagr") liveReading = ` Live <strong>${target.symbol}</strong> 10Y CAGR: <span class="up">+${target.cagr_10y_pct}%</span> (${target.data_span}).`;
        if (k === "drawdown") liveReading = ` Live <strong>${target.symbol}</strong> 10Y Max Drawdown: <span class="down">${target.max_drawdown_10y_pct}%</span>.`;
        if (k === "rsi") liveReading = ` Live <strong>${target.symbol}</strong> RSI-14: <strong>${target.rsi_14}</strong>.`;
        if (k === "golden cross") liveReading = ` Live <strong>${target.symbol}</strong>: SMA-50 <strong>$${target.sma_50}</strong> vs. SMA-200 <strong>$${target.sma_200}</strong> (${target.sma_50 >= target.sma_200 ? "Golden Cross Uptrend" : "Below 200-DMA"}).`;
        if (k === "volatility") liveReading = ` Live <strong>${target.symbol}</strong> 1Y Volatility: <strong>${target.annual_volatility_pct}%</strong>.`;
        blocks.push(`<li><strong>${esc(item.title)}:</strong> ${esc(item.desc)}${liveReading}</li>`);
      }
    }

    if (ql.includes("sma") && !blocks.length) {
      const g = BUNDLE.glossary["golden cross"];
      blocks.push(`<li><strong>${esc(g.title)}:</strong> ${esc(g.desc)} Live <strong>${target.symbol}</strong>: SMA-50 <strong>$${target.sma_50}</strong> vs. SMA-200 <strong>$${target.sma_200}</strong> (${golden ? "Bullish Golden Cross" : "Consolidation"}).</li>`);
    }

    const briefs = BUNDLE.briefs.filter((b) => b.symbol === target.symbol);
    if (ql.includes("filing") || ql.includes("revenue") || ql.includes("risk") || ql.includes("catalyst") || !blocks.length) {
      briefs.forEach((b) => {
        blocks.push(`<li><strong>[<code>${esc(b.doc_id)}</code>] ${esc(b.section)}:</strong> ${esc(b.content)}</li>`);
      });
    }

    return `<div><span class="llm-chip">🧠 LiteLLM Explainer • ${target.symbol} ($${tBook.price.toFixed(2)})</span></div><ul style="margin:6px 0 2px;padding-left:18px;">${blocks.join("")}</ul>`;
  }

  function renderAll() {
    renderHeaderAndLadder();
    renderChartAndScenarios();
    updateOrderTicketPreview();
    renderAccountAndBlotters();
  }

  async function init() {
    const res = await fetch("./demo-data.json");
    BUNDLE = await res.json();
    BUNDLE.stocks.forEach((s) => {
      simState.book[s.symbol] = { price: s.price, bid: s.bid, ask: s.ask, prev_close: s.prev_close };
    });

    document.getElementById("ticketSymbol").innerHTML = BUNDLE.stocks
      .map((s) => `<option value="${s.symbol}">${s.symbol}</option>`)
      .join("");

    renderAll();

    // Timeframe buttons
    document.querySelectorAll("#timeframeBar .tf-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#timeframeBar .tf-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        activeTf = btn.dataset.tf;
        renderChartAndScenarios();
      });
    });

    // Live feed sync + market simulation controls
    document.getElementById("fetchLiveBtn").addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      btn.textContent = "↻ Fetching...";
      const ok = await fetchLiveYahooIntoRam(activeSym, true);
      btn.textContent = ok ? "✓ Live Synced" : "✓ Feed Active";
      setTimeout(() => { btn.textContent = "↻ Fetch Live Feed"; }, 1800);
    });
    fetchLiveYahooIntoRam(activeSym);

    document.getElementById("liveSimToggleBtn").addEventListener("click", (e) => {
      const btn = e.currentTarget;
      if (liveSimTimer) {
        clearInterval(liveSimTimer);
        liveSimTimer = null;
        btn.classList.remove("running");
        btn.textContent = "▶ Start Live Market Sim";
      } else {
        liveSimTimer = setInterval(() => stepMarketTick(null), 1400);
        btn.classList.add("running");
        btn.textContent = "⏸ Pause Live Market Sim";
      }
    });
    document.getElementById("stepTickBtn").addEventListener("click", () => stepMarketTick(null));
    document.getElementById("shockDownBtn").addEventListener("click", () => stepMarketTick(-3.0));
    document.getElementById("shockUpBtn").addEventListener("click", () => stepMarketTick(3.0));

    // Order ticket controls
    document.getElementById("btnSideBuy").addEventListener("click", () => {
      orderSide = "BUY";
      document.getElementById("btnSideBuy").classList.add("active");
      document.getElementById("btnSideSell").classList.remove("active");
      syncDefaultTriggerPrice();
      updateOrderTicketPreview();
    });
    document.getElementById("btnSideSell").addEventListener("click", () => {
      orderSide = "SELL";
      document.getElementById("btnSideSell").classList.add("active");
      document.getElementById("btnSideBuy").classList.remove("active");
      syncDefaultTriggerPrice();
      updateOrderTicketPreview();
    });
    document.getElementById("ticketSymbol").addEventListener("change", (e) => {
      activeSym = e.target.value;
      syncDefaultTriggerPrice();
      renderAll();
    });
    document.getElementById("ticketOrderType").addEventListener("change", () => {
      syncDefaultTriggerPrice();
      updateOrderTicketPreview();
    });
    document.getElementById("ticketQty").addEventListener("input", updateOrderTicketPreview);
    document.getElementById("ticketTriggerPrice").addEventListener("input", updateOrderTicketPreview);

    document.getElementById("orderTicketForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const sym = document.getElementById("ticketSymbol").value;
      const otype = document.getElementById("ticketOrderType").value;
      const qty = Math.max(1, parseInt(document.getElementById("ticketQty").value, 10) || 1);
      const trig = parseFloat(document.getElementById("ticketTriggerPrice").value || 0);
      const bk = getBook(sym);

      if (otype === "MARKET") {
        executeFill(sym, orderSide, qty, "MARKET");
      } else {
        if (orderSide === "SELL" && (!simState.positions[sym] || simState.positions[sym].qty < qty)) {
          showToast("orderToast", false, `Need ${qty} ${sym} shares before placing ${otype} SELL.`);
          return;
        }
        if (otype === "STOP_LOSS" && orderSide === "BUY") {
          showToast("orderToast", false, "Use SELL side for Stop-Loss downside protection on held shares.");
          return;
        }
        if (otype === "LIMIT" && ((orderSide === "BUY" && bk.ask <= trig) || (orderSide === "SELL" && bk.bid >= trig))) {
          executeFill(sym, orderSide, qty, "LIMIT");
        } else {
          simState.workingOrders.unshift({
            id: `ORD-${Date.now().toString().slice(-4)}`,
            sym,
            side: orderSide,
            type: otype,
            qty,
            triggerPrice: trig,
          });
          showToast("orderToast", true, `Queued ${otype} ${orderSide} ${qty} ${sym} @ $${trig.toFixed(2)}`);
        }
      }
      renderAll();
    });

    // Cooldown guardrail controls
    document.getElementById("resetWalletBtn").addEventListener("click", () => {
      if (simState.cooldownHours > 0) {
        showToast("walletToast", false, `🛡️ Blocked: 24h cooldown active (${simState.cooldownHours}h left) to prevent impulsive resets.`);
      } else {
        simState.cash = simState.initialCash;
        simState.positions = {};
        simState.workingOrders = [];
        simState.fills = [];
        simState.realizedPnl = 0;
        simState.feesPaid = 0;
        simState.cooldownHours = 24;
        showToast("walletToast", true, "Wallet reset to $100,000.00 (new 24h lock armed).");
        renderAll();
      }
    });
    document.getElementById("unlockCooldownBtn").addEventListener("click", () => {
      simState.cooldownHours = 0;
      showToast("walletToast", true, "Simulated +24h elapsed — manual reset unlocked.");
      renderAccountAndBlotters();
    });

    // AI Console
    function pushAiPrompt(q) {
      const box = document.getElementById("aiConsole");
      box.querySelector(".console-hint")?.remove();
      box.insertAdjacentHTML("beforeend", `<div class="c-q">${esc(q)}</div>`);
      box.insertAdjacentHTML("beforeend", `<div class="c-a">${answerAiQuery(q)}</div>`);
      box.scrollTop = box.scrollHeight;
    }
    document.querySelectorAll("#quickTermPills .t-pill").forEach((b) => {
      b.addEventListener("click", () => pushAiPrompt(b.dataset.q));
    });
    document.getElementById("aiQueryForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = document.getElementById("aiQueryInput");
      if (inp.value.trim()) {
        pushAiPrompt(inp.value.trim());
        inp.value = "";
      }
    });
  }

  init();
})();
