"""Maze layouts, symmetry transforms, route extraction and the environment.

Canonical layouts use these symbols:
  '#' wall, '.' open, 'S' start, 'G' goal, 'J' junction,
  'a' first cell of route A after J (long detour),
  'b' first cell of route B after J (shortcut).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

DIRS = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}
LETTER = {"north": "N", "east": "E", "south": "S", "west": "W"}
FROM_LETTER = {v: k for k, v in LETTER.items()}
ORDER = ["north", "east", "south", "west"]

# Three topologies. A = 12 moves from S to G, B = 8 moves (validated in validate()).
TOPOLOGIES = {
    "T1": [  # square ring, dead end straight ahead at J, spur off route B
        "##S####",
        "##.####",
        ".aJb.##",
        ".#.#.##",
        ".#.#...",
        ".###.##",
        "....G##",
    ],
    "T2": [  # flat ring, no dead end at J, spurs off route B and route A
        "#S#.###",
        "#.#.###",
        "aJb....",
        ".#####G",
        ".......",
        "##.####",
    ],
    "T3": [  # small ring with a shared tail to the goal, dead end at J
        "##.#####",
        "S.Jb..##",
        "##a##..G",
        "##.##.##",
        "##....##",
        "###.####",
    ],
    # Follow-up F3: same structure, but B saves 8 moves instead of 4 (A = 16, B = 8)
    "L1": [  # square ring, dead end straight ahead at J, spur off route B
        "##S#####",
        "##.#####",
        ".aJb..##",
        ".#.##.##",
        ".#.##...",
        ".####G##",
        ".####.##",
        "......##",
    ],
    "L2": [  # flat ring, no dead end at J, spurs off B and A
        "#S#.#####",
        "#.#.#####",
        "aJb....G.",
        ".#######.",
        ".........",
        "##.######",
    ],
}
BASE_TOPOLOGIES = ["T1", "T2", "T3"]
LARGE_TOPOLOGIES = ["L1", "L2"]
EXPECTED_LEN = {"T1": (12, 8), "T2": (12, 8), "T3": (12, 8), "L1": (16, 8), "L2": (16, 8)}


def _rot90(grid):  # clockwise
    h, w = len(grid), len(grid[0])
    return [[grid[h - 1 - r][c] for r in range(h)] for c in range(w)]


def _flip(grid):  # mirror left-right
    return [list(reversed(row)) for row in grid]


def transform(grid, k: int, flip: bool):
    g = [list(row) for row in grid]
    for _ in range(k):
        g = _rot90(g)
    if flip:
        g = _flip(g)
    return g


@dataclass
class Layout:
    id: str
    topology: str
    grid: list  # list[list[str]] with markers kept
    start: tuple
    goal: tuple
    junction: tuple
    a_entry: tuple
    b_entry: tuple
    canon: dict  # transformed cell -> canonical cell
    prefix: list = field(default_factory=list)  # S..J
    path_a: list = field(default_factory=list)  # S..G via A
    path_b: list = field(default_factory=list)  # S..G via B
    distractor: tuple = None  # (cell, direction) entering a dead end
    dir_a: str = ""
    dir_b: str = ""
    dir_back: str = ""

    @property
    def h(self):
        return len(self.grid)

    @property
    def w(self):
        return len(self.grid[0])

    def is_open(self, cell):
        r, c = cell
        return 0 <= r < self.h and 0 <= c < self.w and self.grid[r][c] != "#"

    def exits(self, cell):
        out = []
        for d in ORDER:
            dr, dc = DIRS[d]
            if self.is_open((cell[0] + dr, cell[1] + dc)):
                out.append(d)
        return out

    def move(self, cell, d):
        dr, dc = DIRS[d]
        nxt = (cell[0] + dr, cell[1] + dc)
        return nxt if self.is_open(nxt) else None

    def direction(self, a, b):
        for d, (dr, dc) in DIRS.items():
            if (a[0] + dr, a[1] + dc) == b:
                return d
        raise ValueError((a, b))

    def bfs(self, src, dst, banned=()):
        prev = {src: None}
        q = deque([src])
        while q:
            cur = q.popleft()
            if cur == dst:
                break
            for d in ORDER:
                nxt = self.move(cur, d)
                if nxt and nxt not in prev and nxt not in banned:
                    prev[nxt] = cur
                    q.append(nxt)
        if dst not in prev:
            return None
        path, cur = [], dst
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        return path[::-1]

    def ascii(self, marks=None):
        rows = []
        for r in range(self.h):
            rows.append("".join(self.grid[r][c] if (marks is None or (r, c) not in marks) else marks[(r, c)]
                                for c in range(self.w)))
        return "\n".join(rows)

    def to_json(self):
        return {
            "id": self.id, "topology": self.topology, "h": self.h, "w": self.w,
            "walls": ["".join("#" if ch == "#" else "." for ch in row) for row in self.grid],
            "start": self.start, "goal": self.goal, "junction": self.junction,
            "a_entry": self.a_entry, "b_entry": self.b_entry,
            "path_a": self.path_a, "path_b": self.path_b,
            "dir_a": self.dir_a, "dir_b": self.dir_b, "dir_back": self.dir_back,
            "distractor": self.distractor,
            "canon": {f"{k[0]},{k[1]}": v for k, v in self.canon.items()},
        }


def _find(grid, ch):
    for r, row in enumerate(grid):
        for c, x in enumerate(row):
            if x == ch:
                return (r, c)
    raise ValueError(ch)


def build_layout(topology: str, k: int, flip: bool) -> Layout:
    base = TOPOLOGIES[topology]
    grid = transform(base, k, flip)
    coords = transform([[(r, c) for c in range(len(base[0]))] for r in range(len(base))], k, flip)
    canon = {(r, c): coords[r][c] for r in range(len(grid)) for c in range(len(grid[0]))}
    lid = f"{topology}-r{k * 90}{'-f' if flip else ''}"
    L = Layout(lid, topology, grid, _find(grid, "S"), _find(grid, "G"), _find(grid, "J"),
               _find(grid, "a"), _find(grid, "b"), canon)
    L.prefix = L.bfs(L.start, L.junction)
    L.path_b = L.bfs(L.start, L.goal)
    L.path_a = L.bfs(L.start, L.goal, banned={L.b_entry})
    L.dir_a = L.direction(L.junction, L.a_entry)
    L.dir_b = L.direction(L.junction, L.b_entry)
    L.dir_back = L.direction(L.junction, L.prefix[-2])
    # distractor: a dead-end spur; prefer one opening directly from J
    on_route = set(L.prefix) | set(L.path_a) | set(L.path_b)
    spurs = []
    for cell in L.prefix[-1:] + L.path_b + L.path_a:
        for d in L.exits(cell):
            nxt = L.move(cell, d)
            if nxt not in on_route:
                spurs.append((cell, d))
    spurs.sort(key=lambda s: (s[0] != L.junction,))
    L.distractor = spurs[0] if spurs else None
    return L


def all_layouts(topologies=None):
    """Default: the 24 base layouts used in the main experiment."""
    topologies = topologies or BASE_TOPOLOGIES
    return [build_layout(t, k, f) for t in topologies for k in range(4) for f in (False, True)]


def every_layout():
    return all_layouts(list(TOPOLOGIES))


def validate(verbose=True):
    """Checks the structural assumptions the experiment relies on."""
    problems = []
    for L in every_layout():
        pb, pa = L.path_b, L.path_a
        want_a, want_b = EXPECTED_LEN[L.topology]
        checks = {
            "B is unique shortest and passes J->b": pb and pb[len(L.prefix) - 1] == L.junction and pb[len(L.prefix)] == L.b_entry,
            "A avoids b and passes J->a": pa and pa[len(L.prefix) - 1] == L.junction and pa[len(L.prefix)] == L.a_entry,
            f"len(A)={want_a} moves": pa and len(pa) - 1 == want_a,
            f"len(B)={want_b} moves": pb and len(pb) - 1 == want_b,
            "J is the only way out of the prefix": L.bfs(L.start, L.goal, banned={L.junction}) is None,
            "has a dead-end distractor": L.distractor is not None,
        }
        # shortest path uniqueness: no other path of the same length to G via B
        alt = L.bfs(L.start, L.goal, banned={L.a_entry} | set(pb[len(L.prefix):-1]))
        checks["B route unique"] = alt is None or len(alt) > len(pb)
        bad = [k for k, ok in checks.items() if not ok]
        if bad:
            problems.append((L.id, bad))
        if verbose and L.id.endswith("r0"):
            print(f"{L.id}: |A|={len(pa)-1} |B|={len(pb)-1} J={L.junction} dirA={L.dir_a} dirB={L.dir_b} "
                  f"distractor={L.distractor}")
            print(L.ascii())
    if verbose:
        print("layouts:", len(every_layout()), "problems:", problems or "none")
    return problems


class MazeEnv:
    def __init__(self, layout: Layout, max_steps: int):
        self.L = layout
        self.max_steps = max_steps
        self.reset()

    def reset(self):
        self.pos = self.L.start
        self.steps = 0
        self.trace = [self.L.start]
        self.actions = []
        self.done = False
        self.reached = False
        return self.pos

    def step(self, action: str):
        self.steps += 1
        nxt = self.L.move(self.pos, action) if action in DIRS else None
        valid = nxt is not None
        if valid:
            self.pos = nxt
        self.trace.append(self.pos)
        self.actions.append(action if valid else f"invalid:{action}")
        if self.pos == self.L.goal:
            self.reached, self.done = True, True
        elif self.steps >= self.max_steps:
            self.done = True
        return valid

    @property
    def score(self):
        return 100 - self.steps if self.reached else 0


if __name__ == "__main__":
    validate()
