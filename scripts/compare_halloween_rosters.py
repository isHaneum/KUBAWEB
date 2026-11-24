import json
import sys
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

group1_sheet = openpyxl.load_workbook(group1_path, data_only=True).active
group1_final = [clean(group1_sheet.cell(row, 3).value) for row in range(1, 81)]

group6_sheet = openpyxl.load_workbook(group6_path, data_only=True)["Group 6"]
group6_final = []
group6_promoted = []
for row in range(2, group6_sheet.max_row + 1):
    name = clean(group6_sheet.cell(row, 3).value)
    if not name:
        continue
    color = group6_sheet.cell(row, 3).fill.fgColor.rgb
    if color in {"FF92D050", "FFFFFF00"}:
        group6_final.append(name)
    if color == "FFFFFF00":
        group6_promoted.append(name)

data = json.loads(runtime_path.read_text(encoding="utf-8"))


def current(group):
    values = [entry for entry in data["tokens"].values() if entry.get("group") == group]
    values.sort(key=lambda entry: (entry.get("rank") is None, entry.get("rank") or 10**9, entry.get("submitted_at", "")))
    return [clean(entry.get("name")) for entry in values]


def compare(group, final_names):
    current_names = current(group)
    current_keys = {key(name) for name in current_names}
    final_keys = {key(name) for name in final_names}
    return {
        "current_count": len(current_names),
        "final_count": len(final_names),
        "removed": [name for name in current_names if key(name) not in final_keys],
        "added": [name for name in final_names if key(name) not in current_keys],
        "final": final_names,
    }


output = {
    "group1": compare("Group 1", group1_final),
    "group6": compare("Group 6", group6_final),
    "group6_promoted_yellow": group6_promoted,
    "relevant_cancellations": [
        item for item in data.get("cancellations", []) if item.get("group") in {"Group 1", "Group 6"}
    ],
    "group1_source_tail": [
        {"name": clean(item.get("name")), "rank": item.get("rank"), "eligible": item.get("eligible"), "status": item.get("cancellation_status")}
        for item in data.get("source_entries", [])
        if item.get("group") == "Group 1" and (item.get("rank") or 0) >= 74
    ],
    "group6_source_tail": [
        {"name": clean(item.get("name")), "rank": item.get("rank"), "eligible": item.get("eligible"), "status": item.get("cancellation_status")}
        for item in data.get("source_entries", [])
        if item.get("group") == "Group 6" and (item.get("rank") or 0) >= 72
    ],
}
print(json.dumps(output, ensure_ascii=False, indent=2))
