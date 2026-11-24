import json
import sys
from collections import Counter
from pathlib import Path

import openpyxl

sys.stdout.reconfigure(encoding="utf-8")


def color_key(color):
    if not color:
        return None
    if color.type == "rgb":
        return f"rgb:{color.rgb}"
    if color.type == "indexed":
        return f"indexed:{color.indexed}"
    if color.type == "theme":
        return f"theme:{color.theme}:tint:{color.tint}"
    return f"{color.type}:{color.value}"


def inspect(path):
    workbook = openpyxl.load_workbook(path, data_only=False)
    result = {"path": str(Path(path).resolve()), "sheets": []}
    for sheet in workbook.worksheets:
        fills = Counter()
        rows = []
        for row in sheet.iter_rows():
            values = [cell.value for cell in row]
            if not any(value not in (None, "") for value in values):
                continue
            cell_fills = []
            for cell in row:
                fill = None
                if cell.fill and cell.fill.fill_type:
                    fill = color_key(cell.fill.fgColor)
                    fills[fill] += 1
                cell_fills.append(fill)
            rows.append({"row": row[0].row, "values": values, "fills": cell_fills})
        result["sheets"].append({
            "title": sheet.title,
            "max_row": sheet.max_row,
            "max_column": sheet.max_column,
            "fill_counts": dict(fills),
            "rows": rows,
        })
    return result


print(json.dumps([inspect(path) for path in sys.argv[1:]], ensure_ascii=False, indent=2, default=str))
