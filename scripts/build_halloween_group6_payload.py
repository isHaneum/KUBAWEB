import base64
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl

sys.stdout.reconfigure(encoding="utf-8")


def clean(value):
    return " ".join(str(value or "").split())


def key(value):
    return clean(value).casefold()


book_path = Path(sys.argv[1])
runtime_path = Path(sys.argv[2])
runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
source_lookup = {
    key(item.get("name")): item
    for item in runtime.get("source_entries", [])
    if item.get("group") == "Group 6"
}

sheet = openpyxl.load_workbook(book_path, data_only=True)["Group 6"]
base = datetime.fromtimestamp(book_path.stat().st_mtime)
entries = []
selected_names = []
for row in range(2, sheet.max_row + 1):
    name = clean(sheet.cell(row, 3).value)
    if not name:
        continue
    color = sheet.cell(row, 3).fill.fgColor.rgb if sheet.cell(row, 3).fill.fill_type else None
    source = source_lookup.get(key(name), {})
    submitted_at = clean(sheet.cell(row, 1).value) or source.get("submitted_at")
    if not submitted_at:
        submitted_at = (base + timedelta(seconds=row)).isoformat(timespec="seconds")
    entries.append({
        "name": name,
        "submitted_at": submitted_at,
        "roster_order": row - 1,
        "promoted_from_waitlist": color == "FFFFFF00",
    })
    if color in {"FF92D050", "FFFFFF00"}:
        selected_names.append(name)

if len(selected_names) != 78:
    raise RuntimeError(f"Expected 78 selected Group 6 names, found {len(selected_names)}")

payload = {
    "updated_at": datetime.now().isoformat(timespec="seconds"),
    "groups": {
        "Group 6": {
            "source": book_path.name,
            "selected_names": selected_names,
            "entries": entries,
        }
    },
}
encoded = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("ascii")
print(encoded)
