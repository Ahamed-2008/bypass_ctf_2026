"""Recover each medium's clock offset from the CLK2 records, ignoring planted outliers.

Usage: python3 clocks.py records.pkl      (records.pkl comes from parse.py)

Every CLK2 record pairs a reference tick with a medium's local tick. Honest records agree on
local - ref to within a few ticks, so the offset is the median of the densest cluster.
chain.py uses the results as its OFF table.
"""
import collections, pickle, statistics, sys

WINDOW = 8  # same tolerance chain.py uses when it looks for fragments


def offsets(records):
    diffs = collections.defaultdict(list)
    for r in records:
        diffs[r['medium']].append(r['local'] - r['ref'])
    out = {}
    for medium, ds in sorted(diffs.items()):
        cluster = max(([d for d in ds if abs(d - c) <= WINDOW] for c in set(ds)), key=len)
        out[medium] = (round(statistics.median(cluster)), len(cluster), len(ds))
    return out


if __name__ == '__main__':
    with open(sys.argv[1], 'rb') as f:
        records = pickle.load(f)[b'CLK2']
    for medium, (offset, used, total) in offsets(records).items():
        print(f'medium {medium}: offset {offset:+d} ({used} of {total} clock records agree)')
