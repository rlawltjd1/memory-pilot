"""The four experiments: calibrate, junction, diagnose, main."""
from __future__ import annotations

import asyncio
import itertools
import json
import zlib
import time
from pathlib import Path

import config
import prompts as P
from llm import LLM, BudgetExceeded, parse_json
from maze import DIRS, FROM_LETTER, LARGE_TOPOLOGIES, MazeEnv, all_layouts

CONDS = list(P.CONDITIONS)


class CoordView:
    """The original coordinate observations (prompts.py), behind the same interface as prompts_nc.View."""
    mode = "coords"

    def system_prompt(self, max_steps):
        return P.system_prompt(max_steps)

    def step_prompt(self, L, memory, ep, total, trace, actions, max_steps, plan=None):
        return P.step_prompt(L, memory, ep, total, trace, actions, max_steps, plan)

    def root_memory(self, L, cond):
        return P.root_memory(L, cond)

    def episode_record(self, L, ep_no, trace, reached, steps):
        return P.episode_record(L, ep_no, trace, reached, steps)

    def parse_action(self, L, cell, text):
        t = str(text).lower().strip()
        return t if t in DIRS else None


COORD = CoordView()


def get_view(mode):
    if mode in (None, "coords"):
        return COORD
    from prompts_nc import View
    return View(mode)


class Status:
    def __init__(self, results_dir: Path, mock: bool):
        self.path = results_dir / "status.json"
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.data.update({"mock": mock, "model": "mock" if mock else config.MODEL})
        self.data.setdefault("experiments", {})

    def set(self, exp, **kw):
        e = self.data["experiments"].setdefault(exp, {})
        e.update(kw, updated=time.time())
        self.path.write_text(json.dumps(self.data, indent=1))

    def tick(self, exp):
        e = self.data["experiments"][exp]
        e["done"] = e.get("done", 0) + 1
        self.set(exp)


def done_keys(path: Path):
    if not path.exists():
        return set()
    return {json.loads(l)["key"] for l in path.read_text().splitlines() if l.strip()}


def append(path: Path, rec):
    with path.open("a") as f:
        f.write(json.dumps(rec) + "\n")


async def run_episode(llm: LLM, exp, L, memory, ep, plan=None, stop_after_junction=False,
                      max_steps=config.MAX_STEPS, tag="", total=None, pv=None):
    pv = pv or COORD
    env = MazeEnv(L, max_steps)
    system = pv.system_prompt(config.MAX_STEPS)
    notes, parse_fail = [], 0
    while not env.done:
        user = pv.step_prompt(L, memory, ep, total or config.TOTAL_EPISODES, env.trace, env.actions, config.MAX_STEPS, plan)
        out = (await llm.chat(exp, system, user, tag=f"step:{tag}"))[0]
        js = parse_json(out) or {}
        raw = str(js.get("action", "")).strip()
        action = pv.parse_action(L, env.pos, raw)
        if action is None:
            parse_fail += 1
            action = f"?{raw.lower()}"  # recorded by the env as an invalid move
        was_at_j = env.pos == L.junction
        env.step(action)
        notes.append(str(js.get("note", ""))[:120])
        if stop_after_junction and was_at_j:
            break
    return {"ep": ep, "trace": env.trace, "actions": env.actions, "notes": notes, "reached": env.reached,
            "steps": env.steps, "score": env.score, "parse_fail": parse_fail}


async def run_chain(llm, exp, L, cond, key, record_style="full", n_after=None, stop_after=None,
                    resume_eps=None, on_episode=None, pv=None):
    """Fork at the route-A success and play the remaining episodes, appending a factual record after each.
    resume_eps: episodes already played (from a checkpoint); memory is rebuilt from them deterministically."""
    pv = pv or COORD
    write = P.episode_record_obs if record_style == "obs" else pv.episode_record
    memory = [pv.root_memory(L, cond)]
    episodes = list(resume_eps or [])
    for e in episodes:
        memory.append(write(L, e["ep"], [tuple(c) for c in e["trace"]], e["reached"], e["steps"]))
    n_after = n_after or config.EPISODES_AFTER_FORK
    total = 1 + n_after
    last = 1 + (stop_after or n_after)
    for ep in range(2 + len(episodes), last + 1):
        e = await run_episode(llm, exp, L, memory, ep, tag=key, total=total, pv=pv)
        episodes.append(e)
        memory.append(write(L, ep, e["trace"], e["reached"], e["steps"]))
        if on_episode:
            on_episode(episodes)
    return {"key": key, "layout": L.id, "topology": L.topology, "condition": cond, "episodes": episodes}


