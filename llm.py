"""OpenAI client with a hard budget cap, call logging, and a mock client for dry runs."""
from __future__ import annotations

import asyncio
import json
import os
import random
import re
import time
from pathlib import Path

import config


class BudgetExceeded(Exception):
    pass


class Ledger:
    """Tracks spend across processes via a JSON file; reserves worst-case cost before each call."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = asyncio.Lock()
        self.data = {"spent_usd": 0.0, "calls": 0, "by_exp": {}, "tokens": {"input": 0, "cached": 0, "output": 0}}
        if path.exists():
            self.data.update(json.loads(path.read_text()))
        self.reserved = 0.0

    def exp_spent(self, exp):
        return self.data["by_exp"].get(exp, {}).get("spent_usd", 0.0)

    async def reserve(self, exp, est):
        async with self.lock:
            cap = config.EXP_BUDGET_USD.get(exp, config.TOTAL_BUDGET_USD)
            if self.data["spent_usd"] + self.reserved + est > config.TOTAL_BUDGET_USD:
                raise BudgetExceeded(f"total cap ${config.TOTAL_BUDGET_USD}")
            if self.exp_spent(exp) + self.reserved + est > cap:
                raise BudgetExceeded(f"{exp} cap ${cap}")
            self.reserved += est

    async def settle(self, exp, est, cost, usage):
        async with self.lock:
            self.reserved -= est
            d = self.data
            d["spent_usd"] += cost
            d["calls"] += 1
            e = d["by_exp"].setdefault(exp, {"spent_usd": 0.0, "calls": 0})
            e["spent_usd"] += cost
            e["calls"] += 1
            for k in ("input", "cached", "output"):
                d["tokens"][k] += usage.get(k, 0)
            self.path.write_text(json.dumps(d, indent=1))


def price(model):
    for k, v in config.PRICES.items():
        if model.startswith(k):
            return v
    raise KeyError(f"no price for {model}; add it to config.PRICES")


def cost_of(model, usage):
    p = price(model)
    fresh = usage["input"] - usage["cached"]
    return (fresh * p["input"] + usage["cached"] * p["cached_input"] + usage["output"] * p["output"]) / 1e6


def parse_json(text: str):
    if text is None:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


class LLM:
    def __init__(self, results_dir: Path, mock: bool = False):
        self.mock = mock
        self.model = "mock" if mock else config.MODEL
        self.ledger = Ledger(results_dir / "ledger.json")
        self.log_path = results_dir / "calls.jsonl"
        self.sem = asyncio.Semaphore(config.CONCURRENCY)
        self.n_supported = True
        self._client = None
        self._logged_prompts = {}
        if not mock:
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(max_retries=4, timeout=90)

    def _estimate(self, system, user, n, max_tokens=None):
        model = config.MODEL
        in_tok = (len(system) + len(user)) / 3.5
        return cost_of(model, {"input": in_tok * n, "cached": 0,  # n>1 bills the prompt once per choice
                               "output": min(max_tokens or config.MAX_COMPLETION_TOKENS, 300 if not max_tokens else max_tokens // 2) * n})  # typical upper range; actual cost settles

    async def chat(self, exp: str, system: str, user: str, n: int = 1, tag: str = "", max_tokens: int | None = None) -> list[str]:
        """Returns n completions. Raises BudgetExceeded when the cap would be crossed."""
        async with self.sem:
            if self.mock:
                fail_after = int(os.environ.get("MOCK_QUOTA_AFTER", "0"))
                self._mock_calls = getattr(self, "_mock_calls", 0) + 1
                if fail_after and self._mock_calls > fail_after:
                    raise RuntimeError("Error code: 429 - insufficient_quota (mock)")
                outs = [mock_reply(user) for _ in range(n)]
                usage = {"input": int((len(system) + len(user)) / 3.5), "cached": 0, "output": 25 * n}
                cost = cost_of("gpt-5-mini", usage)
                await self.ledger.settle(exp, 0.0, cost, usage)
                self._log(exp, tag, system, user, outs, usage, cost, 0.0)
                return outs
            est = self._estimate(system, user, n, max_tokens)
            await self.ledger.reserve(exp, est)
            t0 = time.time()
            try:
                outs, usage = await self._call(system, user, n, max_tokens)
            except Exception:
                await self.ledger.settle(exp, est, 0.0, {})
                raise
            cost = cost_of(config.MODEL, usage)
            await self.ledger.settle(exp, est, cost, usage)
            self._log(exp, tag, system, user, outs, usage, cost, time.time() - t0)
            return outs

    async def _call(self, system, user, n, max_tokens=None):
        kw = dict(model=config.MODEL,
                  messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                  max_completion_tokens=max_tokens or config.MAX_COMPLETION_TOKENS,
                  response_format={"type": "json_object"}, store=False)
        if config.IS_REASONING_MODEL and config.REASONING_EFFORT:
            kw["reasoning_effort"] = config.REASONING_EFFORT
        import openai
        if n > 1 and self.n_supported:
            try:
                r = await self._create(kw, n=n)
                return [c.message.content for c in r.choices], _usage(r)
            except openai.BadRequestError as e:  # some models reject n>1: fall back to separate calls
                if getattr(e, "param", None) != "n" and "'n'" not in str(e):
                    raise
                self.n_supported = False
        outs, tot = [], {"input": 0, "cached": 0, "output": 0}
        rs = await asyncio.gather(*[self._create(kw) for _ in range(n)])
        for r in rs:
            outs.append(r.choices[0].message.content)
            for k, v in _usage(r).items():
                tot[k] += v
        return outs, tot

    async def _create(self, kw, **extra):
        """One API call; if the model rejects the configured reasoning_effort, retry once with 'low'."""
        import openai
        try:
            return await self._client.chat.completions.create(**kw, **extra)
        except openai.BadRequestError as e:
            if kw.get("reasoning_effort") and kw["reasoning_effort"] != "low" and "reasoning" in str(e).lower():
                kw["reasoning_effort"] = config.REASONING_EFFORT = "low"
                return await self._client.chat.completions.create(**kw, **extra)
            raise

    def _log(self, exp, tag, system, user, outs, usage, cost, dt):
        # full prompt text only for the first 30 calls per tag type (audit), otherwise just sizes
        kind = tag.split(":")[0]
        self._logged_prompts[kind] = self._logged_prompts.get(kind, 0) + 1
        rec = {"t": time.time(), "exp": exp, "tag": tag, "model": self.model, "n": len(outs),
               "usage": usage, "cost": cost, "latency": round(dt, 2), "outputs": outs}
        if self._logged_prompts[kind] <= 30:
            rec["prompt"] = user
        with self.log_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")


def _usage(r):
    u = r.usage
    cached = 0
    if getattr(u, "prompt_tokens_details", None) is not None:
        cached = getattr(u.prompt_tokens_details, "cached_tokens", 0) or 0
    return {"input": u.prompt_tokens, "cached": cached, "output": u.completion_tokens}


_rng = random.Random(0)


def mock_reply(user: str) -> str:
    """Random but well-formed replies. Used only to test the pipeline; it encodes no hypothesis."""
    if '"action"' in user:
        line = next((x for x in user.splitlines() if x.startswith(("CURRENT CELL", "CURRENT ROOM"))), "")
        opts = re.findall(r"(north|south|east|west|door [A-D]) ->", line) or ["north"]
        return json.dumps({"action": _rng.choice(opts), "note": "mock"})
    if '"routes"' in user:
        routes = ["".join(_rng.choice("NESW") for _ in range(_rng.randint(6, 12))) for _ in range(_rng.randint(1, 4))]
        return json.dumps({"routes": routes, "first": 0})
    if '"ranking"' in user:
        r = ["R1", "R2", "R3"]
        _rng.shuffle(r)
        return json.dumps({"ranking": r, "note": "mock"})
    return "{}"
