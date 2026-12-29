#!/usr/bin/env python3
"""Dead Air II: every offline circuit, solved in order (East stairwell)."""
from collections import deque
from itertools import combinations, permutations
from evidence import *

ROUTE = "East"


def only(found, name):
    found = list(found)
    assert len(found) == 1, f"{name}: expected one answer, got {len(found)}"
    return found[0]


def pad(ch):
    return int(ch, 36)  # 0-9, then A = 10, B = 11, ...


# 1. Dispatch -----------------------------------------------------------------
def dispatch():
    rel = {"parity": lambda a, b: a % 2 == b % 2, "next": lambda a, b: abs(a - b) == 1,
           "three": lambda a, b: abs(a - b) == 3, "earlier": lambda a, b: a < b}

    def ok(order):
        pos = {c: i for i, c in enumerate(order, 1)}
        return all((rel[r](pos[x], pos[y]) == reply) != (pos[v] in REPLAY_SLOTS)
                   for v, x, r, y, reply in CALLS)
    return "".join(only(filter(ok, permutations("ABCDEFGH")), "Dispatch"))


# 2. Power --------------------------------------------------------------------
JOBS = {
    "mirror the row": lambda s, i: s[4 - i],
    "next lamp": lambda s, i: s[(i + 1) % 5],
    "self plus previous": lambda s, i: s[i] + s[i - 1],
    "self plus twice next": lambda s, i: s[i] + 2 * s[(i + 1) % 5],
    "square self then add one": lambda s, i: s[i] ** 2 + 1,
    "self plus mirrored partner": lambda s, i: s[i] + s[4 - i],
}


def power():
    def fire(strip, switches, wiring):
        s = [int(c) for c in strip]
        for sw in switches:
            s = [JOBS[wiring[sw]](s, i) % 7 for i in range(5)]
        return "".join(map(str, s))
    wirings = (dict(zip("ABCDEF", p)) for p in permutations(JOBS))
    w = only((w for w in wirings if all(fire(a, sw, w) == b for a, sw, b in SAMPLES)), "Power")
    return w, "".join(fire(s, sw, w) for s, sw in STRIPS)


# 3. Floor plan ---------------------------------------------------------------
def floorplan(route):
    cell = lambda name: (int(name[1]) - 1, "ABCDEF".index(name[0]))
    step = {"N": (-1, 0), "E": (0, 1), "S": (1, 0), "W": (0, -1)}

    def move(p, d, is_open):
        r, c = p[0] + step[d][0], p[1] + step[d][1]
        if not (0 <= r < 6 and 0 <= c < 6) or PLAN[r][c] == "#":
            return p
        return p if PLAN[r][c] == "|" and not is_open else (r, c)

    start = (cell(START[0]), cell(START[1]), 0, False)
    goal = (cell(EXITS[route][0]), cell(EXITS[route][1]), 0, True)
    queue, seen = deque([(start, "")]), {start}
    while queue:
        state, path = queue.popleft()
        if state == goal:
            return path
        if len(path) == 32:
            continue
        mira, dev, dial, is_open = state
        for d in "NESW":
            rig = "NESW"[("NWSE".index(d) + dial) % 4]  # reflect E/W, then turn by the dial
            m, v = move(mira, d, is_open), move(dev, rig, is_open)
            if m == v or (m == dev and v == mira):
                continue
            entered = [PLAN[a[0]][a[1]] for a, b in ((m, mira), (v, dev)) if a != b]
            new = (m, v, (dial + 2 * entered.count("*")) % 4,
                   is_open ^ (entered.count("+") % 2 == 1))
            if new not in seen:
                seen.add(new)
                queue.append((new, path + d))


# 4. Radio --------------------------------------------------------------------
def radio(order, digits):
    drift = only((d for d in range(7) if all((p - 1) * d % 7 == h for p, h in BENCH)), "drift")
    out = ""
    for i, digit in enumerate(digits):
        tape = TAPES[order[i % 8]]
        if i % 8 + 1 in REPLAY_SLOTS:
            tape = tape[::-1]
        out += tape[(int(digit) + i * drift) % 7]
    return out


