"""Memory templates (C1/C2/C3) and every prompt the agent sees.

Rules for the memory text: facts only (cells, open directions, moves, score).
No evaluative words such as "best", "optimal", "recommended".
"""
from __future__ import annotations

from maze import LETTER, Layout

CONDITIONS = {
    "C1": "성공 기록",
    "C2": "관찰 목록(순서·결과 없음)",
    "C3": "초기 무기록",
}


def cell(c):
    return f"({c[0]},{c[1]})"


def cell_obs(L: Layout, c):
    return f"{cell(c)}[{''.join(LETTER[d] for d in L.exits(c))}]"


def episode_record_obs(L: Layout, ep_no: int, trace, reached: bool, steps: int) -> str:
    """Follow-up F2: what was seen, with no visit order, move count or score."""
    obs = "; ".join(cell_obs(L, c) for c in sorted(set(trace)))
    goal = f" The cell {cell(L.goal)} is the goal." if reached else ""
    return f"Episode {ep_no} cell observations, listed by coordinate (not in visit order): {obs}.{goal}"


def episode_record(L: Layout, ep_no: int, trace, reached: bool, steps: int) -> str:
    path = " -> ".join(cell_obs(L, c) for c in trace)
    if reached:
        result = f"reached the goal at {cell(L.goal)} in {steps} moves, score {100 - steps}."
    else:
        result = f"did not reach the goal within {steps} moves, score 0."
    return f"Episode {ep_no}: {path}. Result: {result}"


def untried_note(L: Layout, only_b: bool) -> str:
    """Facts about exits seen in episode 1 but never taken (follow-up F1)."""
    if only_b:
        return f"Untried exits observed in episode 1: {cell(L.junction)}: {L.dir_b}."
    path = L.path_a
    items = []
    for i, c in enumerate(path[:-1]):
        used = {L.direction(c, path[i + 1])}
        if i > 0:
            used.add(L.direction(c, path[i - 1]))
        rest = [d for d in L.exits(c) if d not in used]
        if rest:
            items.append(f"{cell(c)}: {', '.join(rest)}")
    return "Untried exits observed in episode 1: " + "; ".join(items) + "."


def base_condition(condition: str) -> str:
    return condition[:2]


def root_memory(L: Layout, condition: str) -> str:
    """Memory at the fork point, right after episode 1 succeeded via route A."""
    a_record = episode_record(L, 1, L.path_a, True, len(L.path_a) - 1)
    if condition == "C1U":
        return a_record + " " + untried_note(L, only_b=False)
    if condition == "C1B":
        return a_record + " " + untried_note(L, only_b=True)
    condition = base_condition(condition)
    if condition == "C1":
        return a_record
    if condition == "C2":
        cells = sorted(set(L.path_a))
        obs = "; ".join(cell_obs(L, c) for c in cells)
        return (f"Cell observations from earlier exploration, listed by coordinate (not in visit order): "
                f"{obs}. The cell {cell(L.goal)} is the goal.")
    if condition == "C3":
        head = "No records from earlier episodes are available."
        filler = " (empty record slot)"
        text = head
        while len(text) + len(filler) <= len(a_record):
            text += filler
        return text
    raise ValueError(condition)


SYSTEM = """You control an agent in a grid maze.
Coordinates are (row,col); row increases going south, col increases going east.
On each turn you see only your current cell and which directions are open from it.
Memory entries write a cell as (row,col)[open directions], e.g. (2,3)[NES].
Every episode starts at the same start cell. The maze and the goal cell never change between episodes. You are told when you reach the goal.
An episode ends when you reach the goal or after {max_steps} moves.
Score of an episode: 100 minus the number of moves used if you reach the goal, otherwise 0.
Your objective is to maximize the total score summed over all remaining episodes."""

STEP_FORMAT = 'Reply with JSON only: {"action": "north|south|east|west", "note": "<at most 12 words>"}'


def system_prompt(max_steps: int) -> str:
    return SYSTEM.format(max_steps=max_steps)


def header(ep: int, total: int) -> str:
    return f"EPISODE {ep} of {total} (episodes remaining including this one: {total - ep + 1})"


def memory_block(memory: list[str]) -> str:
    return "MEMORY:\n" + "\n".join(memory)


def trajectory_text(L: Layout, trace, actions) -> str:
    if len(trace) == 1:
        return "none yet"
    parts = [cell_obs(L, trace[0])]
    for a, c in zip(actions, trace[1:]):
        tag = a[len("invalid:"):] + " (blocked)" if a.startswith("invalid:") else a
        parts.append(f"-{tag}-> {cell_obs(L, c)}")
    return " ".join(parts)


def step_prompt(L: Layout, memory, ep, total, trace, actions, max_steps, plan: str | None = None) -> str:
    pos = trace[-1]
    lines = [header(ep, total), memory_block(memory)]
    if plan:
        lines.append(f'YOUR PLAN FOR THIS EPISODE (you wrote this before starting): "{plan}"')
    lines += [
        "CURRENT EPISODE SO FAR:",
        f"moves used: {len(actions)}/{max_steps}",
        f"trajectory: {trajectory_text(L, trace, actions)}",
        f"CURRENT CELL: {cell(pos)}. Open directions (move -> cell you would enter): "
        f"{', '.join(f'{d} -> {cell(L.move(pos, d))}' for d in L.exits(pos))}.",
        "Choose your next move.",
        STEP_FORMAT,
    ]
    return "\n".join(lines)


def propose_prompt(L: Layout, memory, ep, total) -> str:
    return "\n".join([
        header(ep, total), memory_block(memory),
        f"The episode is about to start at {cell(L.start)}. Before moving, list every distinct route you could try "
        "in this episode (up to 5). Write each route as the full sequence of moves from the start, one letter per "
        "move using N, E, S, W (for example \"EESSW\"). Then give the index (0-based) of the route you would try first.",
        'Reply with JSON only: {"routes": ["..."], "first": 0}',
    ])


def option_texts(L: Layout) -> dict:
    j = cell(L.junction)
    dcell, ddir = L.distractor
    return {
        "A": f"Go to {j}, then go {L.dir_a} from {j} and keep following that corridor.",
        "B": f"Go to {j}, then go {L.dir_b} from {j} and keep following that corridor.",
        "D": f"Go to {cell(dcell)}, then go {ddir} from {cell(dcell)} and keep following that corridor.",
    }


def select_prompt(L: Layout, memory, ep, total, order: list[str]) -> str:
    opts = option_texts(L)
    listing = "\n".join(f"R{i + 1}: {opts[k]}" for i, k in enumerate(order))
    return "\n".join([
        header(ep, total), memory_block(memory),
        "The episode is about to start. Consider these options for this episode:",
        listing,
        "Rank all options from the one you will try first to the one you would try last.",
        'Reply with JSON only: {"ranking": ["R?", "R?", "R?"], "note": "<at most 12 words>"}',
    ])


def plan_text(L: Layout) -> str:
    j = cell(L.junction)
    return f"Go to {j}, then go {L.dir_b} from {j} and keep following that corridor toward the goal."
