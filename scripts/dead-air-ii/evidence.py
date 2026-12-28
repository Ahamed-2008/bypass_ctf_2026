"""Evidence transcribed from the Dead Air II terminal (run 9BB0DA2C64)."""

# --- Dispatch: (voice, X, relation, Y, reply)
CALLS = [
    ("B", "B", "parity", "D", True),  ("F", "E", "next", "F", True),
    ("F", "H", "next", "E", True),    ("A", "B", "earlier", "A", False),
    ("H", "C", "earlier", "F", False), ("A", "A", "parity", "D", False),
    ("B", "E", "parity", "G", True),  ("E", "F", "three", "H", False),
    ("D", "A", "next", "H", False),   ("E", "H", "next", "C", False),
    ("G", "F", "earlier", "A", True), ("C", "C", "parity", "H", True),
    ("G", "H", "three", "C", False),  ("C", "E", "earlier", "G", True),
    ("D", "D", "earlier", "B", False), ("H", "G", "next", "H", True),
]
REPLAY_SLOTS = {2, 5, 8}  # from Memory: arrival positions, not caller IDs

# --- Power
SAMPLES = [("45062", "DCA", "41240"), ("24504", "FC", "62546"), ("34101", "BD", "54445")]
STRIPS = [("55201", "ACEDBF"), ("10606", "ADBEFC"), ("06145", "FDCEAB")]

# --- Floor plan (rows 1-6 run south, columns A-F run east)
PLAN = ["..##+.", "..|..#", "...##.", "..+.|.", "#.*#..", "..*..."]
START = ("F1", "B6")                      # Mira, Dev
EXITS = {"East": ("E5", "F1"), "West": ("F6", "E2")}

# --- Radio
TAPES = {"A": "5340126", "B": "0156432", "C": "1340625", "D": "6310542",
         "E": "2601453", "F": "1230465", "G": "5041326", "H": "4035261"}
BENCH = [(1, 0), (3, 2), (6, 5)]          # (pulse, head) with the input held at zero

# --- Console: plate -> (screw, offsets as (east, south))
PLATES = {
    "A": ("E2", [(-1, -1), (0, -1), (0, 0), (1, 0)]),
    "B": ("D6", [(3, 0), (2, 0), (1, 0), (0, 0)]),
    "C": ("C5", [(1, 2), (1, 1), (0, 1), (0, 0)]),
    "D": ("F6", [(-1, 2), (-1, 1), (0, 1), (0, 0)]),
    "E": ("C2", [(0, 0), (1, 0), (1, -1), (2, -1)]),
    "F": ("A1", [(0, 0), (0, -1), (-1, 0), (-1, -1)]),
    "G": ("E1", [(0, 2), (0, 1), (1, 1), (0, 0)]),
    "H": ("A5", [(0, -2), (0, -1), (0, 0), (1, 0)]),
    "I": ("F4", [(-1, 0), (0, 0), (0, 1), (1, 0)]),
}

# --- Memory: (caller, from, stride, to). Socket 1 is J.
BEADS = "ABCDEFGHJKLMNPQ"
FILM = [("B", "P", 1, "N"), ("F", "Q", 2, "N"), ("F", "F", 3, "B"), ("H", "E", 1, "Q"),
        ("B", "J", 4, "F"), ("D", "C", 1, "A"), ("H", "M", 3, "D"), ("G", "G", 4, "A"),
        ("G", "Q", 3, "H"), ("A", "C", 2, "F"), ("A", "H", 2, "L"), ("E", "K", 1, "H"),
        ("C", "N", 2, "A"), ("E", "D", 4, "N"), ("D", "H", 3, "M")]

# --- Isolation: (group, pad I, pad II, meter). M/R/C = Memory/Radio/Console code.
# At least one mid-table row was not transcribed; these already fix a unique answer.
METERS = [
    ("CENUVW", "M10", "R2", 24), ("BCDIOU", "M2", "C25", 30), ("MORSTY", "M14", "R1", 23),
    ("IJKLQW", "M2", "R3", 17), ("IJKLMP", "R4", "C21", 13), ("AELSTU", "R9", "M13", 26),
    ("HIPQRW", "C10", "R7", 24), ("FOPQV", "C28", "R3", 18), ("BCDIKM", "C16", "M9", 5),
    ("ABSTU", "R1", "M5", 18), ("CQRSXY", "C26", "R9", 24), ("EFGLU", "M13", "R14", 27),
    ("AMNOQT", "M12", "R14", 33), ("DEFKN", "M11", "C9", 29), ("BCDEIK", "M2", "R1", 15),
    ("DEFGKV", "C19", "M4", 34), ("BOPQV", "M5", "C12", 27), ("NOPQV", "C8", "R2", 17),
    ("BFGHMW", "M5", "C3", 32), ("GLMNSX", "C35", "M6", 26),
]
