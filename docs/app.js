(function () {
  let DATA = null;
  let activeSymbol = "NVDA";
  let watchlist = new Set();
  let wallet = {
    initialCash: 100000,
    cash: 100000,
    positions: {}, // sym -> { qty, avgCost }
    realizedPnl: 0,
    trades: [],
    cooldownHoursLeft: 24,
  };

  function esc(s) {
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function getStock(sym) {
    return DATA.stocks.find((s) => s.symbol === sym) || DATA.stocks[0];
  }

  function calcPortfolio() {
    let mktVal = 0;
    let unreal = 0;
    const rows = [];
    for (const [sym, pos] of Object.entries(wallet.positions)) {
      const st = getStock(sym);
      const val = +(st.price * pos.qty).toFixed(2);
      const upnl = +((st.price - pos.avgCost) * pos.qty).toFixed(2);
      mktVal += val;
      unreal += upnl;
      rows.push({ sym, qty: pos.qty, avgCost: pos.avgCost, price: st.price, val, upnl });
    }
    const equity = +(wallet.cash + mktVal).toFixed(2);
    const netPnl = +(equity - wallet.initialCash).toFixed(2);
    return { equity, mktVal, unreal, netPnl, rows };
  }

  function renderTopAndPortfolio() {
    const p = calcPortfolio();
    document.getElementById("topEquityPill").textContent = `Equity: $${p.equity.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
    const pnlEl = document.getElementById("topPnlPill");
    pnlEl.textContent = `Net P&L: ${p.netPnl >= 0 ? "+" : ""}$${p.netPnl.toLocaleString(undefined, { minimumFractionDigits: 2 })}`;

    document.getElementById("portfolioKpis").innerHTML = `
      <div class="card"><div class="muted">Total Equity</div><div style="font-size:1.25rem;font-weight:800">$${p.equity.toLocaleString(undefined, { minimumFractionDigits: 2 })}</div></div>
      <div class="card"><div class="muted">Available Cash</div><div style="font-size:1.25rem;font-weight:800">$${wallet.cash.toLocaleString(undefined, { minimumFractionDigits: 2 })}</div></div>
      <div class="card"><div class="muted">Unrealized P&amp;L</div><div class="${p.unreal >= 0 ? "up" : "down"}" style="font-size:1.25rem">$${p.unreal.toFixed(2)}</div></div>
      <div class="card"><div class="muted">Realized P&amp;L</div><div class="${wallet.realizedPnl >= 0 ? "up" : "down"}" style="font-size:1.25rem">$${wallet.realizedPnl.toFixed(2)}</div></div>
    `;

    const cdBadge = document.getElementById("cooldownBadge");
    const cdTxt = document.getElementById("cooldownStatusText");
    if (wallet.cooldownHoursLeft > 0) {
      cdBadge.textContent = `🔒 ${wallet.cooldownHoursLeft}h Cooldown Active`;
      cdBadge.className = "tag warn";
      cdTxt.textContent = `Guardrail armed: manual balance reset locked for ${wallet.cooldownHoursLeft}h 00m to prevent impulsive drawdown resets.`;
    } else {
      cdBadge.textContent = `🔓 Cooldown Cleared`;
      cdBadge.className = "tag mcp";
      cdTxt.textContent = `24-hour cooldown window satisfied — manual $100,000 wallet reset is now permitted.`;
    }

    document.getElementById("holdingsWrap").innerHTML = p.rows.length
      ? `<table><thead><tr><th>Ticker</th><th>Qty</th><th>Avg Cost</th><th>Last</th><th>Unreal. P&amp;L</th></tr></thead><tbody>${p.rows
          .map(
            (r) =>
              `<tr><td><strong>${r.sym}</strong></td><td>${r.qty}</td><td>$${r.avgCost.toFixed(2)}</td><td>$${r.price.toFixed(2)}</td><td class="${r.upnl >= 0 ? "up" : "down"}">${r.upnl >= 0 ? "+" : ""}$${r.upnl.toFixed(2)}</td></tr>`
          )
          .join("")}</tbody></table>`
      : `<div class="muted" style="padding:0.75rem 0;">No open positions yet. Submit a BUY paper order above.</div>`;

    document.getElementById("tradesWrap").innerHTML = wallet.trades.length
      ? `<table><thead><tr><th>ID</th><th>Side</th><th>Ticker</th><th>Qty</th><th>Fill</th><th>Notional</th></tr></thead><tbody>${wallet.trades
          .map(
            (t) =>
              `<tr><td><code>${t.id}</code></td><td class="${t.side === "BUY" ? "up" : "down"}">${t.side}</td><td><strong>${t.sym}</strong></td><td>${t.qty}</td><td>$${t.price.toFixed(2)}</td><td>$${t.notional.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td></tr>`
          )
          .join("")}</tbody></table>`
      : `<div class="muted" style="padding:0.75rem 0;">No paper trades executed in this session yet.</div>`;
  }

  function renderResearchView() {
    document.getElementById("tickerList").innerHTML = DATA.stocks
      .map((s) => {
        const star = watchlist.has(s.symbol) ? "★ " : "";
        return `<div class="t-row ${s.symbol === activeSymbol ? "active" : ""}" data-sym="${s.symbol}">
          <div><strong>${star}${s.symbol}</strong> <span class="muted">• ${esc(s.name)}</span></div>
          <div><strong>$${s.price.toFixed(2)}</strong> <span class="${s.change_pct >= 0 ? "up" : "down"}">${s.change_pct >= 0 ? "+" : ""}${s.change_pct.toFixed(2)}%</span></div>
        </div>`;
      })
      .join("");

    document.querySelectorAll("#tickerList .t-row").forEach((el) => {
      el.addEventListener("click", () => {
        activeSymbol = el.dataset.sym;
        document.getElementById("thesisBox").classList.add("hidden");
        renderResearchView();
      });
    });

    const st = getStock(activeSymbol);
    const fc = st.forecast;
    document.getElementById("selectedStockTitle").textContent = `${st.symbol} — ${st.name} ($${st.price.toFixed(2)})`;
    document.getElementById("selectedStockSub").textContent = `${st.sector} • P/E ${st.pe_ratio}x`;

    const wb = document.getElementById("toggleWatchBtn");
    wb.className = "watch-btn" + (watchlist.has(st.symbol) ? " watched" : "");
    wb.textContent = watchlist.has(st.symbol) ? "★ In Watchlist" : "☆ Add Watchlist";

    document.getElementById("forecastStats").innerHTML = `
      <div class="s-box"><div class="k">5d / 20d SMA</div><div class="v">$${fc.sma_5.toFixed(2)} / $${fc.sma_20.toFixed(2)}</div></div>
      <div class="s-box"><div class="k">5-Day Target</div><div class="v">$${fc.target_price.toFixed(2)}</div></div>
      <div class="s-box"><div class="k">Baseline Signal</div><div class="v">${esc(fc.signal)}</div></div>
    `;

    // Render SVG sparkline (history solid + forecast dashed)
    const series = st.history.concat(fc.projected_prices);
    const minV = Math.min(...series) * 0.992;
    const maxV = Math.max(...series) * 1.008;
    const W = 520;
    const H = 130;
    const pt = (i, v) => `${((i / (series.length - 1)) * (W - 24) + 12).toFixed(1)},${(H - 14 - ((v - minV) / (maxV - minV)) * (H - 28)).toFixed(1)}`;
    const histPts = st.history.map((v, i) => pt(i, v)).join(" ");
    const projPts = [pt(st.history.length - 1, st.history[st.history.length - 1])]
      .concat(fc.projected_prices.map((v, idx) => pt(st.history.length + idx, v)))
      .join(" ");
    document.getElementById("sparkChart").innerHTML = `
      <polyline fill="none" stroke="#4f46e5" stroke-width="2.6" points="${histPts}" />
      <polyline fill="none" stroke="#059669" stroke-width="2.6" stroke-dasharray="5,4" points="${projPts}" />
    `;
  }

  function updateOrderPreview() {
    const sym = document.getElementById("orderSymbol").value;
    const qty = Math.max(1, Number(document.getElementById("orderQty").value || 1));
    const st = getStock(sym);
    document.getElementById("orderPreview").textContent = `Estimated Fill: ${qty} × $${st.price.toFixed(2)} = $${(qty * st.price).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;
  }

  function answerFilingRag(question) {
    const ql = question.toLowerCase();
    const toks = ql.match(/[a-z0-9]{2,}/g) || [];
    const scored = DATA.briefs.map((b) => {
      const hay = `${b.symbol} ${b.title} ${b.section} ${b.content}`.toLowerCase();
      let sc = 0;
      for (const t of toks) {
        if (hay.includes(t)) sc += b.symbol.toLowerCase() === t ? 6 : 1.5;
      }
      if (ql.includes("cloud") && ["MSFT", "AMZN", "GOOGL"].includes(b.symbol)) sc += 3;
      return { b, sc };
    });
    scored.sort((a, c) => c.sc - a.sc);
    const hits = scored.filter((x) => x.sc > 0).slice(0, 3).map((x) => x.b);
    const chosen = hits.length ? hits : DATA.briefs.filter((b) => b.symbol === activeSymbol);

    const items = chosen
      .map((d) => `<li><strong>[<code>${esc(d.doc_id)}</code>] ${esc(d.symbol)} — ${esc(d.section)}:</strong> ${esc(d.content)}</li>`)
      .join("");
    return `<div><strong>🧠 Cited Filing Synthesis (LiteLLM • Langfuse Trace Logged):</strong></div><ul style="margin:0.35rem 0;padding-left:1.15rem;">${items}</ul>`;
  }

  async function init() {
    const res = await fetch("./demo-data.json");
    DATA = await res.json();
    DATA.default_watchlist.forEach((s) => watchlist.add(s));

    document.getElementById("orderSymbol").innerHTML = DATA.stocks
      .map((s) => `<option value="${s.symbol}">${s.symbol} — $${s.price.toFixed(2)}</option>`)
      .join("");

    renderResearchView();
    renderTopAndPortfolio();
    updateOrderPreview();

    document.querySelectorAll(".tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(`panel-${btn.dataset.tab}`).classList.add("active");
      });
    });

    document.getElementById("toggleWatchBtn").addEventListener("click", () => {
      if (watchlist.has(activeSymbol)) watchlist.delete(activeSymbol);
      else watchlist.add(activeSymbol);
      renderResearchView();
    });

    document.getElementById("genThesisBtn").addEventListener("click", () => {
      const st = getStock(activeSymbol);
      const box = document.getElementById("thesisBox");
      box.classList.remove("hidden");
      box.innerHTML = `<div style="margin-bottom:0.3rem;"><span class="tag llm">🧠 LiteLLM Thesis • Citations: ${st.explanation.citations.join(", ")}</span></div><div>${esc(st.explanation.thesis).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")}</div>`;
    });

    function submitRag(q) {
      document.getElementById("ragEmpty")?.remove();
      const chat = document.getElementById("ragChatBox");
      chat.insertAdjacentHTML("beforeend", `<div class="bubble user">${esc(q)}</div>`);
      chat.insertAdjacentHTML("beforeend", `<div class="bubble bot">${answerFilingRag(q)}</div>`);
      chat.scrollTop = chat.scrollHeight;
    }

    document.getElementById("ragForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = document.getElementById("ragInput");
      if (inp.value.trim()) {
        submitRag(inp.value.trim());
        inp.value = "";
      }
    });
    document.querySelectorAll(".chip").forEach((c) => c.addEventListener("click", () => submitRag(c.dataset.q)));
    document.getElementById("clearRagBtn").addEventListener("click", () => {
      document.getElementById("ragChatBox").innerHTML = `<div class="empty-state" id="ragEmpty">Session RAG chat cleared.</div>`;
    });

    document.getElementById("orderSymbol").addEventListener("change", updateOrderPreview);
    document.getElementById("orderQty").addEventListener("input", updateOrderPreview);

    document.getElementById("orderForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const sym = document.getElementById("orderSymbol").value;
      const side = document.getElementById("orderSide").value;
      const qty = Math.max(1, parseInt(document.getElementById("orderQty").value, 10) || 1);
      const st = getStock(sym);
      const notional = +(st.price * qty).toFixed(2);
      const banner = document.getElementById("orderMsg");
      banner.classList.remove("hidden");

      if (side === "BUY") {
        if (notional > wallet.cash) {
          banner.className = "msg-banner err";
          banner.textContent = `❌ Insufficient cash: need $${notional.toLocaleString()}, available $${wallet.cash.toLocaleString()}.`;
          return;
        }
        const cur = wallet.positions[sym] || { qty: 0, avgCost: 0 };
        const newQty = cur.qty + qty;
        wallet.positions[sym] = { qty: newQty, avgCost: +((cur.qty * cur.avgCost + notional) / newQty).toFixed(4) };
        wallet.cash = +(wallet.cash - notional).toFixed(2);
      } else {
        const cur = wallet.positions[sym];
        if (!cur || cur.qty < qty) {
          banner.className = "msg-banner err";
          banner.textContent = `❌ Insufficient shares of ${sym} to sell ${qty}.`;
          return;
        }
        wallet.realizedPnl = +(wallet.realizedPnl + (st.price - cur.avgCost) * qty).toFixed(2);
        if (cur.qty === qty) delete wallet.positions[sym];
        else cur.qty -= qty;
        wallet.cash = +(wallet.cash + notional).toFixed(2);
      }
      wallet.trades.unshift({ id: `TRD-${String(wallet.trades.length + 1).padStart(3, "0")}`, sym, side, qty, price: st.price, notional });
      banner.className = "msg-banner ok";
      banner.textContent = `✅ Filled ${side} ${qty} ${sym} @ $${st.price.toFixed(2)} ($${notional.toLocaleString()})`;
      renderTopAndPortfolio();
    });

    document.getElementById("attemptResetBtn").addEventListener("click", () => {
      const msg = document.getElementById("walletMsg");
      msg.classList.remove("hidden");
      if (wallet.cooldownHoursLeft > 0) {
        msg.className = "msg-banner err";
        msg.textContent = `🛡️ Blocked by Cooldown Guardrail: manual wallet reset locked for ${wallet.cooldownHoursLeft}h to prevent impulsive balance resets.`;
      } else {
        wallet.cash = wallet.initialCash;
        wallet.positions = {};
        wallet.realizedPnl = 0;
        wallet.trades = [];
        wallet.cooldownHoursLeft = 24;
        msg.className = "msg-banner ok";
        msg.textContent = "✅ Virtual wallet reset to $100,000.00 (new 24h cooldown armed).";
        renderTopAndPortfolio();
      }
    });

    document.getElementById("simCooldownPassBtn").addEventListener("click", () => {
      wallet.cooldownHoursLeft = 0;
      const msg = document.getElementById("walletMsg");
      msg.classList.remove("hidden");
      msg.className = "msg-banner ok";
      msg.textContent = "⏩ Simulated +24h elapsed — cooldown unlocked. Click 'Attempt Manual Wallet Reset' to test.";
      renderTopAndPortfolio();
    });
  }

  init();
})();
