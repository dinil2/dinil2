#!/usr/bin/env python3
"""
Looping contribution snake.

Reads your GitHub contribution graph and writes an animated SVG where a snake
plays like the classic snake game: it moves left, right, up and down to the
nearest dot, eats it, and goes to the next one (it never runs into itself).
Each eaten dot comes BACK after the snake has eaten a few more, so the
animation is an endless loop and never looks empty.

Run locally to test:   SNAKE_DEMO=1 python3 generate_snake.py
"""
import json
import os
import random
import urllib.request
from collections import deque

# ============================ SETTINGS (edit me) ============================
USER = os.environ.get("SNAKE_USER", "dinil2")      # your GitHub username
OUT = os.environ.get("SNAKE_OUT", "dist/github-snake.svg")

GAP = 3                # a dot comes back when the snake eats the GAP-th dot after it
                       # (3 = eat dots 1,2,3,4 -> dot 1 reappears when dot 4 is eaten)
SNAKE_LENGTH = 4       # number of snake blocks (head + body)
STEP_SECONDS = 0.10    # time per cell: smaller = faster snake

CELL = 10              # size of one contribution square
PITCH = 13             # distance between squares
PAD = 12               # space around the grid

BG = "#0d1117"         # background colour
# empty cell, then 4 contribution levels (dark -> bright green)
COLORS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39ff14"]
HEAD_COLOR = "#eafff0"                       # snake head
BODY_COLORS = ["#39ff14", "#2fe014", "#27c411", "#1fa00e", "#17780b"]  # head -> tail
# ============================================================================

