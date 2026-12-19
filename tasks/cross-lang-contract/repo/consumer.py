import json
from pathlib import Path
import sys

catalog = json.loads(Path(__file__).with_name("events.json").read_text(encoding="utf-8"))
by_type = {spec["type"]: (action, spec["field"]) for action, spec in catalog.items()}


def decode(event):
    action, field = by_type[event["type"]]
    return {
        "parcelId": event["parcel_id"],
        "action": action,
        "value": event[field],
    }


if __name__ == "__main__":
    try:
        for line in sys.stdin:
            if line.strip():
                print(json.dumps(decode(json.loads(line))))
    except (KeyError, TypeError, ValueError) as error:
        sys.exit(f"Invalid parcel event ({error})")
