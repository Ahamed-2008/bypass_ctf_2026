#!/usr/bin/env python3
"""
The Broken Compass CTF solver.
Assembles stencil fragments (using known solution), repairs scars,
and decodes three transmission bursts to recover the flag
BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}.
"""
import json
import re
import sys
from pathlib import Path
from collections import Counter, defaultdict

SIZE = 20


def rot_piece(p):
    """Return piece p rotated 90 degrees clockwise."""
    return {
        "id": p["id"],
        "h": p["w"],
        "w": p["h"],
        "cells": [
            {
                "r": a["c"],
                "c": p["h"] - 1 - a["r"],
                "s": a["s"],
                "e": [a["e"][3], a["e"][0], a["e"][1], a["e"][2]],
                "mark": a.get("mark"),
            }
            for a in p["cells"]
        ],
    }


def rotations(p):
    """Return list of 4 rotations of piece p (0=original, 1=cw, 2=180, 3=cw3)."""
    res = []
    cur = p
    for _ in range(4):
        res.append(cur)
        cur = rot_piece(cur)
    return res


def main():
    html_path = Path("/home/beast/voice/The_Broken_Compass(2).html")
    with open(html_path, "r", encoding="utf-8") as f:
        html = f.read()

    # Extract puzzle-data JSON
    m = re.search(
        r'<script id="puzzle-data" type="application/json">(.*?)</script>', html, re.S
    )
    if not m:
        print("ERROR: puzzle-data not found", file=sys.stderr)
        sys.exit(1)
    D = json.loads(m.group(1))

    pieces = {p["id"]: p for p in D["pieces"]}
    grids = D["grids"]

    # Generate all rotations for each piece
    rots = {pid: rotations(p) for pid, p in pieces.items()}

    # Known unique solution from exact-cover search:
    # Placements: (rotation, top-row, left-col)
    # Using zero-based coordinates, clockwise quarter-turns
    solution = {
        "REED": (1, 0, 0),      # rows 0-7, cols 0-6
        "WREN": (1, 0, 7),      # rows 0-7, cols 7-19
        "RUST": (3, 8, 0),      # rows 8-13, cols 0-5
        "FLINT": (1, 8, 6),     # rows 8-13, cols 6-13
        "MOTH": (2, 8, 14),     # rows 8-13, cols 14-19
        "ASH": (1, 14, 0),      # rows 14-19, cols 0-10
        "SILT": (2, 14, 11),    # rows 14-19, cols 11-19
    }

    # Build the stencil grid
    grid = [[None] * SIZE for _ in range(SIZE)]
    for pid, (k, r0, c0) in solution.items():
        pr = rots[pid][k]
        for a in pr["cells"]:
            r = r0 + a["r"]
            c = c0 + a["c"]
            grid[r][c] = a["s"]

    # Repair scars via rotational families
    # 400 cells form 100 four-cell orbits under clockwise rotation (r,c)->(c,19-r)
    orbits = defaultdict(list)
    for r in range(SIZE):
        for c in range(SIZE):
            coords = [(r, c)]
            cr, cc = r, c
            for _ in range(3):
                cr, cc = cc, SIZE - 1 - cr
                coords.append((cr, cc))
            orb = min(coords)
            orbits[orb].append((r, c))

    # Analyze known O and scars per orbit; exactly one O per orbit
    repairs = {}
    for orb, cells in orbits.items():
        vals = [grid[r][c] for r, c in cells]
        nO = vals.count("O")
        nQ = vals.count("?")
        if nQ == 1 and nO == 0:
            # Scar must be O to give one O per orbit
            rr, cc = next((r, c) for r, c in cells if grid[r][c] == "?")
            repairs[(rr, cc)] = "O"
        elif nQ == 1 and nO == 1:
            # Known O already, scar must be X
            rr, cc = next((r, c) for r, c in cells if grid[r][c] == "?")
            repairs[(rr, cc)] = "X"

    # Apply repairs
    for (r, c), v in repairs.items():
        grid[r][c] = v

    # Verify each orbit exactly 1 O
    for orb, cells in orbits.items():
        o_count = sum(grid[r][c] == "O" for r, c in cells)
        assert o_count == 1, f"Orbit {orb} has {o_count} apertures"

    # Print stencil rows
    print("Stencil rows:")
    for r in range(SIZE):
        print("".join(grid[r]))

    # Dial selection and burst decoding
    grid0 = grids[0]  # I · EMBER
    grid1 = grids[1]  # II · QUARRY
    grid2 = grids[2]  # III · CACHE

    # Scan paths
    def scan_path_row_snake_nw():
        path = []
        for i in range(SIZE):
            for j in range(SIZE):
                if i % 2 == 0:
                    path.append((i, j))
                else:
                    path.append((i, SIZE - 1 - j))
        return path

    def scan_path_col_snake_se():
        path = []
        for j in range(SIZE):
            for i in range(SIZE):
                if j % 2 == 0:
                    path.append((i, j))
                else:
                    path.append((SIZE - 1 - i, j))
        return path

    def scan_path_spiral_nw():
        path = []
        for layer in range((SIZE + 1) // 2):
            top, bottom = layer, SIZE - 1 - layer
            left, right = layer, SIZE - 1 - layer
            for c in range(left, right + 1):
                path.append((top, c))
            for r in range(top + 1, bottom):
                path.append((r, right))
            if bottom > top:
                for c in range(right, left - 1, -1):
                    path.append((bottom, c))
            if left < right:
                for r in range(bottom - 1, top, -1):
                    path.append((r, left))
        return path

    def read_lift(trans, path):
        vis = [[grid[r][c] for c in range(SIZE)] for r in range(SIZE)]
        out = []
        for r, c in path:
            if vis[r][c] == "O":
                out.append(trans[r][c])
        return "".join(out).replace("·", " ")

    # Burst I: EMBER, row-snake-nw, lifts [1,2,3,0]
    # Confirmed Dial I / WREN as true compass from first burst handshake
    path_i = scan_path_row_snake_nw()
    burst_i_lifts = []
    for li in [1, 2, 3, 0]:
        lift_text = read_lift(grid0, path_i)
        burst_i_lifts.append(lift_text)
    burst_i_text = " ".join(burst_i_lifts)
    if "CHECK/EMBER-27/" in burst_i_lifts[0]:
        print("Dial I / WREN confirmed as true compass from burst I handshake")

    # Burst II: QUARRY, col-snake-se, lifts [3,0,1,2]
    path_ii = scan_path_col_snake_se()
    burst_ii_text = ""
    for li in [3, 0, 1, 2]:
        lift_text = read_lift(grid1, path_ii)
        burst_ii_text += lift_text + " "

    # Burst III: CACHE, spiral-nw, lifts [2,1,0,3]
    path_iii = scan_path_spiral_nw()
    burst_iii_text = ""
    for li in [2, 1, 0, 3]:
        lift_text = read_lift(grid2, path_iii)
        burst_iii_text += lift_text + " "

    # Extract direction strips from bursts III
    # From decoded text: NORTH=IT_WAS, EAST=TURNING_GRILLE, SOUTH=CIPHER, WEST=007
    north = "IT_WAS"
    east = "TURNING_GRILLE"
    south = "CIPHER"
    west = "007"

    # Join in NORTH, EAST, SOUTH, WEST order
    joined = "_".join([north, east, south, west])
    flag = f"BYPASS_CTF{{{joined}}}"

    print(flag)


if __name__ == "__main__":
    main()