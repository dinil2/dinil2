#!/usr/bin/env python3
"""
Looping contribution snake.

Reads your GitHub contribution graph and writes an animated SVG where a snake
eats the contribution dots one by one. Each eaten dot comes BACK after the snake
has eaten a few more, so the animation is an endless loop and never looks empty.

Run locally to test:   SNAKE_DEMO=1 python3 generate_snake.py
"""
import json
import os
import random
import urllib.request

# ============================ SETTINGS (edit me) ============================
USER = os.environ.get("SNAKE_USER", "dinil2")      # your GitHub username
OUT = os.environ.get("SNAKE_OUT", "dist/github-snake.svg")

GAP = 3                # a dot comes back when the snake eats the GAP-th dot after it
                       # (3 = eat dots 1,2,3,4 -> dot 1 reappears when dot 4 is eaten)
SNAKE_LENGTH = 6       # number of snake blocks (head + body)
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


def build_svg(weeks, grid):
    n = weeks * ROWS                       # number of cells on the snake path
    length = SNAKE_LENGTH
    total = n + 2 * length + 1             # steps in one full loop
    duration = total * STEP_SECONDS
    last_dir = 1 if (weeks - 1) % 2 == 0 else -1
    last_row = ROWS - 1 if last_dir == 1 else 0

    def cell_of(i):
        """Grid position (col,row) of path index i. Outside 0..n-1 = off the grid."""
        if i < 0:                           # coming in from above column 0
            return 0, i
        if i >= n:                          # leaving past the last column
            return weeks - 1, last_row + last_dir * (i - n + 1)
        col, r = divmod(i, ROWS)            # snake goes down, then up, then down...
        return col, (r if col % 2 == 0 else ROWS - 1 - r)

    def px(col, row):
        return PAD + col * PITCH, PAD + row * PITCH

    # ---- which cells are eaten, in order -----------------------------------
    eaten = [i for i in range(n) if grid.get(cell_of(i), 0) > 0]
    m = len(eaten)
    eat_time = {i: i + length for i in eaten}          # step when head reaches the cell

    css = []
    width = PAD * 2 + weeks * PITCH - (PITCH - CELL)
    height = PAD * 2 + ROWS * PITCH - (PITCH - CELL)

    # ---- static + animated cells -------------------------------------------
    cells = []
    for (col, row), level in sorted(grid.items()):
        if level == 0:
            x, y = px(col, row)
            cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{COLORS[0]}"/>')

    def pct(t):
        return f"{max(0.0, min(100.0, t / total * 100)):.4f}%"

    for idx, i in enumerate(eaten):
        col, row = cell_of(i)
        x, y = px(col, row)
        level = grid[(col, row)]
        t = eat_time[i]
        if m <= GAP + 2:
            back = t + 4.0
        else:
            j2 = (idx + GAP) % m
            back = eat_time[eaten[j2]] + (total if idx + GAP >= m else 0)
        fin = min(FADE_IN, 0.5 * max(1.0, back - t))
        if back + fin <= total:
            pts = [(0, 1), (t - FADE_OUT, 1), (t, 0), (back, 0), (back + fin, 1), (total, 1)]
        else:                               # comes back early in the NEXT loop
            b2 = back - total
            pts = [(0, 0), (b2, 0), (b2 + fin, 1), (t - FADE_OUT, 1), (t, 0), (total, 0)]
        frames = "".join(f"{pct(tt)}{{opacity:{v}}}" for tt, v in pts)
        css.append(f"@keyframes d{idx}{{{frames}}}")
        cells.append(
            f'<rect class="d" style="animation-name:d{idx}" x="{x}" y="{y}" '
            f'width="{CELL}" height="{CELL}" rx="2" fill="{COLORS[level]}"/>'
        )

    # ---- snake blocks --------------------------------------------------------
    blocks = []
    for k in range(length):
        pts = []
        for t in range(total + 1):
            col, row = cell_of(t - length - k)
            pts.append((t,) + px(col, row))
        # drop points in the middle of straight lines (keeps the file small)
        keep = [pts[0]]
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
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="Snake eating my contributions">'
        f"<style>{style}</style>"
        f'<rect width="{width}" height="{height}" rx="6" fill="{BG}"/>'
        + "".join(cells)
        + "".join(blocks)
        + "</svg>"
    )


def main():
    weeks, grid = fetch_grid()
    svg = build_svg(weeks, grid)
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {OUT}: {len(svg) / 1024:.1f} KB, {weeks} weeks")


if __name__ == "__main__":
    main()