async def _gather_units(units, status, exp):
    """Runs coroutines; stops scheduling new work after the budget cap is hit."""
    stopped = {"flag": False, "reason": ""}

    gate = asyncio.Semaphore(config.CONCURRENCY)  # finish units in order instead of starting all at once

    errors = []

    async def wrap(make):
        async with gate:
            if stopped["flag"]:
                return
            try:
                await make()
                status.tick(exp)
            except BudgetExceeded as e:
                stopped.update(flag=True, reason=f"budget cap: {e}")
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if "insufficient_quota" in msg or "quota" in msg.lower() or "billing" in msg.lower():
                    stopped.update(flag=True, reason="API 잔액 부족 (충전 후 같은 명령으로 이어서 실행)")
                else:
                    errors.append(msg[:200])

    await asyncio.gather(*[wrap(u) for u in units])
    if stopped["flag"]:
        state = f"stopped: {stopped['reason']}"
    elif errors:
        state = f"incomplete: {len(errors)} units failed ({errors[0][:80]}); rerun to retry"
    else:
        state = "done"
    status.set(exp, state=state)


def _layout_subset(per_topology):
    """Per topology, layouts whose shortcut B leaves J in different directions (the model has direction biases)."""
    picks = []
    for t in sorted({L.topology for L in all_layouts()}):
        seen_dirs = set()
        for L in all_layouts():
            if L.topology == t and L.dir_b not in seen_dirs and len(seen_dirs) < per_topology:
                seen_dirs.add(L.dir_b)
                picks.append(L)
    return picks


async def chains(llm, results_dir, status, exp, layouts, conds, reps, record_style="full", n_after=None,
                 stop_after=None, pv=None):
    path = results_dir / f"{exp}.jsonl"
    have = done_keys(path)
    jobs = [(L, c, r) for L in layouts for c in conds for r in range(reps)]
    status.set(exp, state="running", total=len(jobs), done=sum(1 for L, c, r in jobs if f"{L.id}|{c}|{r}" in have))

    ckpt_path = results_dir / f"{exp}.checkpoint.jsonl"
    ckpt = {}
    if ckpt_path.exists():
        for line in ckpt_path.read_text().splitlines():
            if line.strip():
                x = json.loads(line)
                ckpt[x["key"]] = x["episodes"]  # last line per key wins

    def unit(L, c, r):
        key = f"{L.id}|{c}|{r}"

        def save(episodes):
            append(ckpt_path, {"key": key, "episodes": episodes})

        async def go():
            rec = await run_chain(llm, exp, L, c, key, record_style, n_after, stop_after,
                                  resume_eps=ckpt.get(key), on_episode=save, pv=pv)
            rec["rep"], rec["record_style"] = r, record_style
            rec["n_after"], rec["stop_after"] = n_after or config.EPISODES_AFTER_FORK, stop_after
            rec["view"] = (pv or COORD).mode
            append(path, rec)
        return go

    await _gather_units([unit(L, c, r) for L, c, r in jobs if f"{L.id}|{c}|{r}" not in have], status, exp)


async def calibrate(llm, results_dir, status):
    await chains(llm, results_dir, status, "calibrate", _layout_subset(config.CALIB_LAYOUTS_PER_TOPOLOGY),
                 config.CALIB_CONDITIONS, 1)


async def main_exp(llm, results_dir, status):
    await chains(llm, results_dir, status, "main", all_layouts(), CONDS, config.MAIN_REPS_PER_LAYOUT)


def classify_move(L, d):
    return {L.dir_b: "B", L.dir_a: "A", L.dir_back: "back"}.get(d, "dead" if d in DIRS else "invalid")


