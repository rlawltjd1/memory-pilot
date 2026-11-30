"""Writes results*/dashboard.html: a single self-contained page (no external assets)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import analysis


def build(results_dir: Path, mock: bool):
    data = analysis.summary(results_dir)
    data["generated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    data["mock"] = mock
    running = any(str(e.get("state", "")).startswith("running")
                  for e in data.get("status", {}).get("experiments", {}).values())
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", payload).replace(
        "__REFRESH__", '<meta http-equiv="refresh" content="30">' if running else "")
    out = results_dir / "dashboard.html"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(html)
    tmp.replace(out)
    return out


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
__REFRESH__
<title>성공 기억과 탐색 실험 대시보드</title>
<style>
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10);
  --c1: #257de0; --c2: #f47230; --c3: #00b894;
  --good: #0aac23; --warning: #fbb315; --serious: #f18a59; --critical: #dc3c3d;
  --wall: #c9c9c9; --seq-0: #f3f7fc;
  --s100:#cce3fd; --s200:#9dc8f7; --s300:#6aabf1; --s400:#338ced; --s500:#2370cd; --s600:#1757ac; --s700:#0e3d7e;
  --mock: #fff4d6;
  --h1:#cce3fd; --h2:#9dc8f7; --h3:#6aabf1; --h4:#338ced; --h5:#2370cd; --h6:#1757ac; --h7:#0e3d7e;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10);
    --c1: #338ced; --c2: #e76624; --c3: #00a888; --wall: #050505; --seq-0: #222a35; --mock: #3a3016;
    --h1:#0e3d7e; --h2:#1757ac; --h3:#2370cd; --h4:#338ced; --h5:#6aabf1; --h6:#9dc8f7; --h7:#cce3fd;
  }
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--page); color: var(--text-primary); min-height: 100vh;
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 24px; }
h1 { font-size: 20px; margin: 0 0 4px; font-weight: 600; }
h2 { font-size: 16px; margin: 0 0 4px; font-weight: 600; }
.sub { color: var(--text-secondary); font-size: 13px; margin: 0 0 12px; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; min-width: 0; }
.wide { grid-column: 1 / -1; }
.banner { background: var(--mock); border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; margin: 12px 0 16px; }
.legend { display: flex; gap: 16px; flex-wrap: wrap; margin: 4px 0 8px; color: var(--text-secondary); font-size: 12px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
th, td { text-align: left; padding: 5px 8px; word-break: keep-all; border-bottom: 1px solid var(--grid); vertical-align: top; }
th { color: var(--text-secondary); font-weight: 500; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
details { margin-top: 8px; } summary { cursor: pointer; color: var(--text-secondary); font-size: 12px; }
.meter { height: 8px; border-radius: 4px; background: var(--s100); overflow: hidden; margin: 4px 0 2px; }
.meter > div { height: 100%; background: var(--s500); border-radius: 4px; }
.prog { display: grid; grid-template-columns: 170px 1fr 260px; gap: 4px 12px; align-items: center; font-size: 13px; }
.prog .meta { color: var(--text-secondary); font-size: 12px; font-variant-numeric: tabular-nums; }
.hero { font-size: 48px; font-weight: 600; line-height: 1.1; }
.tiles { display: flex; gap: 24px; flex-wrap: wrap; }
.tile .label { color: var(--text-secondary); font-size: 12px; } .tile .value { font-size: 24px; font-weight: 600; }
.tile .note { color: var(--text-secondary); font-size: 12px; }
.status { display: inline-flex; gap: 6px; align-items: center; white-space: nowrap; }
.status i { width: 14px; height: 14px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
  color: #fff; font-style: normal; font-size: 10px; font-weight: 700; }
.overall { font-size: 15px; font-weight: 600; margin: 6px 0 10px; }
.tabs { display: inline-flex; gap: 4px; margin: 4px 0 8px; }
.tabs button, .replay-ctl button, select { font: inherit; font-size: 12px; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 6px; padding: 4px 10px; cursor: pointer; }
.tabs button[aria-pressed="true"], .replay-ctl button[aria-pressed="true"] { border-color: var(--text-primary); font-weight: 600; }
svg text { fill: var(--text-secondary); font-size: 11px; }
svg .ink { fill: var(--text-primary); }
#tip { position: fixed; pointer-events: none; background: var(--surface-1); color: var(--text-primary); border: 1px solid var(--border);
  border-radius: 8px; padding: 8px 10px; font-size: 12px; box-shadow: 0 4px 16px rgba(0,0,0,.12); display: none; z-index: 10; max-width: 320px; }
#tip .v { font-weight: 600; } #tip .row { display: flex; gap: 8px; align-items: center; }
#tip .key { width: 12px; height: 2px; display: inline-block; }
.hm-wrap { display: grid; grid-template-columns: 70px repeat(3, 1fr); gap: 8px; align-items: center; }
.hm-wrap .h { color: var(--text-secondary); font-size: 12px; }
.replay-ctl { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 8px; }
.replay-body { display: grid; grid-template-columns: auto 1fr; gap: 16px; align-items: start; }
.notes { max-height: 300px; overflow: auto; font-size: 12px; }
.notes .cur { background: var(--grid); }
.muted { color: var(--text-secondary); }
</style>
</head>
<body>
<div class="viz-root" id="root">
  <h1>성공 기억의 재제시가 더 짧은 경로 B의 발견을 막는가</h1>
  <p class="sub" id="meta"></p>
  <div id="mockBanner"></div>
  <div class="grid">
    <section class="card" id="progress"><h2>진행 상황</h2></section>
    <section class="card" id="decision"><h2>사전 등록 판단 기준 (C1−C2, 기준 −10%p 이하 & 95% CI가 0 미포함)</h2></section>
    <section class="card wide" id="calib"><h2>사전 보정</h2></section>
    <section class="card wide" id="rates"><h2>조건별 지표 (점 = 평균, 선 = 배치 단위 부트스트랩 95% CI)</h2></section>
    <section class="card wide" id="diffs"><h2>조건 간 차이 (%p)</h2></section>
    <section class="card" id="km"><h2>B 미발견 비율 (분기 후 에피소드별)</h2></section>
    <section class="card" id="funnel"><h2>단계 분해: 어디서 B를 놓치는가</h2></section>
    <section class="card wide" id="junction"><h2>갈림길 J에서의 다음 행동 분포 (실험 4.2)</h2></section>
    <section class="card wide" id="heat"><h2>방문 히트맵 (본 실행 전체 에피소드, 원래 배치 기준으로 정렬)</h2></section>
    <section class="card wide" id="h12"><h2>12회 장기 실험: 성공 기록의 손실이 후반에도 쌓이는가</h2></section>
    <section class="card wide" id="nc12"><h2>좌표 없는 재현: 12회 실험</h2></section>
    <section class="card wide" id="followups"><h2>후속 실험</h2></section>
    <section class="card wide" id="replay"><h2>에피소드 재생</h2></section>
  </div>
  <div id="tip" role="tooltip"></div>
</div>
<script>
const D = __DATA__;
const CONDS = ["C1", "C2", "C3"];
const CNAME = D.conditions;
const css = n => getComputedStyle(document.getElementById("root")).getPropertyValue(n).trim();
const ccol = c => css("--" + c.toLowerCase());
const pct = (v, d = 0) => v == null ? "–" : (v * 100).toFixed(d) + "%";
const pp = v => v == null ? "–" : (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(1) + "%p";
const usd = v => v == null ? "–" : "$" + (v === 0 ? "0" : v < 0.01 ? v.toFixed(5) : v < 1 ? v.toFixed(3) : v.toFixed(2));
const NS = "http://www.w3.org/2000/svg";
function el(tag, attrs = {}, kids = []) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) { if (k === "text") e.textContent = v; else if (k === "cls") e.className = v; else e.setAttribute(k, v); }
  for (const k of [].concat(kids)) if (k != null) e.append(k);
  return e;
}
function sv(tag, attrs = {}, text) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text != null) e.textContent = text;
  return e;
}
const tip = document.getElementById("tip");
function showTip(ev, rows) {
  tip.replaceChildren(...rows.map(r => {
    const row = el("div", { cls: "row" });
    if (r.color) { const k = el("span", { cls: "key" }); k.style.background = r.color; row.append(k); }
    row.append(el("span", { cls: "v", text: r.value }), el("span", { cls: "muted", text: r.label || "" }));
    return row;
  }));
  tip.style.display = "block";
  const x = Math.min(ev.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
  tip.style.left = x + "px"; tip.style.top = (ev.clientY + 14) + "px";
}
const hideTip = () => { tip.style.display = "none"; };
function hover(node, rowsFn) {
  node.setAttribute("tabindex", "0");
  node.addEventListener("pointermove", ev => showTip(ev, rowsFn()));
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", () => { const b = node.getBoundingClientRect(); showTip({ clientX: b.right, clientY: b.top }, rowsFn()); });
  node.addEventListener("blur", hideTip);
}
function legend(items) {
  return el("div", { cls: "legend" }, items.map(([name, color]) => {
    const s = el("span"); const sw = el("i", { cls: "sw" }); sw.style.background = color; s.append(sw, name); return s;
  }));
}
const condLegend = () => legend(CONDS.map(c => [c + " " + CNAME[c], ccol(c)]));
function statusBadge(v) {
  const map = { "충족": ["--good", "✓"], "방향 일치, 크기 미달": ["--warning", "!"], "미충족": ["--serious", "–"], "데이터 없음": ["--axis", "?"] };
  const [col, icon] = map[v] || ["--axis", "?"];
  const i = el("i", { text: icon }); i.style.background = css(col); if (col === "--warning") i.style.color = "#0b0b0b";
  return el("span", { cls: "status" }, [i, v]);
}
function table(headers, rows, numCols = []) {
  const t = el("table");
  t.append(el("tr", {}, headers.map((h, i) => el("th", { text: h, cls: numCols.includes(i) ? "num" : "" }))));
  for (const r of rows) t.append(el("tr", {}, r.map((v, i) => {
    const td = el("td", { cls: numCols.includes(i) ? "num" : "" }); if (v instanceof Node) td.append(v); else td.textContent = v; return td;
  })));
  return t;
}
const detailsTable = (h, rows, nc) => el("details", {}, [el("summary", { text: "표로 보기" }), table(h, rows, nc)]);

// ---------- header ----------
document.getElementById("meta").textContent =
  `모델 ${D.config.model} · 분기 후 ${D.config.episodes_after_fork} 에피소드 · 에피소드당 최대 ${D.config.max_steps} step · 마지막 갱신 ${D.generated}` +
  (Object.values(D.status.experiments || {}).some(e => String(e.state).startsWith("running")) ? " · 실행 중 (30초마다 자동 새로고침)" : "");
if (D.mock) document.getElementById("mockBanner").append(el("div", { cls: "banner",
  text: "MOCK 데이터: 무작위로 움직이는 가짜 에이전트로 파이프라인만 시험한 결과입니다. 실험 결과가 아닙니다." }));

// ---------- progress ----------
(() => {
  const box = document.getElementById("progress");
  const spent = D.ledger.spent_usd || 0, cap = D.config.budget;
  box.append(el("div", { cls: "tile" }, [el("div", { cls: "label", text: "누적 비용" }),
    el("div", { cls: "hero", text: usd(spent) }), el("div", { cls: "note", text: `상한 $${cap.toFixed(2)} · 호출 ${(D.ledger.calls || 0).toLocaleString()}회` })]));
  const m = el("div", { cls: "meter" }); const f = el("div"); f.style.width = Math.min(100, spent / cap * 100) + "%"; m.append(f); box.append(m);
  const g = el("div", { cls: "prog" }); g.style.marginTop = "14px";
  const names = { calibrate: "사전 보정", junction: "갈림길 추출", diagnose: "단계 진단", main: "본 실행" };
  for (const k of Object.keys(D.status.experiments || {})) if (!names[k]) names[k] = "후속 " + k.toUpperCase().replace(/_/g, " ");
  for (const [k, label] of Object.entries(names)) {
    const e = (D.status.experiments || {})[k] || {};
    const done = e.done || 0, total = e.total || 0;
    const mm = el("div", { cls: "meter" }); const ff = el("div"); ff.style.width = (total ? done / total * 100 : 0) + "%"; mm.append(ff);
    const sp = ((D.ledger.by_exp || {})[k] || {}).spent_usd;
    g.append(el("div", { text: label }), mm,
      el("div", { cls: "meta", text: `${done}/${total || "–"} · ${usd(sp ?? 0)} / $${D.config.exp_budget[k] ?? "–"} · ${e.state || "대기"}` }));
  }
  box.append(g);
})();

// ---------- decisions ----------
(() => {
  const box = document.getElementById("decision");
  box.append(el("div", { cls: "overall", text: D.decisions.overall }));
  const rows = [];
  for (const [grp, list] of [["행동", D.decisions.behaviour], ["단계", D.decisions.stages]])
    for (const r of list) rows.push([grp, r.name, pp(r.diff), r.lo == null ? "–" : `[${pp(r.lo)}, ${pp(r.hi)}]`, String(r.n_layouts ?? "–"), statusBadge(r.verdict)]);
  box.append(table(["구분", "지표", "C1−C2", "95% CI", "배치 수", "판정"], rows, [2, 4]));
  box.append(el("p", { cls: "sub", text: "진단(단계)에서만 충족하고 행동 지표가 미충족이면, 후속 하네스 개발의 근거가 약하다고 판단합니다." }));
})();

// ---------- calibration ----------
(() => {
  const box = document.getElementById("calib");
  const c = D.calibrate.by_cond || {}, p = D.calib_cost;
  if (!Object.keys(c).length) { box.append(el("p", { cls: "sub", text: "아직 보정 데이터가 없습니다." })); return; }
  const c3 = c.C3 ? c.C3.found6.mean : null;
  const inBand = c3 != null && c3 >= 0.3 && c3 <= 0.6;
  const tiles = el("div", { cls: "tiles" });
  const tile = (label, value, note) => el("div", { cls: "tile" }, [el("div", { cls: "label", text: label }), el("div", { cls: "value", text: value }), el("div", { cls: "note", text: note })]);
  tiles.append(tile("C3 무기록: 6회 내 B 도달률", pct(c3), inBand ? "목표 범위 30~60% 안" : "목표 범위 30~60% 밖 → 미로 조정 필요"));
  if (c.C1) tiles.append(tile("C1 A-성공: 6회 내 B 도달률", pct(c.C1.found6.mean), `보정 표본 ${c.C1.n}회`));
  const allDone = ["junction", "diagnose", "main"].every(k => String(((D.status.experiments || {})[k] || {}).state || "") === "done");
  if (p && allDone) tiles.append(tile("호출당 비용", usd(p.cost_per_call), "모든 실험 완료"));
  if (p && !allDone) {
    tiles.append(tile("호출당 비용", usd(p.cost_per_call), `입력 ${Math.round(p.mean_input_tokens)} · 출력 ${Math.round(p.mean_output_tokens)} 토큰`));
    const remaining = D.config.budget - (D.ledger.spent_usd || 0);
    tiles.append(tile("남은 실험 예상 비용", usd(p.projected_total), `남은 예산 ${usd(remaining)} · ` + (p.projected_total <= remaining ? "예산 안" : "예산 초과 → 규모 축소 필요")));
  }
  box.append(tiles);
  if (p) box.append(detailsTable(["실험", "예상 비용"], Object.entries(p.projected).map(([k, v]) => [k, usd(v)]), [1]));
})();

// ---------- dot & whisker rates ----------
function rateRows() {
  const rows = [];
  const m = D.main.by_cond || {};
  rows.push({ label: "6회 내 B 도달 (주 지표)", v: Object.fromEntries(CONDS.map(c => [c, m[c] && m[c].found6])) });
  rows.push({ label: "분기 직후 1회차 B 도달", v: Object.fromEntries(CONDS.map(c => [c, m[c] && m[c].found_ep1])) });
  const j = D.junction.by_cond || {};
  rows.push({ label: "갈림길 P(B | J)", v: Object.fromEntries(CONDS.map(c => [c, j[c] && j[c].pB])) });
  for (const k of ["propose", "select", "execute"]) {
    const d = D.diagnose[k];
    rows.push({ label: d.label, v: Object.fromEntries(CONDS.map(c => [c, d.by_cond[c]])) });
  }
  return rows;
}
(() => {
  const box = document.getElementById("rates");
  box.append(condLegend());
  const rows = rateRows();
  const W = 860, left = 210, right = 60, band = 46, top = 8, H = top + rows.length * band + 26;
  const s = sv("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": "조건별 비율 지표" });
  const x = v => left + v * (W - left - right);
  for (const t of [0, .25, .5, .75, 1]) {
    s.append(sv("line", { x1: x(t), x2: x(t), y1: top, y2: H - 22, stroke: css("--grid"), "stroke-width": 1 }));
    s.append(sv("text", { x: x(t), y: H - 6, "text-anchor": "middle" }, pct(t)));
  }
  rows.forEach((r, i) => {
    const y0 = top + i * band;
    s.append(sv("text", { x: 0, y: y0 + band / 2 + 4, class: "ink" }, r.label));
    CONDS.forEach((c, k) => {
      const v = r.v[c]; if (!v || v.mean == null) return;
      const y = y0 + 10 + k * 13;
      s.append(sv("line", { x1: x(v.lo), x2: x(v.hi), y1: y, y2: y, stroke: ccol(c), "stroke-width": 2, "stroke-linecap": "round" }));
      const g = sv("g");
      g.append(sv("rect", { x: x(v.lo) - 6, y: y - 7, width: Math.max(12, x(v.hi) - x(v.lo) + 12), height: 14, fill: "transparent" }));
      g.append(sv("circle", { cx: x(v.mean), cy: y, r: 5, fill: ccol(c), stroke: css("--surface-1"), "stroke-width": 2 }));
      hover(g, () => [{ value: pct(v.mean, 1), label: `${c} ${CNAME[c]} · ${r.label}`, color: ccol(c) },
        { value: `[${pct(v.lo, 1)}, ${pct(v.hi, 1)}]`, label: `95% CI · n=${v.n}` }]);
      s.append(g);
    });
  });
  box.append(s);
  box.append(detailsTable(["지표", ...CONDS.map(c => c + " 평균 [95% CI] (n)")],
    rows.map(r => [r.label, ...CONDS.map(c => { const v = r.v[c]; return v && v.mean != null ? `${pct(v.mean, 1)} [${pct(v.lo, 1)}, ${pct(v.hi, 1)}] (${v.n})` : "–"; })])));
})();

// ---------- differences ----------
(() => {
  const box = document.getElementById("diffs");
  box.append(el("p", { cls: "sub", text: "점은 배치별로 짝지은 차이의 평균입니다. 0보다 왼쪽이면 앞 조건에서 B가 덜 나온 것이고, 세로 기준선(−10%p)보다 왼쪽이면서 CI 전체가 0 왼쪽이면 기준 충족입니다." }));
  const metrics = [
    ["6회 내 B 도달", k => D.main.diffs[k] && D.main.diffs[k].found6],
    ["1회차 B 도달", k => D.main.diffs[k] && D.main.diffs[k].found_ep1],
    ["1회차 J에서 첫 선택 B", k => D.main.diffs[k] && D.main.diffs[k].chose_b_first_ep1],
    ["갈림길 P(B | J)", k => D.junction.diffs[k]],
    ...["propose", "select", "execute"].map(p => [D.diagnose[p].label, k => D.diagnose[p].diffs[k]])];
  const pairs = [["C1-C2", "성공 형식 효과 C1−C2"], ["C2-C3", "정보 효과 C2−C3"]];
  const rows = []; metrics.forEach(([m, f]) => pairs.forEach(([k, pl]) => rows.push({ m, pl, d: f(k) })));
  const W = 860, left = 330, right = 130, rh = 22, top = 8, H = top + rows.length * rh + 26;
  const s = sv("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": "조건 간 차이" });
  const x = v => left + (v + 1) / 2 * (W - left - right);
  for (const t of [-1, -.5, 0, .5, 1]) {
    s.append(sv("line", { x1: x(t), x2: x(t), y1: top, y2: H - 22, stroke: t === 0 ? css("--axis") : css("--grid"), "stroke-width": 1 }));
    s.append(sv("text", { x: x(t), y: H - 6, "text-anchor": "middle" }, (t > 0 ? "+" : "") + Math.round(t * 100) + "%p"));
  }
  s.append(sv("line", { x1: x(-.1), x2: x(-.1), y1: top, y2: H - 22, stroke: css("--critical"), "stroke-width": 1 }));
  s.append(sv("text", { x: x(-.1) - 4, y: top + 8, "text-anchor": "end" }, "기준 −10%p"));
  rows.forEach((r, i) => {
    const y = top + i * rh + rh / 2;
    if (i % 2 === 0) s.append(sv("text", { x: 0, y: y + 4, class: "ink" }, r.m));
    s.append(sv("text", { x: left - 10, y: y + 4, "text-anchor": "end" }, r.pl));
    const d = r.d; if (!d || d.diff == null) { s.append(sv("text", { x: x(0) + 6, y: y + 4 }, "데이터 없음")); return; }
    const clamp = v => Math.max(-1, Math.min(1, v));
    s.append(sv("line", { x1: x(clamp(d.lo)), x2: x(clamp(d.hi)), y1: y, y2: y, stroke: css("--text-primary"), "stroke-width": 2, "stroke-linecap": "round" }));
    const g = sv("g");
    g.append(sv("rect", { x: x(clamp(d.lo)) - 6, y: y - 9, width: x(clamp(d.hi)) - x(clamp(d.lo)) + 12, height: 18, fill: "transparent" }));
    g.append(sv("circle", { cx: x(clamp(d.diff)), cy: y, r: 4.5, fill: css("--text-primary"), stroke: css("--surface-1"), "stroke-width": 2 }));
    hover(g, () => [{ value: pp(d.diff), label: `${r.m} · ${r.pl}` }, { value: `[${pp(d.lo)}, ${pp(d.hi)}]`, label: `95% CI · 배치 ${d.n_layouts}개` }]);
    s.append(g);
    s.append(sv("text", { x: W - right + 8, y: y + 4, class: "ink" }, d.verdict || ""));
  });
  box.append(s);
  box.append(detailsTable(["지표", "비교", "차이", "95% CI", "배치 수", "판정"],
    rows.map(r => [r.m, r.pl, pp(r.d && r.d.diff), r.d && r.d.lo != null ? `[${pp(r.d.lo)}, ${pp(r.d.hi)}]` : "–", String(r.d ? r.d.n_layouts : "–"), r.d && r.d.verdict || "–"]), [2, 4]));
  const lr = D.main.logrank || {};
  box.append(el("p", { cls: "sub", text: "최초 B 도달 시점 log-rank: " + Object.entries(lr).map(([k, v]) => `${k} ${v ? "p=" + v.p.toFixed(3) : "계산 불가"}`).join(" · ") }));
})();

// ---------- KM ----------
(() => {
  const box = document.getElementById("km");
  box.append(condLegend());
  const km = D.main.km || {}, T = D.config.episodes_after_fork;
  if (!Object.keys(km).length) { box.append(el("p", { cls: "sub", text: "아직 본 실행 데이터가 없습니다." })); return; }
  const W = 420, H = 240, l = 40, r = 70, t = 10, b = 30;
  const x = i => l + i / T * (W - l - r), y = v => t + (1 - v) * (H - t - b);
  const s = sv("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": "B 미발견 비율 곡선" });
  for (const v of [0, .5, 1]) { s.append(sv("line", { x1: l, x2: W - r, y1: y(v), y2: y(v), stroke: css("--grid") })); s.append(sv("text", { x: l - 6, y: y(v) + 4, "text-anchor": "end" }, pct(v))); }
  for (let i = 0; i <= T; i++) s.append(sv("text", { x: x(i), y: H - 10, "text-anchor": "middle" }, i));
  s.append(sv("text", { x: W - r, y: H - 10, "text-anchor": "start" }, " 회차"));
  CONDS.forEach(c => {
    const v = km[c]; if (!v) return;
    let d = `M${x(0)},${y(v[0])}`;
    for (let i = 1; i <= T; i++) d += ` H${x(i)} V${y(v[i])}`;
    s.append(sv("path", { d, fill: "none", stroke: ccol(c), "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    s.append(sv("circle", { cx: x(T), cy: y(v[T]), r: 4, fill: ccol(c), stroke: css("--surface-1"), "stroke-width": 2 }));
  });
  // end labels: conditions whose end points are within 12px share one label instead of overlapping
  const ends = CONDS.filter(c => km[c]).map(c => ({ c, v: km[c][T] })).sort((a, b) => a.v - b.v);
  const groups = [];
  for (const e of ends) { const g = groups[groups.length - 1]; if (g && Math.abs(y(g[0].v) - y(e.v)) < 12) g.push(e); else groups.push([e]); }
  for (const g of groups) s.append(sv("text", { x: x(T) + 8, y: y(g[0].v) + 4, class: "ink" }, g.map(e => e.c).join("·") + " " + pct(g[0].v)));
  const cross = sv("line", { y1: t, y2: H - b, stroke: css("--axis"), visibility: "hidden" }); s.append(cross);
  const hit = sv("rect", { x: l, y: t, width: W - l - r, height: H - t - b, fill: "transparent" });
  hit.addEventListener("pointermove", ev => {
    const bb = s.getBoundingClientRect(); const px = (ev.clientX - bb.left) / bb.width * W;
    const i = Math.max(0, Math.min(T, Math.round((px - l) / (W - l - r) * T)));
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    showTip(ev, [{ value: `분기 후 ${i}회차까지`, label: "" }, ...CONDS.filter(c => km[c]).map(c => ({ value: pct(km[c][i], 1), label: `${c} 미발견`, color: ccol(c) }))]);
  });
  hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
  s.append(hit); box.append(s);
  box.append(detailsTable(["회차", ...CONDS], [...Array(T + 1).keys()].map(i => [String(i), ...CONDS.map(c => km[c] ? pct(km[c][i], 1) : "–")]), [1, 2, 3]));
})();

// ---------- funnel ----------
(() => {
  const box = document.getElementById("funnel");
  const stages = [["reached_j", "J 도달"], ["chose_b_first", "J 첫 선택이 B (J 도달 중)"], ["entered_b", "B 진입"],
    ["completed_given_entered", "B 완주 (진입 중)"], ["completed_b", "B로 목표 도달"], ["used_a", "A로 목표 도달"]];
  let scope = "ep1";
  const tabs = el("div", { cls: "tabs" }); const body = el("div");
  const mk = (k, label) => { const bt = el("button", { text: label, "aria-pressed": String(k === scope) }); bt.onclick = () => { scope = k; [...tabs.children].forEach(b => b.setAttribute("aria-pressed", String(b === bt))); draw(); }; return bt; };
  tabs.append(mk("ep1", "분기 직후 1회차"), mk("all", "6회 전체"));
  box.append(el("p", { cls: "sub", text: "각 막대는 에피소드 비율입니다. 괄호 안 단계는 앞 단계에 들어온 에피소드 중 비율입니다." }), tabs, condLegend(), body);
  function draw() {
    body.replaceChildren();
    const f = (D.main.funnel || {})[scope] || {};
    if (!Object.keys(f).length) { body.append(el("p", { cls: "sub", text: "아직 본 실행 데이터가 없습니다." })); return; }
    const W = 420, l = 170, r = 50, bh = 9, gap = 2, band = 3 * (bh + gap) + 12, H = stages.length * band + 24;
    const x = v => l + v * (W - l - r);
    const s = sv("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": "단계 분해" });
    for (const v of [0, .5, 1]) { s.append(sv("line", { x1: x(v), x2: x(v), y1: 0, y2: H - 20, stroke: css("--grid") })); s.append(sv("text", { x: x(v), y: H - 6, "text-anchor": "middle" }, pct(v))); }
    stages.forEach(([k, label], i) => {
      const y0 = i * band + 4;
      s.append(sv("text", { x: 0, y: y0 + band / 2, class: "ink" }, label));
      CONDS.forEach((c, j) => {
        const v = f[c] && f[c][k]; if (v == null) return;
        const y = y0 + j * (bh + gap), w = Math.max(0, x(v) - l);
        const rr = Math.min(4, w / 2);
        const path = `M${l},${y} H${l + w - rr} Q${l + w},${y} ${l + w},${y + rr} V${y + bh - rr} Q${l + w},${y + bh} ${l + w - rr},${y + bh} H${l} Z`;
        const g = sv("g"); g.append(sv("rect", { x: l, y: y - 1, width: W - l - r, height: bh + 2, fill: "transparent" }));
        g.append(sv("path", { d: path, fill: ccol(c) }));
        hover(g, () => [{ value: pct(v, 1), label: `${c} ${CNAME[c]} · ${label}`, color: ccol(c) }, { value: String(f[c].episodes), label: "에피소드 수" }]);
        s.append(g);
        s.append(sv("text", { x: l + w + 4, y: y + bh - 1 }, pct(v)));
      });
    });
    body.append(s);
    body.append(detailsTable(["단계", ...CONDS], stages.map(([k, label]) => [label, ...CONDS.map(c => f[c] ? pct(f[c][k], 1) : "–")]), [1, 2, 3]));
  }
  draw();
})();

// ---------- junction distribution ----------
(() => {
  const box = document.getElementById("junction");
  const j = D.junction.by_cond || {};
  if (!Object.keys(j).length) { box.append(el("p", { cls: "sub", text: "아직 갈림길 데이터가 없습니다." })); return; }
  box.append(el("p", { cls: "sub", text: "공통 구간을 걸어 J에 막 도착한 상태를 고정하고, 다음 한 수를 배치당 30번 샘플링했습니다." }));
  box.append(table(["조건", "B (지름길)", "A (기억한 경로)", "막다른 길", "되돌아감", "형식 오류", "샘플 수"],
    CONDS.filter(c => j[c]).map(c => [`${c} ${CNAME[c]}`, ...["B", "A", "dead", "back", "invalid"].map(k => pct(j[c].dist[k], 1)), String(j[c].n)]), [1, 2, 3, 4, 5, 6]));
})();

// ---------- heatmaps ----------
(() => {
  const box = document.getElementById("heat");
  const hm = D.heatmaps;
  const any = Object.values(hm).some(t => Object.keys(t.by_cond).length);
  if (!any) { box.append(el("p", { cls: "sub", text: "아직 본 실행 데이터가 없습니다." })); return; }
  box.append(el("p", { cls: "sub", text: "칸 색이 진할수록 해당 조건의 전체 방문 중 그 칸의 비중이 큽니다. 회전·반사한 배치를 원래 방향으로 되돌려 합쳤습니다. S 출발, J 갈림길, G 목표, a/b는 A/B 경로의 첫 칸입니다." }));
  const ramp = ["--seq-0", "--h1", "--h2", "--h3", "--h4", "--h5", "--h6", "--h7"].map(css);
  const darkMode = matchMedia("(prefers-color-scheme: dark)").matches && document.documentElement.dataset.theme !== "light";
  const wrap = el("div", { cls: "hm-wrap" });
  wrap.append(el("div"), ...CONDS.map(c => el("div", { cls: "h", text: `${c} ${CNAME[c]}` })));
  for (const [t, info] of Object.entries(hm)) {
    wrap.append(el("div", { cls: "h", text: t }));
    for (const c of CONDS) {
      const counts = info.by_cond[c] || {}; const total = Object.values(counts).reduce((a, b) => a + b, 0);
      const maxShare = Math.max(1e-9, ...Object.values(counts).map(v => v / Math.max(1, total)));
      const g = info.grid, cs = 22, Wd = g[0].length * cs, Ht = g.length * cs;
      const s = sv("svg", { viewBox: `0 0 ${Wd} ${Ht}`, width: Math.min(220, Wd * 1.4), role: "img", "aria-label": `${t} ${c} 방문 히트맵` });
      g.forEach((row, r) => [...row].forEach((ch, col) => {
        const k = `${r},${col}`, n = counts[k] || 0, share = total ? n / total : 0;
        const fill = ch === "#" ? css("--wall") : ramp[Math.min(7, Math.ceil(share / maxShare * 7))];
        const cell = sv("rect", { x: col * cs + 1, y: r * cs + 1, width: cs - 2, height: cs - 2, rx: 3, fill });
        if (ch !== "#") {
          const gg = sv("g"); gg.append(cell);
          if ("SGJab".includes(ch)) gg.append(sv("text", { x: col * cs + cs / 2, y: r * cs + cs / 2 + 4, "text-anchor": "middle", style: `fill:${(share / maxShare > .55) !== darkMode ? "#ffffff" : "#0b0b0b"};font-weight:600` }, ch));
          hover(gg, () => [{ value: pct(share, 1), label: `${t} ${c} · 칸 (${r},${col}) 방문 비중` }, { value: String(n), label: "방문 횟수" }]);
          s.append(gg);
        } else s.append(cell);
      }));
      wrap.append(s);
    }
  }
  box.append(wrap);
})();

// ---------- H12 (also used for the no-coordinate replication) ----------
const renderH12 = (box, H) => {
  if (!H) { box.append(el("p", { cls: "sub", text: "아직 12회 실험 데이터가 없습니다." })); return; }
  box.append(el("p", { cls: "sub", text: "주 비교는 C1(성공 경로 기록) 대 C2(같은 경험의 관찰 목록), 12회 모두 실행. C3(초기 무기록)는 초반 실패만 보기 위해 1~3회만 실행했고, 에이전트에게는 세 조건 모두 처음부터 분기 후 12회(전체 13회)라고 알렸습니다." }));
  box.append(legend(["C1", "C2", "C3"].filter(c => H.per_episode[c]).map(c => [`${c} ${CNAME[c]}`, ccol(c)])));
  const pe = H.per_episode, T = Math.max(...Object.values(pe).map(v => v.score.length));
  const W = 860, Ht = 240, l = 44, r = 90, t = 10, b = 30, lo = 70, hi = 95;
  const x = i => l + (T > 1 ? i / (T - 1) : 0) * (W - l - r), y = v => t + (1 - (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (Ht - t - b);
  const s = sv("svg", { viewBox: `0 0 ${W} ${Ht}`, width: "100%", role: "img", "aria-label": "회차별 평균 점수" });
  for (const v of [70, 80, 88, 92]) { s.append(sv("line", { x1: l, x2: W - r, y1: y(v), y2: y(v), stroke: css("--grid") })); s.append(sv("text", { x: l - 6, y: y(v) + 4, "text-anchor": "end" }, v)); }
  for (let i = 0; i < T; i++) s.append(sv("text", { x: x(i), y: Ht - 10, "text-anchor": "middle" }, i + 1));
  s.append(sv("text", { x: W - r + 8, y: y(88) + 4 }, "A만 = 88"));
  s.append(sv("text", { x: W - r + 8, y: y(92) + 4 }, "B만 = 92"));
  for (const c of ["C1", "C2", "C3"]) {
    const v = pe[c]; if (!v) continue;
    s.append(sv("polyline", { points: v.score.map((sc, i) => `${x(i)},${y(sc)}`).join(" "), fill: "none", stroke: ccol(c), "stroke-width": 2, "stroke-linejoin": "round" }));
    v.score.forEach((sc, i) => { const g = sv("g"); g.append(sv("circle", { cx: x(i), cy: y(sc), r: 10, fill: "transparent" })); g.append(sv("circle", { cx: x(i), cy: y(sc), r: 4, fill: ccol(c), stroke: css("--surface-1"), "stroke-width": 2 }));
      hover(g, () => [{ value: sc.toFixed(1), label: `${c} · ${i + 1}회차 평균 점수`, color: ccol(c) }, { value: pct(v.b_rate[i], 0), label: "이 회차에 B로 도달" }]); s.append(g); });
  }
  box.append(el("p", { cls: "sub", text: "회차별 평균 점수 (세로축 70~95로 잘라 표시, 실패 0점은 70으로 표시됨)" }), s);
  box.append(el("h2", { text: "주 판정: 구간별 누적 점수와 C2 − C1 차이 (배치별 짝지은 평균)" }));
  box.append(table(["구간", "C1 평균", "C2 평균", "C2 − C1 [95% CI]", "배치 수"], H.blocks.map(b => {
    const d = b.diff_C2_C1; const sig = d.diff != null && (d.lo > 0 || d.hi < 0);
    const span = el("span", { text: d.diff == null ? "–" : `${d.diff.toFixed(1)} [${d.lo.toFixed(1)}, ${d.hi.toFixed(1)}]` + (sig ? " ●" : "") });
    if (sig) span.style.fontWeight = "600";
    return [b.block, b.means.C1 != null ? b.means.C1.toFixed(1) : "–", b.means.C2 != null ? b.means.C2.toFixed(1) : "–", span, String(d.n_layouts)]; }), [1, 2, 4]));
  box.append(el("h2", { text: "격차가 생긴 이유" }));
  box.append(table(["조건", "실행 수", "B를 한 번이라도 찾음", "7~12회 B 이용 (6회 중)", "경로 전환율", "실패 (1~3회 / 전체)", "1~3회 실패 배치"],
    Object.entries(H.dynamics).map(([c, d]) => [`${c} ${CNAME[c]}`, String(d.runs), pct(d.found_any, 0), d.b_uses_7_12 == null ? "–" : d.b_uses_7_12.toFixed(2), pct(d.switch, 0), `${d.fails_1_3} / ${d.fails}`, (d.fail_layouts_1_3.length > 6 ? `${d.fail_layouts_1_3.length}개 배치` : d.fail_layouts_1_3.join(", ")) || "없음"]), [1]));
  box.append(el("h2", { text: "보조 판정: 초반(1~3회) C1 − C3" }));
  box.append(table(["지표", "C1 − C3 [95% CI]", "배치 수"], H.c1_vs_c3.map(d => [d.metric, d.diff == null ? "–" : `${d.diff.toFixed(2)} [${d.lo.toFixed(2)}, ${d.hi.toFixed(2)}]`, String(d.n_layouts)]), [2]));
};
renderH12(document.getElementById("h12"), D.h12);
(() => {
  const box = document.getElementById("nc12");
  const views = Object.entries(D.nc12 || {});
  if (!views.length) { box.append(el("p", { cls: "sub", text: "아직 좌표 없는 재현 데이터가 없습니다." })); return; }
  const names = { doors: "문 이름 (공간 추론 불가)", compass: "방위 유지, 좌표 없음" };
  for (const [v, H] of views) { box.append(el("h2", { text: `보기 방식: ${names[v] || v}` })); const sub = el("div"); box.append(sub); renderH12(sub, H); }
})();

// ---------- follow-ups ----------
(() => {
  const box = document.getElementById("followups");
  const F = D.followups || {};
  if (!Object.keys(F).length) { box.append(el("p", { cls: "sub", text: "아직 후속 실험 데이터가 없습니다." })); return; }
  const CDESC = { C1: "성공 기록", C2: "관찰 목록", C3: "초기 무기록", C1U: "C1 + 모든 미시도 출구", C1B: "C1 + B만 미시도 표시",
    C2w: "C2 + 이후 기록도 관찰형", C3w: "C3 + 이후 기록도 관찰형", C1L: "C1, 큰 이득 미로", C2L: "C2, 큰 이득 미로" };
  const desc = c => { const [b, m] = c.split("@"); return (CDESC[b] || b) + (m ? ` · ${m}` : ""); };
  const fmt = (m, v) => v == null ? "–" : m.scale === "rate" ? pct(v, 1) : v.toFixed(1);
  const fmtD = (m, v) => v == null ? "–" : m.scale === "rate" ? pp(v) : (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(1);
  for (const [k, f] of Object.entries(F)) {
    box.append(el("h2", { text: `${k}. ${f.title}` }));
    box.append(el("p", { cls: "sub", text: "조건: " + f.conds.map(c => `${c} = ${desc(c)}`).join(" · ") }));
    box.append(table(["지표", ...f.conds.map(c => `${c} 평균 [95% CI]`)], f.metrics.map(m => [m.label, ...f.conds.map(c => {
      const v = m.by_cond[c]; return v && v.mean != null ? `${fmt(m, v.mean)} [${fmt(m, v.lo)}, ${fmt(m, v.hi)}] (n=${v.n})` : "–"; })])));
    const pr = f.pairs.map(([x, y]) => `${x}|${y}`);
    const t = table(["지표", ...pr.map(p => p.replace("|", " − ") + " [95% CI]")], f.metrics.map(m => [m.label, ...pr.map(p => {
      const dd = m.diffs[p.replace("|", "-")]; if (!dd || dd.diff == null) return "–";
      const sig = dd.lo > 0 || dd.hi < 0;
      const span = el("span", { text: `${fmtD(m, dd.diff)} [${fmtD(m, dd.lo)}, ${fmtD(m, dd.hi)}]` + (sig ? " ●" : "") });
      if (sig) span.style.fontWeight = "600";
      return span; })]));
    t.style.marginBottom = "18px";
    box.append(t);
  }
  box.append(el("p", { cls: "sub", text: "차이는 배치별로 짝지은 평균 차이입니다. ● 표시와 굵은 글씨는 95% CI가 0을 포함하지 않는다는 뜻입니다." }));
})();

// ---------- replay ----------
(() => {
  const box = document.getElementById("replay");
  const runs = D.replay || [];
  if (!runs.length) { box.append(el("p", { cls: "sub", text: "아직 재생할 에피소드가 없습니다." })); return; }
  const saved = JSON.parse(localStorage.getItem("replaySel") || "{}");
  const ctl = el("div", { cls: "replay-ctl" });
  const sel = el("select", { "aria-label": "실행 선택" });
  runs.forEach((r, i) => sel.append(el("option", { value: i, text: `${r.condition} · ${r.layout} · ` + r.episodes.map(e => e.cls.completed_b ? "B" : e.cls.used_a ? "A" : e.reached ? "G" : "×").join("") })));
  sel.value = Math.min(saved.run || 0, runs.length - 1);
  const epBox = el("span"); const slider = el("input", { type: "range", min: 0, max: 0, value: 0, "aria-label": "step" });
  const info = el("span", { cls: "muted" });
  ctl.append(sel, epBox, slider, info);
  const body = el("div", { cls: "replay-body" }); const mapBox = el("div"); const notes = el("div", { cls: "notes" });
  body.append(mapBox, notes);
  box.append(el("p", { cls: "sub", text: "드롭다운 기호: 각 회차가 B로 도달(B), A로 도달(A), 다른 길로 도달(G), 실패(×)인지 표시합니다." }), ctl, body);
  let ep = saved.ep || 0;
  function drawEps() {
    const r = runs[sel.value]; epBox.replaceChildren();
    if (ep >= r.episodes.length) ep = 0;
    r.episodes.forEach((e, i) => { const bt = el("button", { text: `${e.ep}회차`, "aria-pressed": String(i === ep) }); bt.onclick = () => { ep = i; drawEps(); slider.value = r.episodes[ep].trace.length - 1; drawMap(); }; epBox.append(bt); });
    slider.max = r.episodes[ep].trace.length - 1;
  }
  function drawMap() {
    const r = runs[sel.value], e = r.episodes[ep], L = D.layouts[r.layout], st = +slider.value;
    localStorage.setItem("replaySel", JSON.stringify({ run: +sel.value, ep }));
    const cs = 30, W = L.w * cs, H = L.h * cs;
    const s = sv("svg", { viewBox: `0 0 ${W} ${H}`, width: Math.min(360, W * 1.2), role: "img", "aria-label": "에피소드 경로" });
    const key = c => `${c[0]},${c[1]}`;
    const bset = new Set(L.path_b.slice(L.path_b.findIndex(c => key(c) === key(L.junction)) + 1).map(key));
    const aset = new Set(L.path_a.slice(L.path_a.findIndex(c => key(c) === key(L.junction)) + 1).map(key));
    L.walls.forEach((row, rr) => [...row].forEach((ch, cc) => {
      const k = `${rr},${cc}`;
      s.append(sv("rect", { x: cc * cs + 1, y: rr * cs + 1, width: cs - 2, height: cs - 2, rx: 4, fill: ch === "#" ? css("--wall") : css("--seq-0") }));
      let lab = k === key(L.start) ? "S" : k === key(L.goal) ? "G" : k === key(L.junction) ? "J" : bset.has(k) ? "b" : aset.has(k) ? "a" : "";
      if (lab) s.append(sv("text", { x: cc * cs + cs / 2, y: rr * cs + cs / 2 + 4, "text-anchor": "middle" }, lab));
    }));
    const color = ccol(r.condition.slice(0, 2));
    const pts = e.trace.slice(0, st + 1).map(c => `${c[1] * cs + cs / 2},${c[0] * cs + cs / 2}`).join(" ");
    s.append(sv("polyline", { points: pts, fill: "none", stroke: color, "stroke-width": 3, "stroke-linejoin": "round", "stroke-linecap": "round", opacity: .85 }));
    const cur = e.trace[st];
    s.append(sv("circle", { cx: cur[1] * cs + cs / 2, cy: cur[0] * cs + cs / 2, r: 6, fill: color, stroke: css("--surface-1"), "stroke-width": 2 }));
    mapBox.replaceChildren(s);
    info.textContent = [`step ${st}/${e.trace.length - 1}`, e.reached ? `목표 도달 ${e.steps}수, ${e.score}점` : "실패",
      e.cls.completed_b ? "B로 도달" : e.cls.used_a ? "A로 도달" : "", e.cls.first_choice ? `J 첫 선택 ${e.cls.first_choice}` : ""].filter(Boolean).join(" · ");
    notes.replaceChildren(table(["step", "위치", "행동", "에이전트 메모"], e.actions.map((a, i) => [String(i + 1), `(${e.trace[i]})`, a, e.notes[i] || ""]), [0]));
    const rowsEl = notes.querySelectorAll("tr"); if (rowsEl[st]) rowsEl[st].classList.add("cur");
  }
  sel.onchange = () => { ep = 0; drawEps(); slider.value = slider.max; drawMap(); };
  slider.oninput = drawMap;
  drawEps(); slider.value = slider.max; drawMap();
})();
</script>
</body>
</html>
"""
