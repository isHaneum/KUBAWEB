import json
import sys
import base64
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from app.api import halloween


def clean(value):
    return " ".join(str(value or "").split())


def key(value):
    return clean(value).casefold()


payload = json.loads(base64.b64decode(sys.stdin.read().strip()).decode("utf-8"))
before = halloween.load_data(force=True)
before_names = {
    group: {key(entry.get("name")): clean(entry.get("name")) for entry in before["tokens"].values() if entry.get("group") == group}
    for group in payload["groups"]
}


def apply_overrides(data):
    data.setdefault("manual_rosters", {})
    selected_keys = set()
    for group, roster in payload["groups"].items():
        selected_keys.update((group, key(name)) for name in roster["selected_names"])
        data["manual_rosters"][group] = {
            "updated_at": payload["updated_at"],
            "source": roster["source"],
            "entries": roster["entries"],
        }

    restored = []
    for cancellation in list(data.get("cancellations", [])):
        cancellation_key = (cancellation.get("group"), key(cancellation.get("name")))
        if cancellation.get("status") in {"approved", "cancelled"} and cancellation_key in selected_keys:
            result = halloween._restore_cancellation(data, cancellation["id"], "Roster import")
            if result.get("error"):
                raise RuntimeError(result["error"])
            restored.append(cancellation.get("name"))

    data["audit"].append({
        "action": "manual_roster_imported",
        "at": payload["updated_at"],
        "groups": list(payload["groups"]),
        "sources": {group: roster["source"] for group, roster in payload["groups"].items()},
        "restored": restored,
    })
    data["audit"] = data["audit"][-1000:]
    return {"restored": restored}


override_result = halloween._mutate(apply_overrides)
rows = [dict(item) for item in halloween.load_data(force=True).get("source_entries", [])]
sync_result = halloween.sync_from_rows(rows)
after = halloween.load_data(force=True)

changes = {}
for group, roster in payload["groups"].items():
    selected = {key(name): clean(name) for name in roster["selected_names"]}
    active = {
        key(entry.get("name")): clean(entry.get("name"))
        for entry in after["tokens"].values()
        if entry.get("group") == group
    }
    if set(active) != set(selected):
        raise RuntimeError(
            f"{group} verification failed: missing={sorted(set(selected) - set(active))}, extra={sorted(set(active) - set(selected))}"
        )
    changes[group] = {
        "removed": [name for item_key, name in before_names[group].items() if item_key not in selected],
        "issued": [name for item_key, name in active.items() if item_key not in before_names[group]],
        "active_count": len(active),
    }

print(json.dumps({
    "success": True,
    "restored": override_result["restored"],
    "sync": sync_result,
    "changes": changes,
}, ensure_ascii=False, indent=2))
