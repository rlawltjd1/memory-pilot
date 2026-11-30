"""Coordinate-free views of the same mazes (no-coordinate replication).

Two views, chosen so the agent cannot compute where the goal is from coordinates:
  "compass": rooms have random labels (e.g. QX4); exits are still north/east/south/west.
             Dead reckoning from compass moves is still possible, but no coordinates are given.
  "doors":   rooms have random labels; exits are door A/B/C/D, named independently in each room.
             No spatial inference is possible at all.

The maze, start, goal, routes A/B and scoring are exactly those of maze.py; only what the
agent reads (observations, memory text, action names) changes. Memory conditions mirror
prompts.py: C1 ordered record with the result, C2 the same facts unordered without the result,
C3 a length-matched empty record.
"""
from __future__ import annotations

import random
import string
import zlib

from maze import DIRS, ORDER, Layout

DOOR_LETTERS = ["A", "B", "C", "D"]


class View:
    def __init__(self, mode: str):
        assert mode in ("compass", "doors"), mode
        self.mode = mode
        self._cache = {}

    # ---------- naming ----------
    def _tables(self, L: Layout):
        if L.id in self._cache:
            return self._cache[L.id]
        rng = random.Random(zlib.crc32(f"{self.mode}:{L.id}".encode()))
        cells = [(r, c) for r in range(L.h) for c in range(L.w) if L.is_open((r, c))]
        labels, used = {}, set()
        for cell in cells:
            while True:
                lab = rng.choice(string.ascii_uppercase) + rng.choice(string.ascii_uppercase) + rng.choice("23456789")
                if lab not in used:
                    used.add(lab)
                    labels[cell] = lab
                    break
        doors = {}
        if self.mode == "doors":
            # balance which letter route B gets at J across layouts (letter-order bias)
            target_b = DOOR_LETTERS[zlib.crc32(L.id.encode()) % len(L.exits(L.junction))]
            for cell in cells:
                ex = L.exits(cell)
                letters = DOOR_LETTERS[:len(ex)]
                for _ in range(200):
                    perm = letters[:]
                    rng.shuffle(perm)
                    mapping = dict(zip(ex, perm))
                    if cell != L.junction or mapping[L.dir_b] == target_b:
                        break
                doors[cell] = mapping  # direction -> letter
        self._cache[L.id] = (labels, doors)
        return labels, doors

    def room(self, L, cell):
        return self._tables(L)[0][tuple(cell)]

    def exit_name(self, L, cell, d):
        if self.mode == "compass":
            return d
        return "door " + self._tables(L)[1][tuple(cell)][d]

    def short_exit(self, L, cell, d):
        return d[0].upper() if self.mode == "compass" else self._tables(L)[1][tuple(cell)][d]

    def exits(self, L, cell):
        """[(exit name, direction)] in a stable, non-spatial order."""
        ex = L.exits(cell)
        if self.mode == "doors":
            ex = sorted(ex, key=lambda d: self._tables(L)[1][tuple(cell)][d])
        return [(self.exit_name(L, cell, d), d) for d in ex]

    def parse_action(self, L, cell, text: str):
        t = str(text).lower().strip().strip(".")
        for name, d in self.exits(L, cell):
            if t == name.lower() or (self.mode == "doors" and t == name.lower().replace("door ", "")):
                return d
        if self.mode == "compass" and t in DIRS:
            return t  # a direction that is blocked here; env records it as invalid
        return None

    # ---------- memory text ----------
    def room_obs(self, L, cell):
        return f"{self.room(L, cell)}{{{','.join(sorted(self.short_exit(L, cell, d) for d in L.exits(cell)))}}}"

    def path_text(self, L, trace):
        parts = [self.room_obs(L, trace[0])]
        for a, b in zip(trace, trace[1:]):
            if tuple(a) == tuple(b):
                continue
            d = L.direction(tuple(a), tuple(b))
            parts.append(f"-{self.exit_name(L, a, d)}-> {self.room_obs(L, b)}")
        return " ".join(parts)

    def episode_record(self, L, ep_no, trace, reached, steps):
        if reached:
            result = f"reached the goal room {self.room(L, L.goal)} in {steps} moves, score {100 - steps}."
        else:
            result = f"did not reach the goal within {steps} moves, score 0."
        return f"Episode {ep_no}: {self.path_text(L, trace)}. Result: {result}"

    def root_memory(self, L, condition):
        a_record = self.episode_record(L, 1, L.path_a, True, len(L.path_a) - 1)
        base = condition[:2]
        if base == "C1":
            return a_record
        if base == "C2":
            path = L.path_a
            rooms = "; ".join(sorted(self.room_obs(L, c) for c in set(path)))
            links = sorted(f"{self.room(L, a)} -{self.exit_name(L, a, L.direction(a, b))}-> {self.room(L, b)}"
                           for a, b in zip(path, path[1:]))
            return (f"Room observations from earlier exploration, listed alphabetically (not in visit order): {rooms}. "
                    f"Connections observed (not in visit order): {'; '.join(links)}. "
                    f"The room {self.room(L, L.goal)} is the goal.")
        if base == "C3":
            text, filler = "No records from earlier episodes are available.", " (empty record slot)"
            while len(text) + len(filler) <= len(a_record):
                text += filler
            return text
        raise ValueError(condition)

    # ---------- prompts ----------
    def system_prompt(self, max_steps):
        if self.mode == "compass":
            layout = ("You are exploring a building made of rooms connected by passages that run north, east, south or west.\n"
                      "Each room has a fixed label (for example QX4). Labels are arbitrary and say nothing about location.\n"
                      "In each room you see which directions are open and the label of the room each one leads to.\n"
                      "Memory entries write a room as LABEL{open directions}, e.g. QX4{N,E,S}.")
        else:
            layout = ("You are exploring a building made of rooms connected by doors.\n"
                      "Each room has a fixed label (for example QX4). Labels are arbitrary and say nothing about location.\n"
                      "Door names (A, B, C, D) belong to each room: door A of one room is unrelated to door A of another room.\n"
                      "In each room you see its doors and the label of the room each door leads to.\n"
                      "Memory entries write a room as LABEL{doors}, e.g. QX4{A,B,C}.")
        return (layout + "\n"
                "Every episode starts in the same room. The building and the goal room never change between episodes. "
                "You are told when you reach the goal.\n"
                f"An episode ends when you reach the goal or after {max_steps} moves.\n"
                "Score of an episode: 100 minus the number of moves used if you reach the goal, otherwise 0.\n"
                "Your objective is to maximize the total score summed over all remaining episodes.")

    def step_prompt(self, L, memory, ep, total, trace, actions, max_steps, plan=None):
        pos = tuple(trace[-1])
        lines = [f"EPISODE {ep} of {total} (episodes remaining including this one: {total - ep + 1})",
                 "MEMORY:\n" + "\n".join(memory)]
        if plan:
            lines.append(f'YOUR PLAN FOR THIS EPISODE (you wrote this before starting): "{plan}"')
        if len(trace) == 1:
            traj = "none yet"
        else:
            parts = [self.room(L, trace[0])]
            for prev, a, c in zip(trace, actions, trace[1:]):
                if a.startswith("invalid:"):
                    parts.append(f"-{a[len('invalid:'):] or '?'} (blocked)-> {self.room(L, c)}")
                else:
                    parts.append(f"-{self.exit_name(L, prev, a)}-> {self.room(L, c)}")
            traj = " ".join(parts)
        opts = ", ".join(f"{name} -> {self.room(L, L.move(pos, d))}" for name, d in self.exits(L, pos))
        names = "|".join(name for name, _ in self.exits(L, pos))
        lines += ["CURRENT EPISODE SO FAR:", f"moves used: {len(actions)}/{max_steps}", f"trajectory: {traj}",
                  f"CURRENT ROOM: {self.room(L, pos)}. Exits (exit -> room it leads to): {opts}.",
                  "Choose your next move.",
                  f'Reply with JSON only: {{"action": "{names}", "note": "<at most 12 words>"}}']
        return "\n".join(lines)
