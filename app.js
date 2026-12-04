/* Tennessee Census profile over time: renders sections, SVG line/bar charts and a county map.
   Data comes from data.js (window.TN_DATA), built by scripts/build_counties.py. */
(function () {
  "use strict";
  const D = window.TN_DATA;
  const STATE = D.state, COUNTIES = D.counties, STATE5 = D.state5;
  const SLOTS = ["--s1", "--s2", "--s3", "--s4", "--s5"];
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const $ = (s, el = document) => el.querySelector(s);
  const h = (tag, attrs = {}, html = "") => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (html) e.innerHTML = html;
    return e;
  };
  const SVGNS = "http://www.w3.org/2000/svg";
  const s = (tag, attrs = {}) => {
    const e = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    return e;
  };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // ------------------------------------------------------------------ formatting
  function fmt(v, unit, short) {
    if (v == null || isNaN(v)) return "–";
    const a = Math.abs(v);
    const compact = (x) => (a >= 1e9 ? (x / 1e9).toFixed(a >= 1e10 ? 0 : 1) + "B" : a >= 1e6 ? (x / 1e6).toFixed(a >= 1e7 ? 1 : 2).replace(/\.?0+$/, "") + "M" : a >= 1e4 ? Math.round(x / 1e3) + "K" : a >= 1e3 ? (x / 1e3).toFixed(1).replace(/\.0$/, "") + "K" : String(Math.round(x)));
    switch (unit) {
      case "usd": return (v < 0 ? "-$" : "$") + (short ? compact(a) : Math.round(a).toLocaleString("en-US"));
      case "pct": return v.toFixed(short ? 0 : 1) + "%";
      case "count": return short ? compact(v) : Math.round(v).toLocaleString("en-US");
      case "min": return v.toFixed(1) + (short ? "" : " min");
      case "years": return v.toFixed(1);
      default: return short ? String(+v.toFixed(2)) : v.toFixed(2);
    }
  }
  function niceTicks(lo, hi, n = 5) {
    const span = hi - lo || Math.abs(hi) || 1;
    const step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((x) => span / x <= n) || 10 * mag;
    const t0 = Math.floor(lo / step) * step, t1 = Math.ceil(hi / step) * step;
    const out = [];
    for (let t = t0; t <= t1 + step / 2; t += step) out.push(+t.toFixed(10));
    return out;
  }

  // ------------------------------------------------------------------ selection state
  let current = null; // null = Tennessee; otherwise county GEOID
  let pinned = null;
  const geoName = (g) => (g ? COUNTIES[g].name : "Tennessee");

  // ------------------------------------------------------------------ series resolution
  // Returns {series:[{name,color,style,points,source}], primary, compare, notice}
  function resolve(chart) {
    const out = { series: [], notice: null };
    if (!current) {
      const groups = [];
      const keyOf = (se) => (chart.kind === "line" || chart.kind === "bar" ? se.geo : se.group || se.name.replace(/\s*\(.*\)$/, ""));
      const seen = {};
      chart.series.forEach((se) => {
        const k = keyOf(se);
        if (!groups.includes(k)) groups.push(k);
        const slot = groups.indexOf(k);
        const nLine = (seen[k] = (seen[k] || 0) + (se.style === "line" ? 1 : 0));
        let style = se.style;
        if (style === "line" && nLine > 1) style = "dash";
        out.series.push({ name: se.name, color: css(SLOTS[slot % SLOTS.length]), style, points: se.points, source: se.source, role: se.geo === "us" ? "cmp" : "main" });
      });
    } else {
      const cty = COUNTIES[current].charts[chart.id];
      if (!cty) {
        out.notice = `Not published for ${geoName(current)}; showing Tennessee.`;
        const saved = current; current = null;
        const st = resolve(chart); current = saved;
        st.notice = out.notice;
        return st;
      }
      const cname = geoName(current);
      const multi = chart.kind === "multi";
      cty.forEach((se) => {
        const slot = multi ? +(se.role || "g1").replace("g", "") - 1 : 0;
        const nm = multi ? se.name : `${cname} (${se.name})`;
        out.series.push({ name: nm, color: css(SLOTS[slot]), style: se.style, points: se.points, source: se.source, role: "main" });
      });
      if (!multi && chart.unit !== "count" && STATE5[chart.id]) {
        let nLine = 0;
        STATE5[chart.id].forEach((se) => {
          if (se.style === "line") nLine++;
          out.series.push({ name: `Tennessee (${se.name})`, color: css(SLOTS[1]), style: se.style === "line" && nLine > 1 ? "dash" : se.style, points: se.points, source: se.source, role: "cmp" });
        });
      }
      if (["pop", "popchg", "estab", "cbpemp", "payroll", "avgpay"].includes(chart.id)) out.compareNote = true;
    }
    const latest = (role) => {
      const c = out.series.filter((x) => x.role === role && x.points.length);
      if (!c.length) return null;
      c.sort((a, b) => b.points[b.points.length - 1][0] - a.points[a.points.length - 1][0]);
      const se = c[0], p = se.points[se.points.length - 1];
      return { year: p[0], value: p[1], series: se };
    };
    out.primary = latest("main");
    out.compare = latest("cmp");
    return out;
  }

  // ------------------------------------------------------------------ chart drawing
  function drawChart(container, chart, R) {
    container.innerHTML = "";
    const W = Math.max(280, container.clientWidth || 600), H = 230;
    const m = { l: 58, r: 14, t: 10, b: 26 };
    const all = R.series.flatMap((se) => se.points);
    if (!all.length) { container.textContent = "No data."; return; }
    const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
    let x0 = Math.min(...xs), x1 = Math.max(...xs);
    if (x0 === x1) { x0 -= 1; x1 += 1; }
    let y0 = Math.min(...ys), y1 = Math.max(...ys);
    if (chart.kind === "bar" || (y0 > 0 && y0 < 0.45 * y1)) y0 = Math.min(0, y0);
    const pad = (y1 - y0) * 0.08 || 1;
    if (y0 !== 0) y0 -= pad;
    y1 += pad;
    const ticks = niceTicks(y0, y1, 4).filter((t) => t >= y0 - 1e-9 && t <= y1 + 1e-9);
    y0 = Math.min(y0, ticks[0]); y1 = Math.max(y1, ticks[ticks.length - 1]);
    const bw = chart.kind === "bar" ? (W - m.l - m.r) / (x1 - x0 + 1) : 0;
    const X = (x) => m.l + bw / 2 + ((x - x0) / (x1 - x0)) * (W - m.l - m.r - bw);
    const Y = (y) => m.t + (1 - (y - y0) / (y1 - y0)) * (H - m.t - m.b);
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": chart.title });
    const ax = s("g", { class: "axis" });
    ticks.forEach((t) => {
      ax.appendChild(s("line", { x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }));
      const tx = s("text", { x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" });
      tx.textContent = fmt(t, chart.unit, true);
      ax.appendChild(tx);
    });
    const span = x1 - x0, step = span > 40 ? 10 : span > 16 ? 5 : span > 8 ? 2 : 1;
    for (let yr = Math.ceil(x0 / step) * step; yr <= x1; yr += step) {
      const tx = s("text", { x: X(yr), y: H - 6, "text-anchor": "middle" });
      tx.textContent = yr;
      ax.appendChild(tx);
    }
    svg.appendChild(ax);
    if (y0 < 0 && y1 > 0) svg.appendChild(s("line", { class: "baseline", x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0) }));

    const surface = css("--surface-1");
    R.series.forEach((se) => {
      const pts = se.points;
      if (chart.kind === "bar") {
        pts.forEach(([x, y]) => {
          const top = Math.min(Y(y), Y(0)), hh = Math.abs(Y(y) - Y(0));
          svg.appendChild(s("rect", { x: X(x) - bw / 2 + 1, y: top, width: Math.max(1, bw - 2), height: Math.max(0.5, hh), rx: Math.min(3, bw / 4), fill: y < 0 ? css("--s2") : se.color }));
        });
        return;
      }
      if (se.style !== "dot" && pts.length > 1) {
        // annual series: break the line across multi-year gaps (e.g. no 1990s estimates); bridge single missing years (ACS 2020)
        const breakGaps = pts.length > 5;
        let d = "";
        pts.forEach(([x, y], i) => {
          const gap = breakGaps && i > 0 && x - pts[i - 1][0] > 3;
          d += (i === 0 || gap ? "M" : "L") + X(x).toFixed(1) + "," + Y(y).toFixed(1);
        });
        svg.appendChild(s("path", { d, fill: "none", stroke: se.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round", "stroke-dasharray": se.style === "dash" ? "5 4" : "none" }));
      }
      if (se.style === "dot" || se.style === "dotline" || pts.length === 1) {
        pts.forEach(([x, y]) => svg.appendChild(s("circle", { cx: X(x), cy: Y(y), r: 4.5, fill: se.color, stroke: surface, "stroke-width": 2 })));
      }
    });

    // hover layer
    const years = [...new Set(xs)].sort((a, b) => a - b);
    const cross = s("line", { class: "crosshair", y1: m.t, y2: H - m.b, visibility: "hidden" });
    const marks = s("g");
    svg.appendChild(cross);
    svg.appendChild(marks);
    const hit = s("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: H, fill: "transparent" });
    svg.appendChild(hit);
    const tt = $("#tooltip");
    hit.addEventListener("mousemove", (ev) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.clientX - r.left) / r.width) * W;
      let best = years[0];
      years.forEach((y) => { if (Math.abs(X(y) - px) < Math.abs(X(best) - px)) best = y; });
      cross.setAttribute("x1", X(best)); cross.setAttribute("x2", X(best));
      cross.setAttribute("visibility", "visible");
      marks.innerHTML = "";
      let rows = "";
      R.series.forEach((se) => {
        const p = se.points.find((q) => q[0] === best);
        if (!p) return;
        if (chart.kind !== "bar") marks.appendChild(s("circle", { cx: X(best), cy: Y(p[1]), r: 4, fill: se.color, stroke: surface, "stroke-width": 2 }));
        rows += `<div class="tt-row"><span><i style="background:${se.color}"></i>${esc(se.name)}</span><b>${fmt(p[1], chart.unit)}</b></div>`;
      });
      tt.innerHTML = `<div class="tt-head">${best}</div>${rows}`;
      tt.hidden = false;
      const tw = tt.offsetWidth;
      tt.style.left = Math.min(window.innerWidth - tw - 10, ev.clientX + 14) + "px";
      tt.style.top = ev.clientY + 14 + "px";
    });
    hit.addEventListener("mouseleave", () => { tt.hidden = true; cross.setAttribute("visibility", "hidden"); marks.innerHTML = ""; });
    container.appendChild(svg);
  }

  function legendHTML(R, chart) {
    if (R.series.length < 2) return "";
    return R.series.map((se) => {
      const sw = se.style === "dot"
        ? `<circle cx="11" cy="5" r="4" fill="${se.color}"/>`
        : `<line x1="1" x2="21" y1="5" y2="5" stroke="${se.color}" stroke-width="2.5" stroke-linecap="round" ${se.style === "dash" ? 'stroke-dasharray="4 3"' : ""}/>` + (se.style === "dotline" ? `<circle cx="11" cy="5" r="3.5" fill="${se.color}"/>` : "");
      return `<span><svg viewBox="0 0 22 10">${sw}</svg>${esc(se.name)}</span>`;
    }).join("");
  }

  function tableHTML(R, chart) {
    const years = [...new Set(R.series.flatMap((se) => se.points.map((p) => p[0])))].sort((a, b) => b - a);
    const head = `<tr><th>Year</th>${R.series.map((se) => `<th>${esc(se.name)}</th>`).join("")}</tr>`;
    const body = years.map((y) => `<tr><td>${y}</td>${R.series.map((se) => { const p = se.points.find((q) => q[0] === y); return `<td>${p ? fmt(p[1], chart.unit) : ""}</td>`; }).join("")}</tr>`).join("");
    return `<div class="table-wrap"><table class="data">${head}${body}</table></div>`;
  }

  // ------------------------------------------------------------------ page build
  const ICONS = {
    people: '<circle cx="9" cy="8" r="3.2"/><circle cx="17" cy="9" r="2.6"/><path d="M3 20c0-3.6 2.7-6 6-6s6 2.4 6 6M14 19c.3-2.8 1.8-4.6 4-4.6 2.3 0 3.8 1.8 4 4.6"/>',
    income: '<rect x="3" y="7" width="18" height="12" rx="2"/><path d="M8 7V5h8v2M12 10v6M10 12h3.2a1.2 1.2 0 010 2.4H10"/>',
    education: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2.5 9 2.5 12 0v-5"/>',
    employment: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V5h6v3M3 13h18"/>',
    housing: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10M10 20v-6h4v6"/>',
    health: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8M8 12h8"/>',
    business: '<path d="M4 20V6l6-2v16M10 20V9l10 3v8M3 20h18M7 8v.01M7 11v.01M7 14v.01M14 14h3M14 17h3"/>',
    family: '<path d="M3 11l9-7 9 7"/><circle cx="9" cy="13" r="2"/><circle cx="15" cy="13" r="2"/><path d="M6 20c0-2 1.3-3.5 3-3.5s3 1.5 3 3.5M12 20c0-2 1.3-3.5 3-3.5s3 1.5 3 3.5"/>',
    race: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  };
  const icon = (k) => `<svg class="card-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${ICONS[k] || ICONS.people}</svg>`;
  const findChart = (id) => { for (const sec of STATE.sections) for (const c of sec.charts) if (c.id === id) return c; };

  function sparkSVG(R, chart) {
    const se = R.primary && R.primary.series;
    if (!se || se.points.length < 2) return "";
    const p = se.points, xs = p.map((q) => q[0]), ys = p.map((q) => q[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys) || 1;
    const X = (x) => ((x - x0) / (x1 - x0 || 1)) * 106 + 2, Y = (y) => 30 - ((y - y0) / (y1 - y0 || 1)) * 26;
    const d = p.map((q, i) => (i ? "L" : "M") + X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join("");
    return `<svg class="spark" viewBox="0 0 110 34" aria-hidden="true"><path d="${d}" fill="none" stroke="${se.color}" stroke-width="1.6"/><circle cx="${X(p[p.length - 1][0])}" cy="${Y(p[p.length - 1][1])}" r="2.5" fill="${se.color}"/><text x="2" y="34" font-size="8" fill="currentColor" opacity=".6">${x0}</text><text x="108" y="34" font-size="8" text-anchor="end" fill="currentColor" opacity=".6">${x1}</text></svg>`;
  }

  function buildSummary() {
    const el = $("#summary");
    el.innerHTML = "";
    STATE.sections.forEach((sec) => {
      const chart = findChart(sec.headline.chart);
      const R = resolve(chart);
      const p = R.primary;
      const a = h("a", { class: "card", href: "#" + sec.id });
      a.innerHTML = `${icon(sec.icon)}<div><div class="card-topic">${esc(sec.title)}</div><div class="card-label">${esc(sec.headline.label)}</div>
        <div class="card-value">${p ? fmt(p.value, chart.unit) : "–"}</div>
        <div class="card-src">${p ? `${p.year} | ${esc(shortSrc(p.series.source))}` : ""}</div></div>${sparkSVG(R, chart)}`;
      el.appendChild(a);
    });
  }
  function shortSrc(src) { return src.split(/[(:,]/)[0].trim(); }

  function buildTabs() {
    const nav = $("#tabs");
    STATE.sections.forEach((sec) => nav.appendChild(h("a", { href: "#" + sec.id, "data-id": sec.id }, esc(sec.title))));
    const obs = new IntersectionObserver((ents) => {
      ents.forEach((e) => {
        if (e.isIntersecting) nav.querySelectorAll("a").forEach((a) => a.classList.toggle("active", a.dataset.id === e.target.id));
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    STATE.sections.forEach((sec) => obs.observe(document.getElementById(sec.id)));
  }

  function buildSections() {
    const main = $("#sections");
    STATE.sections.forEach((sec) => {
      const el = h("section", { class: "section", id: sec.id });
      el.innerHTML = `<h2>${esc(sec.title)}</h2>`;
      sec.charts.forEach((c) => {
        const card = h("div", { class: "chart-card", id: "c-" + c.id });
        card.innerHTML = `<div class="chart-title">${esc(c.title)}</div><div class="chart-sub"></div>
          <div class="callouts"></div><div class="notice" hidden></div><div class="chart"></div><div class="legend"></div>
          <div class="chart-foot"><div><div class="src"></div><div class="chart-note"></div></div><button class="linkbtn" type="button">Show table</button></div><div class="tbl" hidden></div>`;
        const btn = $(".linkbtn", card);
        btn.addEventListener("click", () => {
          const t = $(".tbl", card);
          t.hidden = !t.hidden;
          btn.textContent = t.hidden ? "Show table" : "Hide table";
          if (!t.hidden) t.innerHTML = tableHTML(resolve(c), c);
        });
        el.appendChild(card);
      });
      main.appendChild(el);
    });
  }

  function renderCharts() {
    const name = geoName(current);
    STATE.sections.forEach((sec) => sec.charts.forEach((c) => {
      const card = document.getElementById("c-" + c.id);
      const R = resolve(c);
      $(".chart-sub", card).textContent = "in " + (R.notice ? "Tennessee" : name);
      const cl = [];
      if (R.primary) cl.push(`<div><div class="callout-val">${fmt(R.primary.value, c.unit)}</div><div class="callout-lbl">${esc(c.title.replace(/\s*\(.*?\)|,\s*\d{4}.*$/g, ""))} in ${esc(R.notice ? "Tennessee" : name)}, ${R.primary.year}</div></div>`);
      if (R.compare) cl.push(`<div><div class="callout-val">${fmt(R.compare.value, c.unit)}</div><div class="callout-lbl">${current && !R.notice ? "Tennessee" : "United States"}, ${R.compare.year}</div></div>`);
      $(".callouts", card).innerHTML = c.kind === "multi" ? "" : cl.join("");
      const nt = $(".notice", card);
      nt.hidden = !R.notice; nt.textContent = R.notice || "";
      drawChart($(".chart", card), c, R);
      $(".legend", card).innerHTML = legendHTML(R, c);
      const srcs = [...new Set(R.series.map((x) => x.source))];
      $(".src", card).textContent = "Source: " + srcs.join("; ");
      let note = c.note || "";
      if (current && !R.notice) {
        note = c.kind === "multi" ? `${name}. ` : "";
        if (c.kind !== "multi" && c.unit !== "count" && STATE5[c.id]) note += "County ACS values are 5-year estimates; Tennessee is shown with the same 5-year series for comparison. ";
        if (["mhi", "mfi", "pci", "pov"].includes(c.id)) note += "Census 2000 values describe 1999 income.";
      }
      $(".chart-note", card).textContent = note;
      const t = $(".tbl", card);
      if (!t.hidden) t.innerHTML = tableHTML(R, c);
    }));
  }

  function renderHeader() {
    const name = geoName(current);
    $("#geo-title").textContent = name;
    $("#geo-kind").textContent = current ? "County in Tennessee" : "State";
    document.title = `${name}: Census Profile Over Time`;
    $("#geo-blurb").textContent = current
      ? `${name}, Tennessee. County series use ACS 5-year estimates, decennial census counts, population estimates (1970–2025) and County Business Patterns (1986–2023). Measures not published for counties fall back to Tennessee.`
      : STATE.meta.blurb;
    const crumb = current
      ? `<a data-go="">United States / Tennessee</a> / ${esc(name)}`
      : "United States / Tennessee";
    $("#crumbs").innerHTML = crumb;
    $("#crumbs2").innerHTML = crumb;
    document.querySelectorAll("[data-go]").forEach((a) => a.addEventListener("click", () => { pinned = null; select(null); }));
    $("#reset").hidden = !current;
    $("#county-select").value = current || "";
  }

  let raf = 0;
  function select(g) {
    if (g === current) return;
    current = g || null;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => {
      renderHeader();
      buildSummary();
      renderCharts();
      paintMapState();
    });
  }

  // ------------------------------------------------------------------ map
  const SHADES = [
    { id: "pop", label: "Population (2025 estimate)", chart: "pop", unit: "count" },
    { id: "popgrowth", label: "Population change since 1970 (%)", unit: "pct" },
    { id: "mhi", label: "Median household income", chart: "mhi", unit: "usd" },
    { id: "pov", label: "Poverty rate", chart: "pov", unit: "pct" },
    { id: "ba", label: "Bachelor's degree or higher", chart: "ba", unit: "pct" },
    { id: "unins", label: "Without health coverage", chart: "unins", unit: "pct" },
    { id: "value", label: "Median home value", chart: "value", unit: "usd" },
    { id: "medage", label: "Median age", chart: "medage", unit: "years" },
  ];
  function shadeValue(g, sh) {
    const ch = COUNTIES[g].charts;
    if (sh.id === "popgrowth") {
      const pop = ch.pop && ch.pop[0].points, cen = ch.pop && ch.pop[1] && ch.pop[1].points;
      const base = cen && cen.find((p) => p[0] === 1970);
      return pop && base ? (pop[pop.length - 1][1] / base[1] - 1) * 100 : null;
    }
    const se = ch[sh.chart] && ch[sh.chart][0];
    return se && se.points.length ? se.points[se.points.length - 1][1] : null;
  }
  let mapPaths = {}, shade = SHADES[0], breaks = [];

  function buildMap() {
    const svg = $("#map");
    const feats = D.geo.features;
    const k = Math.cos((35.8 * Math.PI) / 180);
    let minx = 1e9, maxx = -1e9, miny = 1e9, maxy = -1e9;
    const rings = (geom) => (geom.type === "Polygon" ? [geom.coordinates] : geom.coordinates);
    feats.forEach((f) => rings(f.geometry).forEach((poly) => poly.forEach((ring) => ring.forEach(([x, y]) => {
      minx = Math.min(minx, x * k); maxx = Math.max(maxx, x * k); miny = Math.min(miny, y); maxy = Math.max(maxy, y);
    }))));
    const W = 1000, sc = W / (maxx - minx), H = (maxy - miny) * sc;
    svg.setAttribute("viewBox", `-4 -4 ${W + 8} ${H + 8}`);
    feats.forEach((f) => {
      let d = "";
      rings(f.geometry).forEach((poly) => poly.forEach((ring) => {
        ring.forEach(([x, y], i) => { d += (i ? "L" : "M") + ((x * k - minx) * sc).toFixed(1) + "," + ((maxy - y) * sc).toFixed(1); });
        d += "Z";
      }));
      const g = f.properties.GEOID;
      const p = s("path", { d, class: "county", "data-g": g, tabindex: "0", "aria-label": f.properties.NAME });
      p.addEventListener("mouseenter", (ev) => { select(g); mapTip(ev, g); });
      p.addEventListener("mousemove", (ev) => mapTip(ev, g));
      p.addEventListener("mouseleave", () => { $("#tooltip").hidden = true; });
      p.addEventListener("click", () => { pinned = pinned === g ? null : g; select(pinned || g); paintMapState(); });
      p.addEventListener("focus", () => select(g));
      p.addEventListener("keydown", (e) => { if (e.key === "Enter") { pinned = g; paintMapState(); } });
      mapPaths[g] = p;
      svg.appendChild(p);
    });
    svg.addEventListener("mouseleave", () => select(pinned));

    const sel = $("#shade");
    SHADES.forEach((x) => sel.appendChild(h("option", { value: x.id }, x.label)));
    sel.addEventListener("change", () => { shade = SHADES.find((x) => x.id === sel.value); paintShade(); });
    const cs = $("#county-select");
    Object.keys(COUNTIES).sort((a, b) => COUNTIES[a].name.localeCompare(COUNTIES[b].name))
      .forEach((g) => cs.appendChild(h("option", { value: g }, esc(COUNTIES[g].name))));
    cs.addEventListener("change", () => { pinned = cs.value || null; select(pinned); paintMapState(); });
    $("#reset").addEventListener("click", () => { pinned = null; select(null); paintMapState(); });
    paintShade();
  }

  function paintShade() {
    const vals = Object.keys(COUNTIES).map((g) => shadeValue(g, shade)).filter((v) => v != null).sort((a, b) => a - b);
    breaks = [0.2, 0.4, 0.6, 0.8].map((q) => vals[Math.floor(q * (vals.length - 1))]);
    const ramp = ["--seq1", "--seq2", "--seq3", "--seq4", "--seq5"].map(css);
    Object.entries(mapPaths).forEach(([g, p]) => {
      const v = shadeValue(g, shade);
      const i = v == null ? -1 : breaks.filter((b) => v > b).length;
      p.setAttribute("fill", i < 0 ? css("--grid") : ramp[i]);
    });
    const lo = vals[0], hi = vals[vals.length - 1];
    const edges = [lo, ...breaks, hi];
    $("#map-legend").innerHTML = `<div class="lg-title">${esc(shade.label)} · county quintiles</div>` +
      ramp.map((c, i) => `<div class="lg"><i style="background:${c}"></i><span>${fmt(edges[i], shade.unit, true)}–${fmt(edges[i + 1], shade.unit, true)}</span></div>`).join("");
    paintMapState();
  }

  function paintMapState() {
    Object.entries(mapPaths).forEach(([g, p]) => {
      p.classList.toggle("hot", g === current && g !== pinned);
      p.classList.toggle("pinned", g === pinned);
      if (g === current || g === pinned) p.parentNode.appendChild(p);
    });
    const st = $("#map-status");
    if (!current) {
      st.innerHTML = `Showing <b>Tennessee</b> (statewide). ${pinned ? "" : "Hover a county to preview it."}`;
    } else {
      const v = shadeValue(current, shade);
      st.innerHTML = `Showing <b>${esc(geoName(current))}</b>${pinned === current ? " (pinned)" : " (preview)"} · ${esc(shade.label)}: ${fmt(v, shade.unit)}`;
    }
  }

  function mapTip(ev, g) {
    const tt = $("#tooltip");
    tt.innerHTML = `<div class="tt-head">${esc(COUNTIES[g].name)}</div><div class="tt-row"><span>${esc(shade.label)}</span><b>${fmt(shadeValue(g, shade), shade.unit)}</b></div>`;
    tt.hidden = false;
    tt.style.left = Math.min(window.innerWidth - tt.offsetWidth - 10, ev.clientX + 14) + "px";
    tt.style.top = ev.clientY + 14 + "px";
  }

  // ------------------------------------------------------------------ footer & init
  function buildFooter() {
    const src = Object.values(STATE.meta.sources).map((x) => `<li>${esc(x)}</li>`).join("");
    $("#foot").innerHTML = `<b>About this page.</b> Built ${esc(STATE.meta.built)} from U.S. Census Bureau data downloaded without an API key
      (data.census.gov table service and www2.census.gov historical files). State charts compare Tennessee with the United States; ACS state values are 1-year estimates (no standard 2020 release).
      County charts use ACS 5-year estimates, which are plotted at the last year of each period. Values from different programs (ACS, CPS, decennial census) are shown as separate series and are not strictly comparable.
      <ul>${src}</ul>Raw downloads, scripts and long-format CSVs are in the raw/, scripts/ and data/ folders next to this page.`;
  }

  function init() {
    buildSections();
    buildTabs();
    buildMap();
    buildFooter();
    renderHeader();
    buildSummary();
    renderCharts();
    const cb = $("#show-sources");
    cb.addEventListener("change", () => document.body.classList.toggle("hide-src", !cb.checked));
    let rt = 0;
    window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(renderCharts, 150); });
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { paintShade(); buildSummary(); renderCharts(); });
  }
  init();
})();
