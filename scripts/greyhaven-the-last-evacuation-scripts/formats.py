"""Read the parts of PNG, PCAP and FAT12 used by the Greyhaven evidence."""

import json
import struct
from ipaddress import IPv4Address


def png_text(blob):
    if blob[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG signature")
    fields = {}
    offset = 8
    while offset + 12 <= len(blob):
        length, kind = struct.unpack_from(">I4s", blob, offset)
        if kind == b"tEXt":
            name, value = blob[offset + 8 : offset + 8 + length].split(b"\0", 1)
            fields[name.decode("latin-1")] = value.decode("latin-1")
        if kind == b"IEND":
            return fields
        offset += length + 12
    raise ValueError("Missing PNG IEND chunk")


def recorder_acks(blob):
    if blob[:4] != b"\xd4\xc3\xb2\xa1" or struct.unpack_from("<I", blob, 20)[0] != 1:
        raise ValueError("Expected a little-endian Ethernet PCAP")

    offset = 24
    while offset < len(blob):
        _, _, length, _ = struct.unpack_from("<IIII", blob, offset)
        packet = blob[offset + 16 : offset + 16 + length]
        offset += 16 + length
        if len(packet) < 42 or packet[12:14] != b"\x08\x00" or packet[23] != 17:
            continue
        if IPv4Address(packet[26:30]) != IPv4Address("192.0.2.30"):
            continue
        udp = 14 + 4 * (packet[14] & 15)
        source, destination, udp_length, _ = struct.unpack_from(">HHHH", packet, udp)
        if 48100 not in (source, destination):
            continue
        record = json.loads(packet[udp + 8 : udp + udp_length])
        if record["event"] == "ACK":
            yield record


def fat12_records(blob):
    bytes_per_sector, sectors_per_cluster, reserved, fat_count, root_count = (
        struct.unpack_from("<HBHBH", blob, 11)
    )
    sectors_per_fat = struct.unpack_from("<H", blob, 22)[0]
    root = (reserved + fat_count * sectors_per_fat) * bytes_per_sector
    root_size = root_count * 32
    data_start = root + ((root_size + bytes_per_sector - 1) // bytes_per_sector) * bytes_per_sector
    fat_start = reserved * bytes_per_sector
    cluster_size = sectors_per_cluster * bytes_per_sector

    for offset in range(root, root + root_size, 32):
        entry = blob[offset : offset + 32]
        if entry[0] == 0:
            return
        if entry[0] == 0xE5 or entry[11] & 0x18 or entry[8:11] != b"REC":
            continue
        cluster, size = struct.unpack_from("<HI", entry, 26)
        payload = bytearray()
        visited = set()
        while len(payload) < size:
            if cluster < 2 or cluster >= 0xFF0 or cluster in visited:
                raise ValueError("Invalid FAT12 cluster chain")
            visited.add(cluster)
            start = data_start + (cluster - 2) * cluster_size
            payload.extend(blob[start : start + cluster_size])
            pair = struct.unpack_from("<H", blob, fat_start + cluster + cluster // 2)[0]
            cluster = (pair >> 4 if cluster & 1 else pair) & 0xFFF
        filename = entry[:8].decode("ascii").rstrip() + ".REC"
        yield filename, json.loads(payload[:size])