FADE_OUT = 0.4   # steps, dot disappears just before the head arrives
FADE_IN = 1.5    # steps, dot fades back in
ROWS = 7

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { contributionLevel weekday } }
      }
    }
  }
}
"""
LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def fetch_grid():
    """Return (number_of_weeks, {(col,row): level})."""
    if os.environ.get("SNAKE_DEMO"):
        random.seed(7)
        weeks = 53
        grid = {}
        for c in range(weeks):
            for r in range(ROWS):
                grid[(c, r)] = random.choice([0, 0, 0, 1, 1, 2, 3, 4])
        return weeks, grid

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is missing (use SNAKE_DEMO=1 to test locally).")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "looping-snake",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("errors") or not data.get("data", {}).get("user"):
        raise SystemExit("GitHub API error: " + json.dumps(data)[:500])
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    grid = {}
    for c, week in enumerate(weeks):
        for day in week["contributionDays"]:
            grid[(c, day["weekday"])] = LEVELS.get(day["contributionLevel"], 0)
    return len(weeks), grid


def plan_path(weeks, dots):
    """
    Snake-game brain. Returns (cells, exit_dir).
    cells = the cell the snake head is on at every step (starts just outside the
    left edge, eats every dot using the shortest route to the nearest one, never
    crosses its own body, then leaves through the nearest edge).
    """
    L = SNAKE_LENGTH

    def inside(c, r):
        return 0 <= c < weeks and 0 <= r < ROWS

    def dir_order(d):                       # keep going straight if possible
        return [d, (d[1], -d[0]), (-d[1], d[0]), (-d[0], -d[1])]

    r0 = min(dots)[1]                       # enter on the row of the left-most dot
    path = [(-1, r0), (0, r0)]
    visited = set()
    if (0, r0) in dots:
        visited.add((0, r0))
    last_dir = (1, 0)

    def body_map():                         # cell -> m (1 = head, 2 = next block...)
        mp = {}
        for m in range(1, min(L, len(path)) + 1):
            if inside(*path[-m]):
                mp[path[-m]] = m
        return mp

    def bfs(goal):
        mp = body_map()
        start = path[-1]
        prev = {start: None}
        dist = {start: 0}
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            if cur != start and goal(cur):
                chain = []
                while prev[cur] is not None:
                    chain.append(cur)
                    cur = prev[cur]
                return chain[::-1]
            s = dist[cur] + 1
            for d in dir_order(last_dir):
                nc = (cur[0] + d[0], cur[1] + d[1])
                if not inside(*nc) or nc in prev:
                    continue
                m = mp.get(nc)
                if m is not None and s <= L - m:      # still covered by the body
                    continue
                prev[nc] = cur
                dist[nc] = s
                queue.append(nc)
        return None

    def advance(cells):
        nonlocal last_dir
        for c in cells:
            last_dir = (c[0] - path[-1][0], c[1] - path[-1][1])
            path.append(c)
            if c in dots:
                visited.add(c)

    guard = 0
    while len(visited) < len(dots) and guard < 20000:
        guard += 1
        route = bfs(lambda c: c in dots and c not in visited)
        if route is None:                   # temporarily boxed in: take one safe step
            mp = body_map()
            step = None
            for d in dir_order(last_dir):
                nc = (path[-1][0] + d[0], path[-1][1] + d[1])
                if inside(*nc) and (nc not in mp or 1 > L - mp[nc]):
                    step = nc
                    break
            if step is None:
                break
            advance([step])
            continue
        advance(route)

    def on_border(c):
        return c[0] in (0, weeks - 1) or c[1] in (0, ROWS - 1)

    if not on_border(path[-1]):
        route = bfs(on_border)
        if route:
            advance(route)
    c = path[-1]
    if c[0] == weeks - 1:
        exit_dir = (1, 0)
    elif c[0] == 0:
        exit_dir = (-1, 0)
    elif c[1] == ROWS - 1:
        exit_dir = (0, 1)
    else:
        exit_dir = (0, -1)
    for k in range(1, L + 3):               # drive off the grid
        path.append((c[0] + exit_dir[0] * k, c[1] + exit_dir[1] * k))
    return path, exit_dir


def build_svg(weeks, grid):
    L = SNAKE_LENGTH
    dots = {cell for cell, level in grid.items() if level > 0}
    width = PAD * 2 + weeks * PITCH - (PITCH - CELL)
    height = PAD * 2 + ROWS * PITCH - (PITCH - CELL)

    def px(col, row):
        return PAD + col * PITCH, PAD + row * PITCH

    cells = []
    for (col, row), level in sorted(grid.items()):
        if level == 0:
            x, y = px(col, row)
            cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{COLORS[0]}"/>')

    head = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Snake eating my contributions">'
    bg = f'<rect width="{width}" height="{height}" rx="6" fill="{BG}"/>'

    if not dots:                            # nothing to eat: show a plain grid
        return head + bg + "".join(cells) + "</svg>"

    path, exit_dir = plan_path(weeks, dots)
    pn = len(path)
    total = pn + L                          # steps in one full loop
    duration = total * STEP_SECONDS

    def pos(idx):
        if idx < 0:                         # still queued up to the left of the grid
            return path[0][0] + idx, path[0][1]
        if idx >= pn:                       # already gone past the exit
            k = idx - pn + 1
            return path[-1][0] + exit_dir[0] * k, path[-1][1] + exit_dir[1] * k
        return path[idx]

    # ---- every time the head eats a dot (in order) --------------------------
    events = []                             # (cell, step)
    hidden = set()
    for i, cell in enumerate(path):
        if cell in dots and cell not in hidden:
            t = i + L
            k = len(events)
            events.append((cell, t))
            hidden.add(cell)
            if k - GAP >= 0:                # dot eaten GAP dots ago comes back now
                hidden.discard(events[k - GAP][0])
    m = len(events)

    def back_time(j):                       # when does the dot eaten in event j return?
        t = events[j][1]
        if m <= GAP + 2:
            return t + 4.0
        if j + GAP < m:
            return events[j + GAP][1]
        return events[j + GAP - m][1] + total   # returns early in the NEXT loop

    intervals = {}
    for j, (cell, t) in enumerate(events):
        b = back_time(j)
        lst = intervals.setdefault(cell, [])
        if b > total:
            lst.append((t, total))
            lst.append((0.0, b - total))
        else:
            lst.append((t, b))

    css = []

    def pct(t):
        return f"{max(0.0, min(100.0, t / total * 100)):.4f}%"

    for n_dot, (cell, lst) in enumerate(sorted(intervals.items())):
        lst.sort()
        merged = []
        for a, b in lst:
            if merged and a <= merged[-1][1] + 0.5:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        pts = []

        def add(t, v):
            if pts and t <= pts[-1][0]:
                t = pts[-1][0] + 0.001
            pts.append((t, v))

        add(0, 0 if merged[0][0] <= 0 else 1)
        for idx_i, (a, b) in enumerate(merged):
            if a > 0:
                add(a - FADE_OUT, 1)
                add(a, 0)
            if b >= total:
                add(total, 0)
            else:
                nxt = merged[idx_i + 1][0] - FADE_OUT if idx_i + 1 < len(merged) else total
                fin = max(0.05, min(FADE_IN, nxt - b - 0.05))
                add(b, 0)
                add(b + fin, 1)
        if pts[-1][0] < total:
            add(total, pts[-1][1])
        frames = "".join(f"{pct(t)}{{opacity:{v}}}" for t, v in pts)
        css.append(f"@keyframes d{n_dot}{{{frames}}}")
        col, row = cell
        x, y = px(col, row)
        cells.append(
            f'<rect class="d" style="animation-name:d{n_dot}" x="{x}" y="{y}" '
            f'width="{CELL}" height="{CELL}" rx="2" fill="{COLORS[grid[cell]]}"/>'
        )

    # ---- snake blocks --------------------------------------------------------
    blocks = []
    for k in range(L):
        pts = []
        for t in range(total + 1):
            col, row = pos(t - L - k)
            pts.append((t,) + px(col, row))
        keep = [pts[0]]                     # keep only the corners (small file)
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            if (b[1] - a[1], b[2] - a[2]) != (c[1] - b[1], c[2] - b[2]):
                keep.append(b)
        keep.append(pts[-1])
        frames = "".join(f"{pct(t)}{{transform:translate({x}px,{y}px)}}" for t, x, y in keep)
        css.append(f"@keyframes s{k}{{{frames}}}")
        color = HEAD_COLOR if k == 0 else BODY_COLORS[min(k - 1, len(BODY_COLORS) - 1)]
        size = CELL + 2 if k == 0 else CELL + 1
        off = -(size - CELL) / 2
        blocks.append(
            f'<rect class="s" style="animation-name:s{k}" x="{off}" y="{off}" '
            f'width="{size}" height="{size}" rx="3" fill="{color}"/>'
        )
    blocks.reverse()                        # draw tail first, head on top

    style = (
        f".d,.s{{animation-duration:{duration:.2f}s;animation-iteration-count:infinite;"
        f"animation-timing-function:linear}}.s{{transform:translate(-100px,-100px)}}"
        + "".join(css)
    )
    return head + f"<style>{style}</style>" + bg + "".join(cells) + "".join(blocks) + "</svg>"


def main():
    weeks, grid = fetch_grid()
    svg = build_svg(weeks, grid)
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {OUT}: {len(svg) / 1024:.1f} KB, {weeks} weeks")


if __name__ == "__main__":
    main()
