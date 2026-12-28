"""Minimal pcap + DNS reader (standard library only)."""
import struct
from collections import namedtuple

Query = namedtuple("Query", "time src dst sport ip_id udp_checksum txid qname")


def read_packets(path):
    """Yield (timestamp, raw_frame) for every record in a classic pcap file."""
    with open(path, "rb") as f:
        data = f.read()
    magic = data[:4]
    if magic == b"\xd4\xc3\xb2\xa1":
        endian = "<"
    elif magic == b"\xa1\xb2\xc3\xd4":
        endian = ">"
    else:
        raise ValueError("not a classic microsecond pcap file")
    pos = 24
    while pos + 16 <= len(data):
        sec, usec, caplen, _ = struct.unpack(endian + "IIII", data[pos:pos + 16])
        pos += 16
        yield sec + usec / 1e6, data[pos:pos + caplen]
        pos += caplen


def parse_qname(dns):
    """Return the labels of the first question as a list of byte strings."""
    labels, pos = [], 12
    while dns[pos]:
        length = dns[pos]
        labels.append(dns[pos + 1:pos + 1 + length])
        pos += 1 + length
    return labels


def dns_queries(path):
    """Return every IPv4/UDP DNS query in the capture, in packet order."""
    out = []
    for ts, frame in read_packets(path):
        if frame[12:14] != b"\x08\x00":          # IPv4 only
            continue
        ip = frame[14:]
        ihl = (ip[0] & 0x0F) * 4
        if ip[9] != 17:                          # UDP only
            continue
        udp = ip[ihl:]
        sport, dport, _, checksum = struct.unpack(">HHHH", udp[:8])
        if dport != 53:
            continue
        dns = udp[8:]
        out.append(Query(
            time=ts,
            src=".".join(map(str, ip[12:16])),
            dst=".".join(map(str, ip[16:20])),
            sport=sport,
            ip_id=struct.unpack(">H", ip[4:6])[0],
            udp_checksum=checksum,
            txid=struct.unpack(">H", dns[:2])[0],
            qname=parse_qname(dns),
        ))
    return out
