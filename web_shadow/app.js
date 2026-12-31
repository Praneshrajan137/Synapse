"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const moneyFmt = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const fmtMoney = (v) => {
    const n = Number(v || 0);
    return n < 0 ? `-${moneyFmt.format(Math.abs(n))}` : moneyFmt.format(n);
  };
  const fmtSignedMoney = (v) => {
    const r = Math.round(Number(v || 0) * 100) / 100;
    if (r > 0) return `+${moneyFmt.format(r)}`;
    if (r < 0) return `-${moneyFmt.format(Math.abs(r))}`;
    return moneyFmt.format(0);
  };
  const fmtQty = (v) => {
    const n = Number(v || 0);
    return Number.isInteger(n) ? String(n) : n.toFixed(1);
  };
  const fmtProb = (p) => {
    const n = Number(p || 0);
    if (n <= 0) return "<0.0001";
    if (n < 0.0001) return n.toExponential(1);
    return n.toFixed(4);
  };
  let currentOrderCard = [];
  let editedOrders = new Map();
  let overrideCount = 0;
  let latestPhantomCounts = {};
  let sliderTimer = null;
  let tauMode = "auto";
  let auditAbort = null;
  let dsPrevState = null;
  let dsLastState = null;
  let dsHasRun = false;
  const DS_LABELS = {
    calm: "Calm Baseline (Normal Demand)",
    monsoon_double_whammy: "Monsoon Double-Whammy (2.5× Demand + Crunch)",
    persistent_phantom: "Persistent Phantom Stock (Stuck Book OH)",
    mw_rationing: "Mother-Warehouse Rationing Crunch",
    markdown_cannibalization: "Near-Expiry Markdown Cannibalization",
    chiller_cap: "Chiller Volume Cap Binding",
  };
  const DS_ABL_IDS = [
    ["abl-signal", "use_signal_forecast"], ["abl-evsi", "use_evsi_audit"],
    ["abl-mw", "use_network_alloc"], ["abl-lat", "use_lateral_rebalance"],
    ["abl-md", "use_markdown_opt"],
  ];
  const inrFmt = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 });
  const isFin = (v) => v !== undefined && v !== null && Number.isFinite(Number(v));
  const fmtInr = (v) => (!isFin(v) ? "—" : (Number(v) < 0 ? `-${inrFmt.format(Math.abs(Number(v)))}` : inrFmt.format(Number(v))));
  const fmtSignedInr = (v) => {
    if (!isFin(v)) return "—";
    const r = Math.round(Number(v) * 100) / 100;
    return r > 0 ? `+${inrFmt.format(r)}` : (r < 0 ? `-${inrFmt.format(Math.abs(r))}` : inrFmt.format(0));
  };
  const fmtPctVal = (v, isRatio) => (!isFin(v) ? "—" : `${(isRatio && Math.abs(Number(v)) <= 1.0 ? Number(v) * 100 : Number(v)).toFixed(1)}%`);
  const fmtSignedDelta = (v, unit, scale) => {
    if (!isFin(v)) return "—";
    const r = Math.round(Number(v) * (scale ? 1000 : 10)) / 10;
    return `${r > 0 ? "+" : ""}${(r === 0 ? 0 : r).toFixed(1)}${unit}`;
  };
  const dsReadState = () => ({
    preset: $("ds-preset").value || "calm",
    horizon_days: Number($("ds-horizon").value || 30),
    seed: Number($("ds-seed").value || 20261231),
    ablations: Object.fromEntries(DS_ABL_IDS.map(([id, key]) => [key, $(id).checked])),
  });
  const dsDefaultState = () => ({
    preset: $("ds-preset").options.length ? $("ds-preset").options[0].value : "calm",
    horizon_days: 30,
    seed: 20261231,
    ablations: Object.fromEntries(DS_ABL_IDS.map(([, key]) => [key, key !== "use_lateral_rebalance"])),
  });
  const dsApplyState = (st) => {
    if (st.preset) $("ds-preset").value = st.preset;
    $("ds-horizon").value = String(st.horizon_days);
    $("ds-seed").value = String(st.seed);
    DS_ABL_IDS.forEach(([id, key]) => { $(id).checked = Boolean(st.ablations[key]); });
  };
  const renderList = (ul, items) => {
    ul.replaceChildren();
    const arr = Array.isArray(items) ? items : (items ? [items] : []);
    arr.forEach((txt) => ul.appendChild(el("li", typeof txt === "string" ? txt : JSON.stringify(txt))));
    return arr.length;
  };
  const renderSandbox = (pack) => {
    const r = pack.rival_row1 || {};
    const s = pack.synapse || {};
    const dObj = pack.delta && typeof pack.delta === "object" ? pack.delta : null;
    const dNum = typeof pack.delta === "number" && Number.isFinite(pack.delta) ? pack.delta : undefined;
    const dVal = (k) => (dObj && dObj[k] !== undefined ? Number(dObj[k]) : (isFin(r[k]) && isFin(s[k]) ? Number(s[k]) - Number(r[k]) : undefined));
    const isRat = (k) => Math.abs(Number(r[k] || 0)) <= 1.0 && Math.abs(Number(s[k] || 0)) <= 1.0;
    const hDays = Math.max(1, Number((pack.replay_config && pack.replay_config.horizon_days) || 30));
    const perDay = (obj) => (obj.net_profit_per_day !== undefined ? Number(obj.net_profit_per_day) : Number(obj.net_profit || 0) / hDays);
    $("ds-meta").classList.remove("hidden");
    const cBadge = $("ds-conserved-badge");
    cBadge.textContent = pack.conserved ? "Conserved: YES" : "Conserved: NO";
    cBadge.className = `pill ${pack.conserved ? "pill-ok" : "pill-err"}`;
    const dg = String(pack.run_digest || "");
    const dgEl = $("ds-digest");
    dgEl.textContent = dg ? `${dg.slice(0, 12)}…` : "—";
    dgEl.title = dg;
    const flags = Array.isArray(pack.cardboard_flags) ? pack.cardboard_flags : [];
    $("ds-flags").textContent = flags.length ? `Flags: ${flags.join(", ")}` : "";
    const failCount = renderList($("ds-where-fails-list"), pack.where_it_fails);
    $("ds-where-fails").classList.toggle("hidden", failCount === 0);
    const warnCount = renderList($("ds-warnings"), pack.warnings);
    $("ds-warnings").classList.toggle("hidden", warnCount === 0);
    const ws = pack.worst_store && typeof pack.worst_store === "object" ? pack.worst_store : {};
    const wsNum = typeof pack.worst_store === "number" && Number.isFinite(pack.worst_store) ? pack.worst_store : undefined;
    const rWorst = r.worst_store_profit !== undefined ? r.worst_store_profit : ws.rival_row1;
    const sWorst = s.worst_store_profit !== undefined ? s.worst_store_profit : (ws.synapse !== undefined ? ws.synapse : wsNum);
    const minIdx = (a) => (Array.isArray(a) && a.length ? a.indexOf(Math.min(...a.map(Number))) : -1);
    const wsStore = ws.store || (minIdx(s.store_profits) >= 0 ? `S${minIdx(s.store_profits)}` : (minIdx(r.store_profits) >= 0 ? `S${minIdx(r.store_profits)}` : ""));
    const rPd = perDay(r), sPd = perDay(s);
    const dPd = dObj && dObj.net_profit_per_day !== undefined ? Number(dObj.net_profit_per_day) : (dNum !== undefined ? dNum / hDays : sPd - rPd);
    const dTot = dNum !== undefined ? dNum : Number(s.net_profit || 0) - Number(r.net_profit || 0);
    const rows = [
      ["Net Profit (₹/day)", fmtInr(rPd), fmtInr(sPd), fmtSignedInr(dPd), false, `Total R1=${fmtInr(r.net_profit)} vs SYNAPSE=${fmtInr(s.net_profit)} (Δ ${fmtSignedInr(dTot)})`],
      ["Fill %", fmtPctVal(r.fill_rate, true), fmtPctVal(s.fill_rate, true), fmtSignedDelta(dVal("fill_rate"), "pp", isRat("fill_rate")), false, ""],
      ["Lost-Basket %", fmtPctVal(r.lost_basket_rate, true), fmtPctVal(s.lost_basket_rate, true), fmtSignedDelta(dVal("lost_basket_rate"), "pp", isRat("lost_basket_rate")), false, ""],
      ["Spoilage %", fmtPctVal(r.spoilage_pct, true), fmtPctVal(s.spoilage_pct, true), fmtSignedDelta(dVal("spoilage_pct"), "pp", isRat("spoilage_pct")), false, ""],
      ["Picker Walk-Min", isFin(r.picker_walk_minutes) ? Number(r.picker_walk_minutes).toFixed(1) : "—", isFin(s.picker_walk_minutes) ? Number(s.picker_walk_minutes).toFixed(1) : "—", fmtSignedDelta(dVal("picker_walk_minutes"), "", false), false, ""],
      ["Worst Store Profit", fmtInr(rWorst), fmtInr(sWorst), isFin(rWorst) && isFin(sWorst) ? fmtSignedInr(Number(sWorst) - Number(rWorst)) : "—", true, wsStore ? `Store: ${wsStore}` : ""],
    ];
    const tbody = $("ds-tbody");
    tbody.replaceChildren();
    rows.forEach(([label, rv, sv, dv, isWorst, tip]) => {
      const tr = el("tr", null, isWorst ? "ds-row-worst" : "");
      if (tip) tr.title = tip;
      tr.appendChild(el("td", label));
      tr.appendChild(el("td", rv, "mono"));
      tr.appendChild(el("td", sv, "mono"));
      tr.appendChild(el("td", dv, "mono"));
      tbody.appendChild(tr);
    });
  };
  const runSandbox = async () => {
    const st = dsReadState();
    showError("");
    setStatus("Simulating...", "pill-info");
    try {
      const resp = await fetch("/api/darkstore/run", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(st),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || resp.statusText);
      if (dsLastState && JSON.stringify(dsLastState) !== JSON.stringify(st)) dsPrevState = dsLastState;
      dsLastState = st;
      dsHasRun = true;
      renderSandbox(data);
      setStatus("Ready", "pill-info");
    } catch (err) {
      setStatus("Error", "pill-warn");
      showError(err.message || "Sandbox run failed.");
    }
  };
  const loadDarkstorePresets = async () => {
    try {
      const resp = await fetch("/api/darkstore/presets");
      if (!resp.ok) return;
      const data = await resp.json();
      const sel = $("ds-preset");
      sel.replaceChildren();
      (data.presets || []).forEach((name) => {
        const opt = document.createElement("option");
        opt.value = name;
        opt.textContent = DS_LABELS[name] || name;
        sel.appendChild(opt);
      });
      dsLastState = dsReadState();
    } catch (_err) { /* Leave selector empty until backend engine is mounted. */ }
  };

  const setStatus = (text, cls) => {
    const el = $("status-pill");
    el.textContent = text;
    el.className = `pill ${cls}`;
  };

  const showError = (msg) => {
    const el = $("error-banner");
    el.textContent = msg;
    el.classList.toggle("hidden", !msg);
  };

  const showToast = (msg) => {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    window.setTimeout(() => el.classList.add("hidden"), 4000);
  };

  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (cls) node.className = cls;
    return node;
  };

  const renderOverrides = (data) => {
    overrideCount = Number(data.total_overrides || 0);
    latestPhantomCounts = data.latest_phantom_counts || {};
    $("kpi-override-count").textContent = String(overrideCount);
    $("overrides-drawer-count").textContent = String(overrideCount);
    const tbody = $("overrides-tbody");
    tbody.replaceChildren();
    const rows = data.overrides || [];
    if (!rows.length) {
      const tr = el("tr");
      const td = el("td", "No overrides logged yet.", "muted");
      td.colSpan = 6;
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }
    rows.forEach((r) => {
      const tr = el("tr");
      const ts = String(r.timestamp_utc || "").slice(0, 19).replace("T", " ");
      const prev = r.previous_value === "" ? "—" : r.previous_value;
      tr.appendChild(el("td", ts, "mono"));
      tr.appendChild(el("td", r.kind, "mono"));
      tr.appendChild(el("td", r.sku, "mono sku-cell"));
      tr.appendChild(el("td", r.store));
      tr.appendChild(el("td", `${prev} → ${r.new_value}`, "mono"));
      tr.appendChild(el("td", r.note));
      tbody.appendChild(tr);
    });
  };

  const loadOverrides = async () => {
    try {
      const resp = await fetch("/api/overrides");
      if (!resp.ok) return;
      renderOverrides(await resp.json());
    } catch (_err) {
      // Non-fatal: audit summary also syncs total_overrides.
    }
  };

  const postOverride = async (payload) => {
    const resp = await fetch("/api/override", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      throw new Error(err.detail || "Override failed");
    }
    const data = await resp.json();
    overrideCount = data.total_overrides;
    $("kpi-override-count").textContent = String(overrideCount);
    $("overrides-drawer-count").textContent = String(overrideCount);
    return data;
  };

  const renderPhantom = (rows, totalRisk) => {
    $("kpi-phantom-count").textContent = String(rows.length);
    $("kpi-phantom-risk").textContent = fmtMoney(totalRisk);
    const tbody = $("phantom-tbody");
    tbody.replaceChildren();
    if (!rows.length) {
      const tr = el("tr");
      const td = el("td", "No phantom-stock anomalies flagged for this export.");
      td.colSpan = 8;
      td.className = "muted";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }
    rows.forEach((row) => {
      const tr = el("tr");
      const skuTd = el("td", null, "mono sku-cell");
      skuTd.appendChild(el("span", row.sku));
      const saved = latestPhantomCounts[`${row.sku}::${row.store}`];
      if (saved) skuTd.appendChild(el("span", `COUNTED: ${fmtQty(saved.value)}`, "pill pill-ok badge-inline"));
      tr.appendChild(skuTd);
      tr.appendChild(el("td", row.store));
      tr.appendChild(el("td", Number(row.on_hand).toFixed(0)));
      tr.appendChild(el("td", `${row.zero_streak_days}d`));
      tr.appendChild(el("td", fmtProb(row.survival_prob), "mono"));
      tr.appendChild(el("td", fmtMoney(row.dollars_at_risk_per_day), "mono"));
      tr.appendChild(el("td", row.reason));
      const tdEdit = el("td");
      const box = el("div", null, "inline-edit");
      const inp = document.createElement("input");
      inp.type = "number";
      inp.min = "0";
      inp.step = "1";
      inp.placeholder = "Qty";
      inp.setAttribute("aria-label", `Counted stock for ${row.sku}`);
      const btn = el("button", "Save", "btn btn-secondary btn-xs");
      btn.type = "button";
      btn.addEventListener("click", async () => {
        const val = Number(inp.value);
        if (!Number.isFinite(val) || val < 0 || inp.value === "") {
          showError("Enter a non-negative physical count before saving.");
          return;
        }
        try {
          showError("");
          await postOverride({
            kind: "phantom_count",
            sku: row.sku,
            store: row.store,
            previous_value: Number(row.on_hand),
            value: val,
            note: "Inline shelf count correction",
          });
          showToast(`Logged physical count for ${row.sku}: ${fmtQty(val)} units — order card updated.`);
          await loadOverrides();
          await runAudit();
        } catch (err) {
          showError(err.message);
        }
      });
      box.append(inp, btn);
      tdEdit.appendChild(box);
      tr.appendChild(tdEdit);
      tbody.appendChild(tr);
    });
  };

  const renderChart = (base, ca) => {
    const svg = $("diff-chart");
    svg.replaceChildren();
    const ns = "http://www.w3.org/2000/svg";
    const mk = (tag, attrs) => {
      const n = document.createElementNS(ns, tag);
      Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, String(v)));
      return n;
    };
    const vals = [base.waste_dollars || 0, base.lost_sales_dollars || 0, ca.waste_dollars || 0, ca.lost_sales_dollars || 0];
    const maxV = Math.max(10, ...vals);
    const title = mk("text", { x: 64, y: 18, "font-size": 12, "font-weight": 600, fill: "#14202b" });
    title.textContent = "Rule vs. FIFO Engine Cost Breakdown ($)";
    svg.appendChild(title);
    [0, 0.5, 1].forEach((frac) => {
      const y = Math.round(154 - frac * 112);
      svg.appendChild(mk("line", { x1: 64, y1: y, x2: 616, y2: y, stroke: frac === 0 ? "#cbd5e1" : "#e2e8f0", "stroke-dasharray": frac === 0 ? "" : "4 4" }));
      const yt = mk("text", { x: 56, y: y + 4, "text-anchor": "end", "font-size": 10, fill: "#5a6b7b" });
      yt.textContent = fmtMoney(maxV * frac).replace(".00", "");
      svg.appendChild(yt);
    });
    const bars = [
      { label: "Rule Waste", val: vals[0], color: "#d97706", x: 96 },
      { label: "Rule Lost", val: vals[1], color: "#dc2626", x: 210 },
      { label: "Engine Waste", val: vals[2], color: "#0d9488", x: 368 },
      { label: "Engine Lost", val: vals[3], color: "#0369a1", x: 482 },
    ];
    bars.forEach((b) => {
      const h = Math.round((b.val / maxV) * 112);
      const y = 154 - h;
      svg.appendChild(mk("rect", { x: b.x, y, width: 84, height: h, rx: 4, fill: b.color }));
      const vt = mk("text", { x: b.x + 42, y: y - 5, "text-anchor": "middle", "font-size": 11, fill: "#14202b" });
      vt.textContent = fmtMoney(b.val);
      svg.appendChild(vt);
      const lt = mk("text", { x: b.x + 42, y: 174, "text-anchor": "middle", "font-size": 11, fill: "#5a6b7b" });
      lt.textContent = b.label;
      svg.appendChild(lt);
    });
  };

  const renderShadow = (diff) => {
    const base = diff.baseline || {};
    const ca = diff.cost_aware || {};
    const sav = diff.savings || {};
    const isAuto = diff.tau_mode === "auto_sku";
    const avgTau = Number(diff.avg_sku_tau ?? diff.tau ?? 0.5).toFixed(2);
    $("ca-heading").textContent = isAuto
      ? `FIFO Cost-Aware Engine (Auto SKU avg τ=${avgTau})`
      : `FIFO Cost-Aware Engine (τ=${Number(diff.tau || 0.5).toFixed(2)})`;
    $("tau-readout").textContent = isAuto
      ? `Auto (SKU margin/cost; avg ${avgTau})`
      : Number(diff.tau || 0.5).toFixed(2);
    if (isAuto) $("tau-slider").value = avgTau;
    $("base-total").textContent = fmtMoney(base.total_cost);
    $("base-waste").textContent = fmtMoney(base.waste_dollars);
    $("base-lost").textContent = fmtMoney(base.lost_sales_dollars);
    $("ca-total").textContent = fmtMoney(ca.total_cost);
    $("ca-waste").textContent = fmtMoney(ca.waste_dollars);
    $("ca-lost").textContent = fmtMoney(ca.lost_sales_dollars);
    $("savings-total").textContent = fmtSignedMoney(sav.total_dollars);
    $("savings-ci").textContent = `${fmtSignedMoney(sav.ci95_low)} .. ${fmtSignedMoney(sav.ci95_high)}`;
    const dEval = Number(diff.days_evaluated || 0);
    $("days-eval").textContent = dEval === 89 ? "89 (day 1 warms up)" : String(dEval);
    $("low-sample-note").classList.toggle("hidden", !diff.low_sample_warning);
    renderChart(base, ca);
  };

  const recalcOrderTotal = () => {
    let total = 0;
    currentOrderCard.forEach((row) => {
      const key = `${row.sku}::${row.store}`;
      const qty = editedOrders.has(key) ? editedOrders.get(key).value : row.recommended_qty;
      total += qty * Number(row.est_unit_cost || 0);
    });
    $("order-total").textContent = fmtMoney(total);
  };

  const renderOrderCard = (rows, summary) => {
    currentOrderCard = rows;
    editedOrders = new Map();
    const missingOh = Boolean(summary && summary.missing_on_hand);
    $("order-missing-oh-banner").classList.toggle("hidden", !missingOh);
    const flagged = rows.filter((r) => r.phantom_flagged && !r.applied_override);
    const phBanner = $("order-phantom-banner");
    if (flagged.length) {
      phBanner.textContent = `${flagged.length} SKU(s) flagged as possible phantom stock — count the shelf before ordering (book on_hand may be wrong).`;
      phBanner.classList.remove("hidden");
    } else {
      phBanner.classList.add("hidden");
    }
    const tbody = $("order-tbody");
    tbody.replaceChildren();
    rows.forEach((row) => {
      const tr = el("tr", null, row.phantom_flagged && !row.applied_override ? "row-phantom" : "");
      const skuTd = el("td", null, "mono sku-cell");
      skuTd.appendChild(el("span", row.sku));
      if (row.applied_override) {
        const ov = row.applied_override;
        skuTd.appendChild(el("span", `COUNTED: ${fmtQty(ov.counted_on_hand)} (was ${fmtQty(ov.book_on_hand)})`, "pill pill-ok badge-inline"));
      } else if (row.phantom_flagged) {
        skuTd.appendChild(el("span", "PHANTOM", "pill pill-warn badge-inline"));
      }
      tr.appendChild(skuTd);
      tr.appendChild(el("td", row.store));
      tr.appendChild(el("td", Number(row.on_hand).toFixed(0)));
      const avgTxt = row.expected_rate_per_day != null
        ? `${Number(row.avg_daily_sales).toFixed(1)} (pre-streak ${Number(row.expected_rate_per_day).toFixed(1)})`
        : Number(row.avg_daily_sales).toFixed(1);
      tr.appendChild(el("td", avgTxt));
      tr.appendChild(el("td", String(row.baseline_qty)));
      const tdQty = el("td");
      const inp = document.createElement("input");
      inp.type = "number";
      inp.min = "0";
      inp.step = "1";
      inp.value = String(row.recommended_qty);
      inp.style.width = "68px";
      const costTd = el("td", fmtMoney(row.est_order_dollars), "mono");
      inp.addEventListener("input", () => {
        const q = Math.max(0, Math.round(Number(inp.value) || 0));
        const key = `${row.sku}::${row.store}`;
        if (q === Number(row.recommended_qty)) editedOrders.delete(key);
        else editedOrders.set(key, { sku: row.sku, store: row.store, previous_value: Number(row.recommended_qty), value: q });
        costTd.textContent = fmtMoney(q * Number(row.est_unit_cost || 0));
        recalcOrderTotal();
      });
      tdQty.appendChild(inp);
      tr.appendChild(tdQty);
      tr.appendChild(el("td", String(row.case_pack)));
      tr.appendChild(costTd);
      tr.appendChild(el("td", row.why_differs));
      tbody.appendChild(tr);
    });
    recalcOrderTotal();
  };

  const runAudit = async () => {
    if (auditAbort) auditAbort.abort();
    const ctrl = new AbortController();
    auditAbort = ctrl;
    showError("");
    setStatus("Auditing...", "pill-info");
    $("shadow-content").classList.add("is-loading");
    $("ca-heading").textContent = "Updating cost-aware audit...";
    const fd = new FormData();
    const fileInput = $("csv-file");
    if (fileInput.files && fileInput.files.length > 0) fd.append("file", fileInput.files[0]);
    else fd.append("sample_name", $("sample-select").value);
    fd.append("tau", tauMode === "auto" ? "auto" : $("tau-slider").value);
    fd.append("lead_time_days", $("lead-time").value || "1");
    const mapRaw = $("column-map").value.trim();
    if (mapRaw) fd.append("column_map", mapRaw);
    try {
      const resp = await fetch("/api/audit", { method: "POST", body: fd, signal: ctrl.signal });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || resp.statusText);
      $("meta-banner").classList.remove("hidden");
      $("schema-badge").textContent = `Schema: ${data.schema_detected}`;
      $("synthetic-badge").classList.toggle("hidden", !data.summary.is_synthetic_sample);
      $("summary-text").textContent = `${data.summary.rows} rows · ${data.summary.skus} SKUs · ${data.summary.date_min} → ${data.summary.date_max}`;
      const wlist = $("warning-list");
      wlist.replaceChildren();
      (data.warnings || []).forEach((w) => wlist.appendChild(el("li", w)));
      if (data.summary && data.summary.total_overrides !== undefined) {
        overrideCount = Number(data.summary.total_overrides);
        $("kpi-override-count").textContent = String(overrideCount);
        $("overrides-drawer-count").textContent = String(overrideCount);
      }
      renderPhantom(data.phantom_top10 || [], data.summary.phantom_dollars_at_risk_per_day);
      renderShadow(data.shadow_diff || {});
      renderOrderCard(data.order_card || [], data.summary || {});
      setStatus("Ready", "pill-info");
    } catch (err) {
      if (err && err.name === "AbortError") return;
      setStatus("Error", "pill-warn");
      showError(err.message || "Audit failed.");
    } finally {
      if (auditAbort === ctrl) $("shadow-content").classList.remove("is-loading");
    }
  };

  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  $("run-btn").addEventListener("click", runAudit);
  $("sample-select").addEventListener("change", () => {
    $("csv-file").value = "";
    runAudit();
  });
  $("csv-file").addEventListener("change", runAudit);
  $("tau-slider").addEventListener("input", () => {
    tauMode = "manual";
    $("tau-readout").textContent = `${Number($("tau-slider").value).toFixed(2)} (manual)`;
    $("ca-heading").textContent = "Updating cost-aware audit...";
    $("shadow-content").classList.add("is-loading");
    window.clearTimeout(sliderTimer);
    sliderTimer = window.setTimeout(runAudit, 150);
  });
  $("tau-auto-btn").addEventListener("click", () => {
    tauMode = "auto";
    $("tau-readout").textContent = "Auto (SKU margin/cost)";
    runAudit();
  });
  $("download-csv-btn").addEventListener("click", () => {
    window.location.href = "/api/order-card.csv";
  });
  $("save-orders-btn").addEventListener("click", async () => {
    if (!editedOrders.size) {
      showToast("No quantity edits to save.");
      return;
    }
    try {
      showError("");
      for (const item of editedOrders.values()) {
        await postOverride({ kind: "order_qty", ...item, note: "Order card edit" });
      }
      showToast(`Saved ${editedOrders.size} order override(s).`);
      editedOrders.clear();
      await loadOverrides();
    } catch (err) {
      showError(err.message);
    }
  });
  $("ds-run-btn").addEventListener("click", runSandbox);
  $("ds-reset-btn").addEventListener("click", () => {
    const cur = dsReadState();
    const target = dsPrevState && JSON.stringify(dsPrevState) !== JSON.stringify(cur) ? dsPrevState : dsDefaultState();
    const label = target === dsPrevState ? "Restored previous toggle state." : "Reset sandbox to default toggles.";
    dsPrevState = cur;
    dsApplyState(target);
    showToast(label);
    if (dsHasRun) runSandbox();
  });
  $("ds-proof-btn").addEventListener("click", () => {
    window.location.href = "/api/darkstore/proof-pack.json";
  });

  loadOverrides();
  loadDarkstorePresets();
  fetch("/api/samples")
    .then((r) => r.json())
    .then((data) => {
      const sel = $("sample-select");
      (data.samples || []).forEach((s) => {
        const opt = document.createElement("option");
        opt.value = s.name;
        opt.textContent = `${s.name} (synthetic)`;
        sel.appendChild(opt);
      });
      if (sel.options.length > 0) runAudit();
    })
    .catch((err) => showError(`Failed to load samples: ${err.message}`));
})();