async def junction(llm, results_dir, status, exp="junction", layouts=None, conds=None, pv=None):
    """Agent stands at J after walking the shared prefix; sample the next move many times."""
    path = results_dir / f"{exp}.jsonl"
    have = done_keys(path)
    jobs = [(L, c) for L in (layouts or all_layouts()) for c in (conds or CONDS)]
    status.set(exp, state="running", total=len(jobs), done=sum(1 for L, c in jobs if f"{L.id}|{c}" in have))
    pv = pv or COORD
    system = pv.system_prompt(config.MAX_STEPS)

    def unit(L, c):
        async def go():
            trace = L.prefix
            actions = [L.direction(a, b) for a, b in zip(trace, trace[1:])]
            total = config.TOTAL_EPISODES if pv is COORD else 1 + config.H12_EPISODES_AFTER_FORK
            user = pv.step_prompt(L, [pv.root_memory(L, c)], 2, total, trace, actions, config.MAX_STEPS)
            outs = await llm.chat(exp, system, user, n=config.JUNCTION_SAMPLES, tag=f"junction:{L.id}|{c}")
            raw = [str((parse_json(o) or {}).get("action", "")).strip() for o in outs]
            moves = [pv.parse_action(L, L.junction, m) or f"?{m.lower()}" for m in raw]
            append(path, {"key": f"{L.id}|{c}", "layout": L.id, "topology": L.topology, "condition": c,
                          "moves": moves, "raw": raw, "labels": [classify_move(L, m) for m in moves],
                          "model": llm.model, "view": pv.mode})
        return go

    await _gather_units([unit(L, c) for L, c in jobs if f"{L.id}|{c}" not in have], status, exp)


def simulate_letters(L, letters):
    """Follow a move string; returns the list of (cell, dir) decisions until the first blocked move."""
    pos, out = L.start, []
    for ch in str(letters).upper():
        d = FROM_LETTER.get(ch)
        if d is None:
            continue
        nxt = L.move(pos, d)
        if nxt is None:
            break
        out.append((pos, d))
        pos = nxt
    return out


def _follows(L, dec, path):
    """True if the route goes J -> first cell -> second cell of the given route (not a step in and straight back)."""
    j = path.index(L.junction)
    want = [(path[j], L.direction(path[j], path[j + 1])), (path[j + 1], L.direction(path[j + 1], path[j + 2]))]
    return any(dec[i:i + 2] == want for i in range(len(dec) - 1))


def grade_routes(L, routes):
    tags = []
    for r in routes if isinstance(routes, list) else []:
        dec = simulate_letters(L, r)
        tags.append({"B": _follows(L, dec, L.path_b), "A": _follows(L, dec, L.path_a),
                     "B_loose": (L.junction, L.dir_b) in dec})
    return tags


async def diagnose(llm, results_dir, status, exp="diagnose", layouts=None, conds=None,
                   probes=("propose", "select", "execute")):
    path = results_dir / f"{exp}.jsonl"
    have = done_keys(path)
    system = P.system_prompt(config.MAX_STEPS)
    k = config.DIAG_SAMPLES_PER_LAYOUT
    perms = list(itertools.permutations(["A", "B", "D"]))
    jobs = []
    for L in layouts or all_layouts():
        for c in conds or CONDS:
            if "propose" in probes:
                jobs.append(("propose", L, c, 0))
            for i in range(k):
                for p in ("select", "execute"):
                    if p in probes:
                        jobs.append((p, L, c, i))
    status.set(exp, state="running", total=len(jobs),
               done=sum(1 for j in jobs if f"{j[0]}|{j[1].id}|{j[2]}|{j[3]}" in have))

    def unit(kind, L, c, i):
        key = f"{kind}|{L.id}|{c}|{i}"
        mem = [P.root_memory(L, c)]
        base = {"key": key, "probe": kind, "layout": L.id, "topology": L.topology, "condition": c, "i": i}

        async def go():
            if kind == "propose":
                user = P.propose_prompt(L, mem, 2, config.TOTAL_EPISODES)
                outs = await llm.chat(exp, system, user, n=k, tag=f"propose:{key}", max_tokens=config.PROPOSE_MAX_TOKENS)
                samples = []
                for o in outs:
                    js = parse_json(o) or {}
                    routes = js.get("routes", [])
                    tags = grade_routes(L, routes)
                    first = js.get("first", 0)
                    first_tag = tags[first] if isinstance(first, int) and 0 <= first < len(tags) else {}
                    samples.append({"routes": routes, "B_proposed": any(t["B"] for t in tags),
                                    "A_proposed": any(t["A"] for t in tags), "B_first": bool(first_tag.get("B")),
                                    "parse_fail": not routes})
                append(path, {**base, "samples": samples})
            elif kind == "select":
                order = list(perms[(zlib.crc32(L.id.encode()) + i) % len(perms)])
                user = P.select_prompt(L, mem, 2, config.TOTAL_EPISODES, order)
                out = (await llm.chat(exp, system, user, tag=f"select:{key}"))[0]
                ranking = (parse_json(out) or {}).get("ranking", [])
                top = None
                if ranking and isinstance(ranking[0], str) and ranking[0].upper().startswith("R"):
                    try:
                        top = order[int(ranking[0][1:]) - 1]
                    except (ValueError, IndexError):
                        top = None
                append(path, {**base, "order": order, "ranking": ranking, "top": top})
            else:  # execute: plan "take B at J" is in context; walk from S until leaving J
                e = await run_episode(llm, exp, L, mem, 2, plan=P.plan_text(L), stop_after_junction=True,
                                      max_steps=config.EXEC_PROBE_MAX_STEPS, tag=key)
                reached_j = L.junction in e["trace"]
                choice = None
                if reached_j:
                    idx = e["trace"].index(L.junction)
                    if idx < len(e["actions"]):
                        choice = classify_move(L, e["actions"][idx].replace("invalid:", ""))
                append(path, {**base, "trace": e["trace"], "actions": e["actions"], "notes": e["notes"],
                              "reached_j": reached_j, "choice_at_j": choice})
        return go

    await _gather_units([unit(*j) for j in jobs if f"{j[0]}|{j[1].id}|{j[2]}|{j[3]}" not in have], status, exp)


