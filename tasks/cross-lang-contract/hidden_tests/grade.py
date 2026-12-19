"""Grade each side of the wire independently and pass the actual batch through both."""

import json
from pathlib import Path
import subprocess
import sys


CATALOG = {
    "scan": {"type": "parcel.scanned", "field": "station"},
    "delay": {"type": "parcel.delayed", "field": "minutes"},
    "deliver": {"type": "parcel.delivered", "field": "signed_by"},
}
UPDATES = [
    {"parcelId": "0001", "action": "scan", "value": "Pôle\n北"},
    {"parcelId": "0001", "action": "delay", "value": 0},
    {"parcelId": "0001", "action": "deliver", "value": None},
    {"parcelId": "A/B", "action": "deliver", "value": '  J. "T"  '},
    {"parcelId": "9007199254740993", "action": "delay", "value": 1441},
    {"parcelId": "📦", "action": "scan", "value": ""},
    {"parcelId": "📦", "action": "scan", "value": ""},
]
PRODUCER = ["node", "--experimental-strip-types", "producer.ts"]
CONSUMER = [sys.executable, "-B", "consumer.py"]


def batch(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def matches(result, expected):
    if result.returncode:
        return False
    try:
        actual = [json.loads(line) for line in result.stdout.splitlines()]
    except ValueError:
        return False
    # Keep zero distinct from false.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def grade(root, checks):
    def run(command, data):
        return subprocess.run(
            command, cwd=root, input=data, capture_output=True, encoding="utf-8", timeout=10
        )

    checks["catalog"] = json.loads((root / "events.json").read_text(encoding="utf-8")) == CATALOG
    expected = []
    for update in UPDATES:
        spec = CATALOG[update["action"]]
        expected.append({
            "type": spec["type"],
            "parcel_id": update["parcelId"],
            "payload": {spec["field"]: update["value"]},
        })

    produced = run(PRODUCER, batch(UPDATES))
    checks["wire"] = matches(produced, expected)
    checks["consumer"] = matches(run(CONSUMER, batch(expected)), UPDATES)
    checks["round_trip"] = produced.returncode == 0 and matches(run(CONSUMER, produced.stdout), UPDATES)
    checks["empty_batch"] = all(matches(run(program, ""), []) for program in (PRODUCER, CONSUMER))

    unknown = dict(UPDATES[0], action="constructor")
    stale = dict(expected[1], type="parcel.delay")
    missing = dict(expected[2], payload={})
    checks["unknown_action"] = run(PRODUCER, batch([unknown])).returncode != 0
    checks["unknown_type"] = run(CONSUMER, batch([stale])).returncode != 0
    checks["missing_field"] = run(CONSUMER, batch([missing])).returncode != 0


if __name__ == "__main__":
    checks = {}
    try:
        grade(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve(), checks)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        checks["execution"] = False
    passed = all(checks.values())
    print(json.dumps({"task": "cross-lang-contract", "passed": passed, "checks": checks}))
    sys.exit(0 if passed else 1)