# 5. Console ------------------------------------------------------------------
def console(route):
    def options(screw, offsets):
        x0, y0 = "ABCDEF".index(screw[0]), int(screw[1]) - 1
        if route == "West":
            offsets = [(-x, y) for x, y in offsets]
        found = set()
        for _ in range(4):
            cells = frozenset((x0 + x, y0 + y) for x, y in offsets)
            if all(0 <= x < 6 and 0 <= y < 6 for x, y in cells):
                found.add(cells)
            offsets = [(-y, x) for x, y in offsets]
        return found
    opts = {k: options(*v) for k, v in PLATES.items()}

    def fit(left, used):
        if not left:
            yield {}
            return
        k = min(left, key=lambda k: sum(not (o & used) for o in opts[k]))
        for o in opts[k]:
            if not o & used:
                for rest in fit(left - {k}, used | o):
                    yield {**rest, **{c: k for c in o}}
    rack = only(fit(frozenset(opts), frozenset()), "Console")
    return "".join(rack[x, y] for y in range(6) for x in range(6))


# 6. Memory -------------------------------------------------------------------
def memory(order, route):
    turn = 1 if route == "East" else -1
    links = []
    for who, a, n, b in FILM:
        if order.index(who) + 1 in REPLAY_SLOTS:
            a, b = b, a
        links.append((a, b, n * turn))

    def place(pos):
        if len(pos) == 15:
            yield "".join(sorted(pos, key=pos.get))
            return
        for a, b, n in links:                      # follow a link from a placed bead
            for x, y, k in ((a, b, n), (b, a, -n)):
                if x in pos and y not in pos:
                    s = (pos[x] + k) % 15
                    if s not in pos.values():
                        yield from place({**pos, y: s})
                    return
        bead = next(c for c in BEADS if c not in pos)
        for s in set(range(15)) - set(pos.values()):
            yield from place({**pos, bead: s})

    def ok(ring):
        return all((ring.index(a) + n) % 15 == ring.index(b) for a, b, n in links)
    return only(filter(ok, place({"J": 0})), "Memory")


# 7. Isolation ----------------------------------------------------------------
def isolation(codes, route):
    sign = 1 if route == "East" else -1
    val = lambda ref: pad(codes[ref[0]][int(ref[1:]) - 1])
    need = [(set(g), (m - val(a) - sign * val(b)) % 36) for g, a, b, m in METERS]
    return "".join(only((h for h in combinations("ABCDEFGHIJKLMNOPQRSTUVWXY", 5)
                         if all(len(g & set(h)) == n for g, n in need)), "Isolation"))


# 8. Cutoff -------------------------------------------------------------------
def cutoff(order, radio_code, film, rack, hot, route):
    pos, hand = (0, 1) if route == "East" else (14, -1)
    out, log = "", []
    for beat in range(15):
        if beat % 8 + 1 in REPLAY_SLOTS:
            hand = -hand
        hop = int(radio_code[beat]) + 1
        pos = (pos + hand * hop) % 15
        line = chr(65 + (pad(film[pos]) + beat) % 25)
        slot = (pos + (hop if line in hot else -hop)) % 36
        out += rack[slot]
        log.append((order[beat % 8], hop, film[pos], line,
                    "HOT" if line in hot else "COLD", slot + 1, rack[slot]))
    return out, log


if __name__ == "__main__":
    order = dispatch()
    wiring, digits = power()
    print("Dispatch  ", order)
    print("Power     ", digits, wiring)
    for r in EXITS:
        p = floorplan(r)
        print("Floor plan", p, f"({r}, {len(p)} commands)")
    radio_code = radio(order, digits)
    rack = console(ROUTE)
    film = memory(order, ROUTE)
    hot = isolation({"M": film, "R": radio_code, "C": rack}, ROUTE)
    code, log = cutoff(order, radio_code, film, rack, hot, ROUTE)
    print("Radio     ", radio_code)
    print("Console   ", rack)
    print("Memory    ", film)
    print("Isolation ", hot)
    print("\nbeat voice hop bead line heat rack# letter")
    for i, row in enumerate(log):
        print("{:>4} {:>5} {:>3} {:>4} {:>4} {:>4} {:>5} {:>6}".format(i, *row))
    print("\nCutoff    ", code)