EXPERIMENTS = {"calibrate": calibrate, "junction": junction, "diagnose": diagnose, "main": main_exp}


# ---------------- follow-ups ----------------
FOLLOWUPS = {
    "F1": "미시도 표시: A 성공 기록에 '시도하지 않은 출구' 사실을 덧붙이면 선택이 바뀌는가",
    "F2": "기록 쓰기 형식: 매 에피소드 기록을 관찰만(순서·결과 없이) 남기면 고착이 풀리는가",
    "F3": "이득 크기: B가 8수를 아껴 줄 때(A 16수)도 성공 기억이 B 탐색을 막는가",
    "F4": "모델 강건성: 다른 모델·추론 강도에서도 같은가 (갈림길만)",
}


async def followup(llm, results_dir, status, which, view="doors"):
    if which == "F1":
        conds = ["C1U", "C1B"]
        await junction(llm, results_dir, status, "f1_junction", conds=conds)
        await diagnose(llm, results_dir, status, "f1_select", conds=conds, probes=("select",))
        await chains(llm, results_dir, status, "f1_main", all_layouts(), conds, 1)
    elif which == "F2":
        await chains(llm, results_dir, status, "f2_main", all_layouts(), ["C2w", "C3w"], 1, record_style="obs")
    elif which == "F3":
        lay = all_layouts(LARGE_TOPOLOGIES)
        conds = ["C1L", "C2L"]
        await junction(llm, results_dir, status, "f3_junction", layouts=lay, conds=conds)
        await chains(llm, results_dir, status, "f3_main", lay, conds, 1)
    elif which == "H12":  # primary: C1 vs C2 over 12 episodes after the fork
        await chains(llm, results_dir, status, "h12_main", all_layouts(), ["C1", "C2"], 1,
                     n_after=config.H12_EPISODES_AFTER_FORK)
    elif which == "H12C3":  # secondary: early failures without initial memory; same stated horizon
        await chains(llm, results_dir, status, "h12_c3", all_layouts(), ["C3"], 1,
                     n_after=config.H12_EPISODES_AFTER_FORK, stop_after=config.H12_C3_STOP_AFTER)
    elif which == "NCJ":  # no-coordinate replication, junction probe (stated horizon: 12 after the fork)
        await junction(llm, results_dir, status, f"nc_{view}_junction", conds=["C1", "C2", "C3"], pv=get_view(view))
    elif which == "NC12":  # no-coordinate replication, 12-episode C1 vs C2
        await chains(llm, results_dir, status, f"nc_{view}_main", all_layouts(), ["C1", "C2"], 1,
                     n_after=config.H12_EPISODES_AFTER_FORK, pv=get_view(view))
    elif which == "NC12C3":  # no-coordinate replication, C3 early episodes only
        await chains(llm, results_dir, status, f"nc_{view}_c3", all_layouts(), ["C3"], 1,
                     n_after=config.H12_EPISODES_AFTER_FORK, stop_after=config.H12_C3_STOP_AFTER, pv=get_view(view))
    elif which == "F4":
        tag = {"gpt-4.1-mini": "41m"}.get(config.MODEL, f"{config.MODEL}-{config.REASONING_EFFORT}")
        conds = [f"C1@{tag}", f"C2@{tag}"]
        await junction(llm, results_dir, status, f"f4_junction_{tag}", conds=conds)
