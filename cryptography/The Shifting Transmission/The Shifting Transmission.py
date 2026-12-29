#!/usr/bin/env python3
"""Recover the relay key from ten damaged plates and decrypt the message."""
import numpy as np

# Plates as shown in the video ('.' = erased cell) and the corner that holds
# the amber notch: TL = top-left, BL = bottom-left, None = mark lost.
PLATES = {
    'G9': ("Z..W.|.E...|G...C|.....|.B...", 'BL'),
    'M1': ("..B..|.R...|C....|I...H|.....", None),
    'W2': (".....|....N|.....|....L|..XVK", None),
    'Q3': ("...O.|...T.|.X.V.|.P...|L....", 'BL'),
    'H5': ("..B..|...A.|C..G.|.T..M|...Z.", None),
    'K6': ("...N.|.....|...C.|.E...|..ZF.", None),
    'F2': (".Z...|.....|...QP|...D.|...B.", 'BL'),
    'B7': (".....|M..I.|.....|S....|..B.V", None),
    'C3': ("O....|.E...|Z....|...V.|...YN", None),
    'D8': ("....Z|....U|.V...|S....|....F", 'TL'),
}
CIPHERTEXT = "QYUOYXOFOFROXOGFXPSKNFYFOIFWCNKEUFUOVAKN"
WORD_LENGTHS = [5, 8, 5, 8, 7, 3, 4]
CORRUPT_PLATES = 2

# Clockwise quarter turns that bring the notch back to the top-left.
TURNS = {'TL': [0], 'BL': [1], None: [0, 1, 2, 3]}


def build_states():
    """Row order of each state, top to bottom, as master row indices."""
    rows = [0, 1, 2, 3, 4]
    states = [rows[:]]
    for steps in (4, 3):
        for i in range(steps):
            rows[i], rows[i + 1] = rows[i + 1], rows[i]
            states.append(rows[:])
    return states


STATES = build_states()


def plate_options(grid_text, notch):
    """Every (turns, state) reading, as letter -> (master row, column)."""
    grid = np.array([list(row) for row in grid_text.split('|')])
    options = []
    for turns in TURNS[notch]:
        upright = np.rot90(grid, -turns)
        for state, order in enumerate(STATES):
            cells = {str(upright[r, c]): (order[r], c)
                     for r in range(5) for c in range(5)
                     if upright[r, c] != '.'}
            options.append((turns, state, cells))
    return options


NAMES = list(PLATES)
OPTIONS = {name: plate_options(*PLATES[name]) for name in NAMES}


def search(index, corrupt, used, by_letter, by_cell, trail, solutions):
    """Backtrack over plates, keeping letter <-> cell strictly one-to-one."""
    if index == len(NAMES):
        if corrupt == CORRUPT_PLATES:
            solutions.append((by_letter, trail))
        return
    name = NAMES[index]
    if corrupt < CORRUPT_PLATES:
        search(index + 1, corrupt + 1, used, by_letter, by_cell,
               trail + [(name, None, None)], solutions)
    for turns, state, cells in OPTIONS[name]:
        if used >> state & 1:
            continue
        if all(by_letter.get(letter, cell) == cell
               and by_cell.get(cell, letter) == letter
               for letter, cell in cells.items()):
            search(index + 1, corrupt, used | 1 << state,
                   {**by_letter, **cells},
                   {**by_cell, **{cell: l for l, cell in cells.items()}},
                   trail + [(name, state, turns)], solutions)


def decrypt(by_letter):
    """Move one row up (in the current state) and one column left."""
    by_cell = {cell: letter for letter, cell in by_letter.items()}
    plaintext = ''
    for n, symbol in enumerate(CIPHERTEXT):
        order = STATES[n // 5 % 8]
        row, col = by_letter[symbol]
        above = order[(order.index(row) - 1) % 5]
        plaintext += by_cell[above, (col - 1) % 5]
    return plaintext


def main():
    solutions = []
    search(0, 0, 0, {}, {}, [], solutions)
    print("Consistent assignments:", len(solutions))
    for by_letter, trail in solutions:
        print("Letters placed:", len(by_letter))
        by_cell = {cell: letter for letter, cell in by_letter.items()}
        print("Master square:")
        for r in range(5):
            print("  " + ' '.join(by_cell.get((r, c), '.') for c in range(5)))
        print("States:")
        genuine = [t for t in trail if t[1] is not None]
        for name, state, turns in sorted(genuine, key=lambda t: t[1]):
            print(f"  {state + 1}  {name}  turned {turns * 90} deg clockwise")
        print("Corrupt:", ', '.join(t[0] for t in trail if t[1] is None))

        plaintext = decrypt(by_letter)
        print("Plaintext:", plaintext)
        words, start = [], 0
        for length in WORD_LENGTHS:
            words.append(plaintext[start:start + length].lower())
            start += length
        print("Flag: BYPASS_CTF{" + '_'.join(words) + "}")


if __name__ == '__main__':
    main()
