import json
import sys
import base64
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl

sys.stdout.reconfigure(encoding="utf-8")


def clean(value):
    return " ".join(str(value or "").split())


def key(value):
    return clean(value).casefold()


group1_path = Path(sys.argv[1])
group6_path = Path(sys.argv[2])
runtime_path = Path(sys.argv[3])
data = json.loads(runtime_path.read_text(encoding="utf-8"))

source_lookup = {
    (item.get("group"), key(item.get("name"))): item
    for item in data.get("source_entries", [])
}


def timestamp_for(group, name, position, base):
    source = source_lookup.get((group, key(name)))
    if source and source.get("submitted_at"):
        return source["submitted_at"]
    return (base + timedelta(seconds=position)).isoformat(timespec="seconds")


group1_sheet = openpyxl.load_workbook(group1_path, data_only=True).active
group1_base = datetime.fromtimestamp(group1_path.stat().st_mtime)
group1_entries = []
for row in range(1, group1_sheet.max_row + 1):
    name = clean(group1_sheet.cell(row, 3).value)
    if not name:
        continue
    group1_entries.append({
        "name": name,
        "submitted_at": timestamp_for("Group 1", name, row, group1_base),
        "roster_order": row,
        "promoted_from_waitlist": ("Group 1", key(name)) not in source_lookup and row <= 80,
    })

group6_sheet = openpyxl.load_workbook(group6_path, data_only=True)["Group 6"]
group6_base = datetime.fromtimestamp(group6_path.stat().st_mtime)
group6_entries = []
for row in range(2, group6_sheet.max_row + 1):
    name = clean(group6_sheet.cell(row, 3).value)
    if not name:
        continue
    raw_timestamp = group6_sheet.cell(row, 1).value
    submitted_at = clean(raw_timestamp) or timestamp_for("Group 6", name, row, group6_base)
    group6_entries.append({
        "name": name,
        "submitted_at": submitted_at,
        "roster_order": row - 1,
        "promoted_from_waitlist": group6_sheet.cell(row, 3).fill.fgColor.rgb == "FFFFFF00",
    })

payload = {
    "updated_at": datetime.now().isoformat(timespec="seconds"),
    "groups": {
        "Group 1": {
            "source": group1_path.name,
            "selected_names": [item["name"] for item in group1_entries[:80]],
            "entries": group1_entries,
        },
        "Group 6": {
            "source": group6_path.name,
            "selected_names": [item["name"] for item in group6_entries[:78]],
            "entries": group6_entries,
        },
    },
}
encoded = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("ascii")
print(encoded)
