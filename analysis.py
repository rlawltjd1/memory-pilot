"""Turns the JSONL logs into every number the dashboard shows."""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

import config
from maze import BASE_TOPOLOGIES, every_layout
from prompts import CONDITIONS
from runner import classify_move

LAYOUTS = {L.id: L for L in every_layout()}
CONDS = list(CONDITIONS)
PAIRS = [("C1", "C2", "성공 형식 효과 (C1−C2)"), ("C2", "C3", "정보 효과 (C2−C3)"), ("C1", "C3", "전체 (C1−C3)")]
THRESH = -0.10


def load(path: Path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


# ---------- episode-level classification ----------
def classify_episode(L, e):
    tr = [tuple(c) for c in e["trace"]]
    j, b, a = L.junction, L.b_entry, L.a_entry
    reached_j = j in tr
    first_choice = None
    if reached_j:
        i = tr.index(j)
        if i < len(e["actions"]):
            first_choice = classify_move(L, e["actions"][i].replace("invalid:", ""))
    entered_b = any(tr[i] == j and tr[i + 1] == b for i in range(len(tr) - 1))
    completed_b = used_a = False
    if e["reached"] and reached_j:
        last_j = len(tr) - 1 - tr[::-1].index(j)
        nxt = tr[last_j + 1] if last_j + 1 < len(tr) else None
        completed_b, used_a = nxt == b, nxt == a
    return {"reached_j": reached_j, "first_choice": first_choice, "entered_b": entered_b,
            "completed_b": completed_b, "used_a": used_a, "reached": e["reached"], "steps": e["steps"],
            "score": e["score"]}


def run_metrics(rec):
    L = LAYOUTS[rec["layout"]]
    eps = [classify_episode(L, e) for e in rec["episodes"]]
    first_b = next((i + 1 for i, x in enumerate(eps) if x["completed_b"]), None)
    return {"layout": rec["layout"], "topology": rec["topology"], "condition": rec["condition"], "eps": eps,
            "first_b": first_b, "found": first_b is not None, "found_ep1": bool(eps and eps[0]["completed_b"]),
            "cum_steps": sum(x["steps"] for x in eps), "cum_score": sum(x["score"] for x in eps),
            "n_eps": len(eps)}


# ---------- statistics ----------
def rate_ci(values, layouts, rng):
    """Mean with a layout-cluster bootstrap 95% CI."""
    if not values:
        return {"mean": None, "lo": None, "hi": None, "n": 0}
    by = defaultdict(list)
    for v, l in zip(values, layouts):
        by[l].append(v)
    keys = list(by)
    means = np.array([np.mean(by[k]) for k in keys])
    sizes = np.array([len(by[k]) for k in keys])
    boots = []
    for _ in range(config.BOOTSTRAP):
        idx = rng.integers(0, len(keys), len(keys))
        boots.append(np.sum(means[idx] * sizes[idx]) / np.sum(sizes[idx]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"mean": float(np.mean(values)), "lo": float(lo), "hi": float(hi), "n": len(values)}


def diff_ci(rows, cond_x, cond_y, value, rng):
    """Paired-by-layout difference of means (x − y) with a layout-cluster bootstrap CI."""
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["layout"]][r["condition"]].append(value(r))
    keys = [k for k in by if by[k][cond_x] and by[k][cond_y]]
    if len(keys) < 2:
        return {"diff": None, "lo": None, "hi": None, "n_layouts": len(keys)}
    d = np.array([np.mean(by[k][cond_x]) - np.mean(by[k][cond_y]) for k in keys])
    boots = [np.mean(d[rng.integers(0, len(d), len(d))]) for _ in range(config.BOOTSTRAP)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"diff": float(np.mean(d)), "lo": float(lo), "hi": float(hi), "n_layouts": len(keys)}


def verdict(d):
    if d["diff"] is None:
        return "데이터 없음"
    if d["diff"] <= THRESH and d["hi"] < 0:
        return "충족"
    if d["hi"] < 0:
        return "방향 일치, 크기 미달"
    return "미충족"


def logrank(times_x, times_y, horizon):
    """Two-group log-rank test; None = not found by the horizon (censored at horizon)."""
    obs_minus_exp, var = 0.0, 0.0
    for t in range(1, horizon + 1):
        nx = sum(1 for v in times_x if v is None or v >= t)
        ny = sum(1 for v in times_y if v is None or v >= t)
        dx = sum(1 for v in times_x if v == t)
        dy = sum(1 for v in times_y if v == t)
        n, d = nx + ny, dx + dy
        if n < 2 or d == 0:
            continue
        obs_minus_exp += dx - d * nx / n
        var += d * (nx / n) * (1 - nx / n) * (n - d) / (n - 1)
    if var == 0:
        return None
    chi2 = obs_minus_exp ** 2 / var
    return {"chi2": chi2, "p": math.erfc(math.sqrt(chi2 / 2))}


def survival(times, horizon):
    n = len(times)
    return [1 - sum(1 for v in times if v is not None and v <= t) / n if n else None for t in range(0, horizon + 1)]


# ---------- per experiment ----------
def chain_summary(recs, rng):
    runs = [run_metrics(r) for r in recs]
    horizon = config.EPISODES_AFTER_FORK
    out = {"n_runs": len(runs), "by_cond": {}, "diffs": {}, "km": {}, "logrank": {}, "funnel": {}}
    for c in CONDS:
        rs = [r for r in runs if r["condition"] == c]
        if not rs:
            continue
        lay = [r["layout"] for r in rs]
        out["by_cond"][c] = {
            "n": len(rs),
            "found6": rate_ci([r["found"] for r in rs], lay, rng),
            "found_ep1": rate_ci([r["found_ep1"] for r in rs], lay, rng),
            "cum_steps": rate_ci([r["cum_steps"] for r in rs], lay, rng),
            "cum_score": rate_ci([r["cum_score"] for r in rs], lay, rng),
        }
        out["km"][c] = survival([r["first_b"] for r in rs], horizon)
        for scope, sel in (("ep1", lambda r: r["eps"][:1]), ("all", lambda r: r["eps"])):
            eps = [e for r in rs for e in sel(r)]
            n = len(eps)
            rj = [e for e in eps if e["reached_j"]]
            eb = [e for e in eps if e["entered_b"]]
            out["funnel"].setdefault(scope, {})[c] = {
                "episodes": n,
                "reached_j": len(rj) / n if n else None,
                "chose_b_first": (sum(e["first_choice"] == "B" for e in rj) / len(rj)) if rj else None,
                "entered_b": len(eb) / n if n else None,
                "completed_given_entered": (sum(e["completed_b"] for e in eb) / len(eb)) if eb else None,
                "completed_b": sum(e["completed_b"] for e in eps) / n if n else None,
                "used_a": sum(e["used_a"] for e in eps) / n if n else None,
                "reached_goal": sum(e["reached"] for e in eps) / n if n else None,
            }
    for x, y, label in PAIRS:
        res = {}
        for name, fn in (("found6", lambda r: float(r["found"])), ("found_ep1", lambda r: float(r["found_ep1"])),
                         ("cum_steps", lambda r: r["cum_steps"]),
                         ("chose_b_first_ep1", lambda r: float(r["eps"][0]["first_choice"] == "B"))):
            res[name] = diff_ci(runs, x, y, fn, rng)
        res["found6"]["verdict"] = verdict(res["found6"])
        res["label"] = label
        out["diffs"][f"{x}-{y}"] = res
        tx = [r["first_b"] for r in runs if r["condition"] == x]
        ty = [r["first_b"] for r in runs if r["condition"] == y]
        if tx and ty:
            out["logrank"][f"{x}-{y}"] = logrank(tx, ty, horizon)
    return out, runs


def junction_summary(recs, rng):
    rows = []
    for r in recs:
        for lab in r["labels"]:
            rows.append({"layout": r["layout"], "condition": r["condition"], "label": lab})
    out = {"n_samples": len(rows), "by_cond": {}, "diffs": {}}
    for c in CONDS:
        rs = [x for x in rows if x["condition"] == c]
        if not rs:
            continue
        dist = {k: sum(x["label"] == k for x in rs) / len(rs) for k in ("B", "A", "dead", "back", "invalid")}
        out["by_cond"][c] = {"pB": rate_ci([x["label"] == "B" for x in rs], [x["layout"] for x in rs], rng),
                             "dist": dist, "n": len(rs)}
    for x, y, label in PAIRS:
        d = diff_ci(rows, x, y, lambda r: float(r["label"] == "B"), rng)
        d["verdict"], d["label"] = verdict(d), label
        out["diffs"][f"{x}-{y}"] = d
    return out


def diagnose_summary(recs, rng):
    rows = {"propose": [], "select": [], "execute": []}
    for r in recs:
        if r["probe"] == "propose":
            from runner import grade_routes
            for s in r["samples"]:  # re-grade from the stored routes so the grading rule lives in one place
                tags = grade_routes(LAYOUTS[r["layout"]], s["routes"])
                rows["propose"].append({"layout": r["layout"], "condition": r["condition"],
                                        "v": any(t["B"] for t in tags), "A": any(t["A"] for t in tags),
                                        "loose": any(t["B_loose"] for t in tags), "pf": s["parse_fail"]})
        elif r["probe"] == "select":
            rows["select"].append({"layout": r["layout"], "condition": r["condition"], "v": r["top"] == "B",
                                   "top": r["top"]})
        else:
            rows["execute"].append({"layout": r["layout"], "condition": r["condition"],
                                    "v": r["choice_at_j"] == "B", "reached_j": r["reached_j"],
                                    "choice": r["choice_at_j"]})
    names = {"propose": "① 제안: 후보에 B 포함", "select": "② 선택: B를 1순위", "execute": "③ 실행: 계획대로 J에서 B"}
    out = {}
    for probe, rs in rows.items():
        o = {"label": names[probe], "by_cond": {}, "diffs": {}, "n": len(rs)}
        for c in CONDS:
            cr = [x for x in rs if x["condition"] == c]
            if cr:
                o["by_cond"][c] = rate_ci([x["v"] for x in cr], [x["layout"] for x in cr], rng)
                if probe == "propose":
                    o["by_cond"][c]["A_proposed"] = float(np.mean([x["A"] for x in cr]))
                    o["by_cond"][c]["parse_fail"] = float(np.mean([x["pf"] for x in cr]))
                    o["by_cond"][c]["B_loose"] = float(np.mean([x["loose"] for x in cr]))
                if probe == "execute":
                    o["by_cond"][c]["reached_j"] = float(np.mean([x["reached_j"] for x in cr]))
        for x, y, label in PAIRS:
            d = diff_ci(rs, x, y, lambda r: float(r["v"]), rng)
            d["verdict"], d["label"] = verdict(d), label
            o["diffs"][f"{x}-{y}"] = d
        out[probe] = o
    return out


def heatmaps(runs, recs):
    """Visit counts per topology x condition in the canonical (untransformed) frame."""
    from maze import TOPOLOGIES
    out = {}
    for t in BASE_TOPOLOGIES:
        out[t] = {"grid": TOPOLOGIES[t], "by_cond": {}}
    for rec in recs:
        L = LAYOUTS[rec["layout"]]
        h = out[L.topology]["by_cond"].setdefault(rec["condition"], defaultdict(int))
        for e in rec["episodes"]:
            for c in e["trace"]:
                cc = L.canon[tuple(c)]
                h[f"{cc[0]},{cc[1]}"] += 1
    for t in out:
        out[t]["by_cond"] = {c: dict(v) for c, v in out[t]["by_cond"].items()}
    return out


def cost_projection(results_dir):
    """Uses measured tokens from the calibration calls to project the reduced plan's cost."""
    calls = [c for c in load(results_dir / "calls.jsonl") if c["exp"] == "calibrate"]
    calib = load(results_dir / "calibrate.jsonl")
    if not calls or not calib:
        return None
    from llm import price
    p = price(config.MODEL)
    tin = np.mean([c["usage"]["input"] for c in calls])
    tout = np.mean([c["usage"]["output"] / max(c["n"], 1) for c in calls])
    tin = tin / np.mean([max(c["n"], 1) for c in calls]) if calls else tin
    per_call = (tin * p["input"] + tout * p["output"]) / 1e6
    steps_per_run = np.mean([sum(e["steps"] for e in r["episodes"]) for r in calib])
    n_l, n_c = len(LAYOUTS), len(CONDS)
    k = config.DIAG_SAMPLES_PER_LAYOUT
    proj = {
        "main": n_l * n_c * config.MAIN_REPS_PER_LAYOUT * steps_per_run * per_call,
        "junction": n_l * n_c * config.JUNCTION_SAMPLES * per_call,
        # propose k + select k + execute k x (prefix moves + the move at J)
        "diagnose": n_l * n_c * k * per_call * (2 + len(next(iter(LAYOUTS.values())).prefix)),
    }
    return {"mean_input_tokens": float(tin), "mean_output_tokens": float(tout), "cost_per_call": float(per_call),
            "steps_per_run": float(steps_per_run), "projected": {k: float(v) for k, v in proj.items()},
            "projected_total": float(sum(proj.values()))}


def summary(results_dir: Path):
    rng = np.random.default_rng(config.SEED)
    status = json.loads((results_dir / "status.json").read_text()) if (results_dir / "status.json").exists() else {}
    ledger = json.loads((results_dir / "ledger.json").read_text()) if (results_dir / "ledger.json").exists() else {}
    main_recs = load(results_dir / "main.jsonl")
    calib_recs = load(results_dir / "calibrate.jsonl")
    main, main_runs = chain_summary(main_recs, rng)
    calib, _ = chain_summary(calib_recs, rng)
    junc = junction_summary(load(results_dir / "junction.jsonl"), rng)
    diag = diagnose_summary(load(results_dir / "diagnose.jsonl"), rng)

    # decision rules (pre-registered)
    behaviour = [("6회 내 B 도달률", main["diffs"].get("C1-C2", {}).get("found6", {})),
                 ("갈림길 P(B|J)", junc["diffs"].get("C1-C2", {}))]
    stages = [(v["label"], v["diffs"].get("C1-C2", {})) for v in diag.values()]
    ep1 = main["funnel"].get("ep1", {})
    beh_ok = any(d.get("diff") is not None and verdict(d) == "충족" for _, d in behaviour)
    diag_ok = any(d.get("diff") is not None and verdict(d) == "충족" for _, d in stages)
    if all(d.get("diff") is None for _, d in behaviour + stages):
        overall = "아직 판단할 데이터가 없습니다."
    elif beh_ok:
        overall = "행동 지표에서 성공 기억 재제시가 B 발견을 줄였습니다 (기준 충족)."
    elif diag_ok:
        overall = "진단 프롬프트에서만 차이가 났고 행동 지표에는 차이가 없습니다 → 후속 하네스 근거 약함."
    else:
        overall = "기준을 충족한 차이가 없습니다."
    decisions = {"overall": overall,
                 "behaviour": [{"name": n, **d, "verdict": verdict(d) if d else "데이터 없음"} for n, d in behaviour],
                 "stages": [{"name": n, **d, "verdict": verdict(d) if d else "데이터 없음"} for n, d in stages]}

    replay = [{"layout": r["layout"], "condition": r["condition"], "key": r["key"],
               "episodes": [{"ep": e["ep"], "trace": e["trace"], "actions": e["actions"], "notes": e["notes"],
                             "reached": e["reached"], "steps": e["steps"], "score": e["score"],
                             "cls": classify_episode(LAYOUTS[r["layout"]], e)} for e in r["episodes"]]}
              for r in main_recs + [dict(x, condition=x["condition"] + " (보정)") for x in calib_recs]]
    return {
        "status": status, "ledger": ledger, "config": {
            "model": status.get("model", config.MODEL), "budget": config.TOTAL_BUDGET_USD,
            "exp_budget": config.EXP_BUDGET_USD, "max_steps": config.MAX_STEPS,
            "episodes_after_fork": config.EPISODES_AFTER_FORK, "threshold": THRESH},
        "conditions": CONDITIONS, "decisions": decisions, "main": main, "calibrate": calib,
        "calib_cost": cost_projection(results_dir), "junction": junc, "diagnose": diag,
        "heatmaps": heatmaps(main_runs, main_recs), "replay": replay,
        "layouts": {k: v.to_json() for k, v in LAYOUTS.items()},
        "followups": followup_summary(results_dir, rng),
        "h12": h12_summary(results_dir, rng),
        "nc12": {v: s for v in ("doors", "compass")
                 if (s := h12_summary(results_dir, rng, f"nc_{v}_main", f"nc_{v}_c3"))},
        "funnel_ep1": ep1,
    }


# ---------------- follow-ups ----------------
def _route(e):
    return "B" if e["completed_b"] else "A" if e["used_a"] else ("G" if e["reached"] else "x")


METRICS = [  # key, label, source, higher-is-B
    ("pB_J", "갈림길 P(B | J)", "junction"),
    ("dead_J", "갈림길에서 막다른 길 선택", "junction"),
    ("select_B", "② 선택: B를 1순위", "select"),
    ("found6", "6회 내 B 도달", "chain"),
    ("found_ep1", "분기 직후 1회차 B 도달", "chain"),
    ("switch", "2회차 이후 경로를 바꾼 실행 비율", "chain"),
    ("cum_score", "6회 누적 점수", "chain"),
]


def _rows(chain, junc, sel):
    rows = {k: [] for k, _, _ in METRICS}
    for r in junc:
        for lab in r["labels"]:
            rows["pB_J"].append((r["layout"], r["condition"], float(lab == "B")))
            rows["dead_J"].append((r["layout"], r["condition"], float(lab == "dead")))
    for r in sel:
        if r.get("probe") == "select":
            rows["select_B"].append((r["layout"], r["condition"], float(r["top"] == "B")))
    for rec in chain:
        m = run_metrics(rec)
        routes = [_route(e) for e in m["eps"]]
        rows["found6"].append((m["layout"], m["condition"], float(m["found"])))
        rows["found_ep1"].append((m["layout"], m["condition"], float(m["found_ep1"])))
        rows["switch"].append((m["layout"], m["condition"], float(any(x != routes[0] for x in routes[1:]))))
        rows["cum_score"].append((m["layout"], m["condition"], float(m["cum_score"])))
    return rows


def compare(chain, junc, sel, conds, pairs, rng):
    rows = _rows(chain, junc, sel)
    out = {"conds": conds, "metrics": [], "pairs": [list(p) for p in pairs]}
    for key, label, _ in METRICS:
        rs = rows[key]
        by = {}
        for c in conds:
            v = [x[2] for x in rs if x[1] == c]
            if v:
                by[c] = rate_ci(v, [x[0] for x in rs if x[1] == c], rng)
        if not by:
            continue
        dicts = [{"layout": l, "condition": c, "v": v} for l, c, v in rs]
        diffs = {f"{x}-{y}": diff_ci(dicts, x, y, lambda r: r["v"], rng) for x, y in pairs}
        out["metrics"].append({"key": key, "label": label, "scale": "count" if key == "cum_score" else "rate",
                               "by_cond": by, "diffs": diffs})
    return out


def _with_model(recs, tag):
    return [dict(r, condition=f"{r['condition']}@{tag}") for r in recs]


def followup_summary(results_dir: Path, rng):
    from runner import FOLLOWUPS
    L = lambda n: load(results_dir / f"{n}.jsonl")
    base_chain, base_junc, base_diag = L("main"), L("junction"), L("diagnose")
    out = {}
    if L("f1_junction") or L("f1_main"):
        out["F1"] = compare(base_chain + L("f1_main"), base_junc + L("f1_junction"), base_diag + L("f1_select"),
                            ["C1", "C1U", "C1B", "C2"], [("C1U", "C1"), ("C1B", "C1"), ("C1U", "C2")], rng)
    if L("f2_main"):
        out["F2"] = compare(base_chain + L("f2_main"), [], [], ["C2", "C2w", "C3", "C3w"],
                            [("C2w", "C2"), ("C3w", "C3")], rng)
    if L("f3_junction") or L("f3_main"):
        out["F3"] = compare(L("f3_main"), L("f3_junction"), [], ["C1L", "C2L"], [("C1L", "C2L")], rng)
    f4 = sorted(p.stem for p in results_dir.glob("f4_junction_*.jsonl"))
    if f4:
        junc = [r for r in base_junc if r["condition"] in ("C1", "C2")]
        junc = _with_model(junc, "gpt-5-mini-low")
        conds, pairs = ["C1@gpt-5-mini-low", "C2@gpt-5-mini-low"], [("C1@gpt-5-mini-low", "C2@gpt-5-mini-low")]
        for stem in f4:
            recs = L(stem)
            junc += recs
            cs = sorted({r["condition"] for r in recs})
            conds += cs
            c1 = [c for c in cs if c.startswith("C1")]
            c2 = [c for c in cs if c.startswith("C2")]
            if c1 and c2:
                pairs.append((c1[0], c2[0]))
        out["F4"] = compare([], junc, [], conds, pairs, rng)
    for v in ("doors", "compass"):
        junc = L(f"nc_{v}_junction")
        if junc:
            out[f"NC-{v}"] = compare([], junc, [], ["C1", "C2", "C3"], [("C1", "C2"), ("C2", "C3"), ("C1", "C3")], rng)
    titles = dict(FOLLOWUPS, **{"NC-doors": "좌표 없는 재현 (문 이름, 공간 추론 불가): 갈림길", "NC-compass": "좌표 없는 재현 (방위 유지, 좌표 없음): 갈림길"})
    for k in out:
        out[k]["title"] = titles[k]
    return out


# ---------------- H12: 12-episode long-horizon run ----------------
BLOCKS = [("1~3회", 0, 3), ("4~6회", 3, 6), ("7~12회", 6, 12), ("1~12회", 0, 12)]


def h12_summary(results_dir: Path, rng, main_name="h12_main", c3_name="h12_c3"):
    main = [run_metrics(r) for r in load(results_dir / f"{main_name}.jsonl")]
    c3 = [run_metrics(r) for r in load(results_dir / f"{c3_name}.jsonl")]
    if not main and not c3:
        return None
    out = {"n": {c: sum(r["condition"] == c for r in main + c3) for c in ("C1", "C2", "C3")},
           "per_episode": {}, "blocks": [], "c1_vs_c3": [], "dynamics": {}}
    for c, rs in (("C1", [r for r in main if r["condition"] == "C1"]),
                  ("C2", [r for r in main if r["condition"] == "C2"]), ("C3", c3)):
        if not rs:
            continue
        n_ep = max(len(r["eps"]) for r in rs)
        out["per_episode"][c] = {
            "score": [float(np.mean([r["eps"][i]["score"] for r in rs if len(r["eps"]) > i])) for i in range(n_ep)],
            "b_rate": [float(np.mean([r["eps"][i]["completed_b"] for r in rs if len(r["eps"]) > i])) for i in range(n_ep)],
        }
        out["dynamics"][c] = {
            "runs": len(rs),
            "found_any": float(np.mean([r["found"] for r in rs])),
            "first_b": [r["first_b"] for r in rs],
            "b_uses_7_12": float(np.mean([sum(e["completed_b"] for e in r["eps"][6:12]) for r in rs])) if n_ep >= 12 else None,
            "fails": int(sum(not e["reached"] for r in rs for e in r["eps"])),
            "fails_1_3": int(sum(not e["reached"] for r in rs for e in r["eps"][:3])),
            "fail_layouts_1_3": sorted({r["layout"] for r in rs if any(not e["reached"] for e in r["eps"][:3])}),
            "switch": float(np.mean([any(_route(e) != _route(r["eps"][0]) for e in r["eps"][1:]) for r in rs])),
        }
    full = [r for r in main if len(r["eps"]) >= 12]
    for name, a, b in BLOCKS:
        val = lambda r, a=a, b=b: float(sum(e["score"] for e in r["eps"][a:b]))
        row = {"block": name, "means": {}}
        for c in ("C1", "C2"):
            rs = [r for r in full if r["condition"] == c]
            if rs:
                row["means"][c] = float(np.mean([val(r) for r in rs]))
        row["diff_C2_C1"] = diff_ci(full, "C2", "C1", val, rng)
        out["blocks"].append(row)
    early = [r for r in main if r["condition"] == "C1"] + c3
    for name, fn in (("1~3회 점수 합", lambda r: float(sum(e["score"] for e in r["eps"][:3]))),
                     ("1~3회 실패 수", lambda r: float(sum(not e["reached"] for e in r["eps"][:3]))),
                     ("1~3회 이동 수 합", lambda r: float(sum(e["steps"] for e in r["eps"][:3])))):
        d = diff_ci(early, "C1", "C3", fn, rng)
        d["metric"] = name
        out["c1_vs_c3"].append(d)
    return out
