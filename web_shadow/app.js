"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const fmtMoney = (v) => `$${Number(v || 0).toFixed(2)}`;
  let currentOrderCard = [];
  let editedOrders = new Map();
  let overrideCount = 0;
  let sliderTimer = null;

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
      tr.appendChild(el("td", row.sku, "mono"));
      tr.appendChild(el("td", row.store));
      tr.appendChild(el("td", Number(row.on_hand).toFixed(0)));
      tr.appendChild(el("td", `${row.zero_streak_days}d`));
      tr.appendChild(el("td", Number(row.survival_prob).toFixed(4), "mono"));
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
          showToast(`Logged physical count for ${row.sku}: ${val} units.`);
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
    const maxV = Math.max(1, ...vals);
    const bars = [
      { label: "Rule Waste", val: vals[0], color: "#d97706", x: 55 },
      { label: "Rule Lost", val: vals[1], color: "#dc2626", x: 165 },
      { label: "Engine Waste", val: vals[2], color: "#0d9488", x: 355 },
      { label: "Engine Lost", val: vals[3], color: "#0369a1", x: 465 },
    ];
    svg.appendChild(mk("line", { x1: 30, y1: 126, x2: 610, y2: 126, stroke: "#cbd5e1" }));
    bars.forEach((b) => {
      const h = Math.round((b.val / maxV) * 96);
      const y = 126 - h;
      svg.appendChild(mk("rect", { x: b.x, y, width: 76, height: h, rx: 4, fill: b.color }));
      const vt = mk("text", { x: b.x + 38, y: y - 5, "text-anchor": "middle", "font-size": 11, fill: "#14202b" });
      vt.textContent = fmtMoney(b.val);
      svg.appendChild(vt);
      const lt = mk("text", { x: b.x + 38, y: 145, "text-anchor": "middle", "font-size": 11, fill: "#5a6b7b" });
      lt.textContent = b.label;
      svg.appendChild(lt);
    });
  };

  const renderShadow = (diff) => {
    const base = diff.baseline || {};
    const ca = diff.cost_aware || {};
    const sav = diff.savings || {};
    $("card-tau").textContent = Number(diff.tau || 0.5).toFixed(2);
    $("base-total").textContent = fmtMoney(base.total_cost);
    $("base-waste").textContent = fmtMoney(base.waste_dollars);
    $("base-lost").textContent = fmtMoney(base.lost_sales_dollars);
    $("ca-total").textContent = fmtMoney(ca.total_cost);
    $("ca-waste").textContent = fmtMoney(ca.waste_dollars);
    $("ca-lost").textContent = fmtMoney(ca.lost_sales_dollars);
    $("savings-total").textContent = fmtMoney(sav.total_dollars);
    $("savings-ci").textContent = `${fmtMoney(sav.ci95_low)} .. ${fmtMoney(sav.ci95_high)}`;
    $("days-eval").textContent = String(diff.days_evaluated || 0);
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

  const renderOrderCard = (rows) => {
    currentOrderCard = rows;
    editedOrders = new Map();
    const tbody = $("order-tbody");
    tbody.replaceChildren();
    rows.forEach((row) => {
      const tr = el("tr");
      tr.appendChild(el("td", row.sku, "mono"));
      tr.appendChild(el("td", row.store));
      tr.appendChild(el("td", Number(row.on_hand).toFixed(0)));
      tr.appendChild(el("td", Number(row.avg_daily_sales).toFixed(1)));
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
    showError("");
    setStatus("Auditing...", "pill-info");
    const fd = new FormData();
    const fileInput = $("csv-file");
    if (fileInput.files && fileInput.files.length > 0) fd.append("file", fileInput.files[0]);
    else fd.append("sample_name", $("sample-select").value);
    fd.append("tau", $("tau-slider").value);
    fd.append("lead_time_days", $("lead-time").value || "1");
    const mapRaw = $("column-map").value.trim();
    if (mapRaw) fd.append("column_map", mapRaw);
    try {
      const resp = await fetch("/api/audit", { method: "POST", body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || resp.statusText);
      $("meta-banner").classList.remove("hidden");
      $("schema-badge").textContent = `Schema: ${data.schema_detected}`;
      $("synthetic-badge").classList.toggle("hidden", !data.summary.is_synthetic_sample);
      $("summary-text").textContent = `${data.summary.rows} rows · ${data.summary.skus} SKUs · ${data.summary.date_min} → ${data.summary.date_max}`;
      const wlist = $("warning-list");
      wlist.replaceChildren();
      (data.warnings || []).forEach((w) => wlist.appendChild(el("li", w)));
      renderPhantom(data.phantom_top10 || [], data.summary.phantom_dollars_at_risk_per_day);
      renderShadow(data.shadow_diff || {});
      renderOrderCard(data.order_card || []);
      setStatus("Ready", "pill-info");
    } catch (err) {
      setStatus("Error", "pill-warn");
      showError(err.message || "Audit failed.");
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
    $("tau-readout").textContent = Number($("tau-slider").value).toFixed(2);
    window.clearTimeout(sliderTimer);
    sliderTimer = window.setTimeout(runAudit, 150);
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
    } catch (err) {
      showError(err.message);
    }
  });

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
