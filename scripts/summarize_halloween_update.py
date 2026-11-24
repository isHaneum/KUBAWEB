import json
import sys
from collections import Counter
from pathlib import Path

import openpyxl

sys.stdout.reconfigure(encoding="utf-8")


def clean(value):
    return " ".join(str(value or "").split())


def key(value):
    return clean(value).casefold()


book_path = Path(sys.argv[1])
runtime_path = Path(sys.argv[2])
book = openpyxl.load_workbook(book_path, data_only=True)
runtime = json.loads(runtime_path.read_text(encoding="utf-8"))

summary = {"path": str(book_path.resolve()), "sheets": {}}
for sheet in book.worksheets:
    fills = Counter()
    colored = []
    for row in range(1, sheet.max_row + 1):
        name = clean(sheet.cell(row, 3).value)
        color = sheet.cell(row, 3).fill.fgColor.rgb if sheet.cell(row, 3).fill.fill_type else None
        if color:
            fills[color] += 1
        if name and color:
            colored.append({"row": row, "name": name, "color": color})
    summary["sheets"][sheet.title] = {
        "max_row": sheet.max_row,
        "max_column": sheet.max_column,
        "fill_counts_column_c": dict(fills),
        "colored": colored,
    }

if "Group 6" in book.sheetnames:
    sheet = book["Group 6"]
    final = []
    for row in range(2, sheet.max_row + 1):
        name = clean(sheet.cell(row, 3).value)
        color = sheet.cell(row, 3).fill.fgColor.rgb if sheet.cell(row, 3).fill.fill_type else None
        if name and color in {"FF92D050", "FFFFFF00"}:
            final.append(name)
    current = [clean(item.get("name")) for item in runtime["tokens"].values() if item.get("group") == "Group 6"]
    final_keys = {key(name) for name in final}
    current_keys = {key(name) for name in current}
    summary["group6_compare"] = {
        "final_count": len(final),
        "current_count": len(current),
        "removed": [name for name in current if key(name) not in final_keys],
        "added": [name for name in final if key(name) not in current_keys],
        "final": final,
    }

if "Group 7" in book.sheetnames:
    sheet = book["Group 7"]
    summary["group7_waitlist_promoted"] = [
        clean(sheet.cell(row, 3).value)
        for row in range(2, sheet.max_row + 1)
        if clean(sheet.cell(row, 3).value)
        and sheet.cell(row, 3).fill.fill_type
        and sheet.cell(row, 3).fill.fgColor.rgb == "FFFFFF00"
    ]

print(json.dumps(summary, ensure_ascii=False, indent=2))
