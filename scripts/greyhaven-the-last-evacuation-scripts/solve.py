#!/usr/bin/env python3
"""Trace the Greyhaven evidence and print the flag for the single accepted case."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta
from email import policy
from email.parser import BytesParser
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import zipfile

from formats import fat12_records, png_text, recorder_acks


REVIEW_ROLES = {"MEDICAL_REVIEW", "GATE_REVIEW"}


def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def utc(value):
    return datetime.fromisoformat(value.removesuffix("Z"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def matches(left, right, fields):
    return all(left[field] == right[field] for field in fields)


def query(db, statement, *params):
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(statement, params)]


def committed_runs(f):
    dispatches = [
        row for row in csv_rows(f("dispatch_register.csv"))
        if (row["gate"], row["packet_class"], row["state"]) == ("WEST", "EVACUATION", "ISSUED")
        and row["seal"].endswith("7C2F")
        and "2034-09-17T19:28:55Z" <= row["issued_utc"] <= "2034-09-17T19:29:20Z"
    ]
    badges = {row["badge"]: row for row in csv_rows(f("badge_directory.csv"))}
    offsets = {
        row["workstation"]: timedelta(seconds=int(row["offset_seconds"]))
        for row in csv_rows(f("clock_calibration.csv")) if row["quality"] == "LOCKED"
    }
    readers = csv_rows(f("reader_events.csv"))
    events = [json.loads(line) for line in f("workstation_events.jsonl").read_text().splitlines()]
    for dispatch in dispatches:
        for reader in readers:
            if not matches(dispatch, reader, ("dispatch_id", "seal")):
                continue
            if (reader["decision"], reader["presence"]) != ("GRANTED", "VERIFIED"):
                continue
            badge = badges[reader["badge"]]
            login = reader["event_utc"]
            if badge["state"] != "ACTIVE" or not badge["valid_from_utc"] <= login <= badge["valid_until_utc"]:
                continue
            for event in events:
                if event["event_type"] != "EXPORT_COMMIT":
                    continue
                if not matches(reader, event, ("dispatch_id", "session_id", "workstation")):
                    continue
                commit = utc(event["local_timestamp"]) - offsets[event["workstation"]]
                if utc(login) <= commit <= utc(login) + timedelta(seconds=120):
                    yield dispatch, reader, event["run_id"], commit


def accepted_receipts(root, f, run_id, dispatch_id, scans):
    parser = BytesParser(policy=policy.default)
    for path in sorted(root.rglob("*.eml")):
        message = parser.parsebytes(path.read_bytes())
        if (message["X-Relay-Run"], message["X-Relay-Status"]) != (run_id, "ACCEPTED"):
            continue
        if f"Dispatch {dispatch_id}" not in message.get_body().get_content().splitlines():
            continue
        message_id = str(message["Message-ID"]).strip("<>")
        downloads = query(
            f("RelayBrowser.sqlite"),
            """SELECT * FROM visits JOIN downloads USING (visit_id)
               WHERE source_message = ? AND http_status = 200 AND state = 'COMPLETE'""",
            message_id,
        )
        for download in downloads:
            for scan in scans:
                if (scan["CaptureState"], scan["DownloadGUID"], scan["Station"]) == (
                    "FINAL", download["download_guid"], download["station"]
                ):
                    yield message_id, download, scan


def reconstruct(f, transaction):
    candidates = defaultdict(list)
    for row in csv_rows(f("recovery_catalog.csv")):
        if row["bundle_id"] != transaction["bundle_id"] or int(row["revision"]) != transaction["revision"]:
            continue
        blob = f(row["filename"]).read_bytes()
        if len(blob) != int(row["length"]):
            raise ValueError(f"Unexpected fragment size: {row['filename']}")
        candidates[int(row["fragment_index"])].append((row["filename"], blob))
    if not candidates:
        return
    for combination in product(*(candidates[i] for i in sorted(candidates))):
        material = b"".join(blob for _, blob in combination)
        if digest(material) == transaction["document_sha256"]:
            yield json.loads(material), [name for name, _ in combination]


def closed_manifests(f, dispatch, document):
    blackout = re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", f("relay_blackout.txt").read_text()).group()
    snapshots = query(
        f("immutable_catalog.sqlite"),
        """SELECT * FROM snapshots
           WHERE archive_key = ? AND revision = ? AND state = 'VERIFIED' AND created_utc <= ?
           ORDER BY created_utc DESC LIMIT 1""",
        document["archive_key"], document["revision"], blackout,
    )
    for snapshot in snapshots:
        with zipfile.ZipFile(f("sealed_registers.zip")) as archive:
            member = archive.read(snapshot["member_name"])
        if digest(member) != snapshot["member_sha256"]:
            continue
        manifest = json.loads(member)
        if not matches(manifest, document, ("archive_key", "revision", "manifest_id")):
            continue
        if (manifest["seal"], manifest["content_state"], manifest["registry"], manifest["origin"]) != (
            dispatch["seal"], "SEALED", "EVACUATION CLEARANCE REGISTER", "WEST-RELAY"
        ):
            continue

        reviews = defaultdict(dict)
        for row in sorted(csv_rows(f("closure_review.csv")), key=lambda row: row["record_utc"]):
            if row["manifest_id"] == manifest["manifest_id"] and row["member_sha256"] == snapshot["member_sha256"]:
                reviews[row["closure_id"]][row["reviewer_role"]] = row["decision"]
        closures = [
            closure for closure, roles in reviews.items()
            if all(roles.get(role) == "ACCEPTED" for role in REVIEW_ROLES)
        ]
        yield snapshot, manifest, closures


def solve(root):
    files = {path.name: path for path in root.rglob("*") if path.is_file()}
    f = files.__getitem__
    scans = [png_text(path.read_bytes()) for path in root.rglob("*.png")]
    acks = list(recorder_acks(f("relay_link.pcap").read_bytes()))
    records = list(fat12_records(f("field_recorder.img").read_bytes()))
    flags = set()
    for dispatch, login, run, commit in committed_runs(f):
        dispatch_id = dispatch["dispatch_id"]
        print(f"Candidate {dispatch_id} -> {run}, session {login['session_id']}, commit {commit.isoformat()}Z")
        for message_id, download, scan in accepted_receipts(root, f, run, dispatch_id, scans):
            for ack in acks:
                if (ack["station"], ack["capture_id"]) != (scan["Station"], scan["CaptureID"]):
                    continue
                for filename, record in records:
                    if record["state"] != "COMMITTED" or not matches(record, ack, ("volume", "record_tag", "capture_id")):
                        continue
                    transactions = query(
                        f("archive_audit.sqlite"),
                        """SELECT * FROM transactions
                           WHERE journal_ref = ? AND record_id = ? AND state = 'COMMITTED'""",
                        record["journal_ref"], record["record_id"],
                    )
                    for transaction in transactions:
                        for document, fragments in reconstruct(f, transaction):
                            if document["source_record"] != record["record_id"]:
                                continue
                            for snapshot, manifest, closures in closed_manifests(f, dispatch, document):
                                print(f"  Receipt {message_id} -> {download['download_guid']} -> {scan['Station']}/{scan['CaptureID']} -> {ack['ack_id']}")
                                print(f"  Recorder {filename}/{record['record_id']} -> {transaction['transaction_id']}")
                                print(f"  Fragments {', '.join(fragments)} -> {document['archive_key']} revision {document['revision']}")
                                print(f"  Register {snapshot['member_name']}/{manifest['manifest_id']}, {manifest['entries']} entries, closures: {', '.join(closures) or 'none'}")
                                for closure in closures:
                                    answers = (run, ack["ack_id"], document["archive_key"], closure)
                                    flags.add("BYPASS_CTF{" + "_".join(answers) + "}")
    if len(flags) != 1:
        raise SystemExit(f"Expected one accepted flag, found {len(flags)}")
    print(flags.pop())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="The original Greyhaven challenge ZIP")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="greyhaven-") as tmp, zipfile.ZipFile(args.archive) as archive:
        archive.extractall(tmp)
        solve(Path(tmp))


if __name__ == "__main__":
    main()
