"""Stage 1: list every query, decode the decoy name and split the transaction IDs.

Usage: python3 inspect_pcap.py capture.pcap
"""
import sys

from pcap_core import dns_queries


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "capture.pcap"
    queries = dns_queries(path)

    print(" #  time      sport  ip_id   udpsum  txid    high low")
    start = queries[0].time
    for i, q in enumerate(queries):
        high, low = q.txid >> 8, q.txid & 0xFF
        print(f"{i:2d}  +{q.time - start:7.3f}  {q.sport}  0x{q.ip_id:04x}  "
              f"0x{q.udp_checksum:04x}  0x{q.txid:04x}  {chr(high)!r:4} {low:02x}")

    names = {b".".join(q.qname) for q in queries}
    print("\ndistinct names :", len(names))
    for name in names:
        print("name           :", name.decode())
        print("first label    :", bytes.fromhex(name.split(b".")[0].decode()).decode())

    print("txid high bytes:", bytes(q.txid >> 8 for q in queries).decode())
    print("txid low bytes :", bytes(q.txid & 0xFF for q in queries).hex())


if __name__ == "__main__":
    main()
