"""Synchronize Group 7 attendance/activity CSVs from evidence filenames.

Dry-run by default. Pass --apply after reviewing the printed summary.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd


DEFAULT_SOURCE = Path("/mnt/c/Users/gksdm/OneDrive/Desktop/유한음/고려대학교/4-2/0. 출석 폴더(중요)")
DEFAULT_DATA = Path("/home/gksdm/kubaweb_data/current")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".heic", ".webp"}
OFFICIAL = {
    "전체 OT 출석": ("전체 OT", "2026-08-26"),
    "응원 OT 출석": ("응원 OT", "2026-08-29"),
    "고연전 출석": ("고연전", "2026-10-02"),
}
EVENT_DATES = {event: date for event, date in OFFICIAL.values()}
EVENT_DATES.update({"주말 조모임 1": "2026-09-19", "주말 조모임 2": "2026-10-04"})


def korean_members(users: pd.DataFrame) -> list[str]:
    rows = users[(users["조"].astype(str) == "7조") & (users["역할"].astype(str) != "buddy")]
    return sorted(set(rows["이름"].astype(str)) - {"유한음", "박상훈"})


def evidence_root(source: Path) -> Path:
    candidates = [source, source / "0. 출석 폴더(중요)"]
    for candidate in candidates:
        if (candidate / "1. 평일조모임(밥조)" / "7조").is_dir():
            return candidate
    raise FileNotFoundError("7조 출석 증빙 폴더를 찾을 수 없습니다.")


def names_in_file(path: Path, members: list[str]) -> set[str]:
    return {name for name in members if name in path.stem}


def compact_date(text: str) -> str:
    matches = re.findall(r"(?<!\d)(?:26)?(0[89]|10)[_\-]?(0[1-9]|[12]\d|3[01])(?!\d)", text)
    if not matches:
        raise ValueError(f"날짜를 찾을 수 없습니다: {text}")
    month, day = matches[-1]
    return f"2026-{month}-{day}"


def collect(source: Path, members: list[str]):
    root = evidence_root(source)
    activities: dict[tuple[str, str, str, str], dict] = {}
    attendance: dict[str, set[str]] = {}

    weekday = root / "1. 평일조모임(밥조)" / "7조"
    for path in weekday.rglob("*"):
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        date = compact_date(path.stem)
        session = "점심" if "점심" in path.stem else ("저녁" if "저녁" in path.stem else "")
        # 9월 17일은 점심 사진 한 장과 같은 저녁(춘자) 모임 사진 네 장으로 구성된다.
        if date == "2026-09-17" and not session:
            session = "저녁"
        for name in names_in_file(path, members):
            activities[(name, "밥조", date, session)] = {"name": name, "type": "밥조", "date": date, "event": "", "session": session, "source": path}

    weekend = root / "2.주말조모임" / "7조"
    weekend_attendees: dict[str, set[str]] = defaultdict(set)
    for path in weekend.rglob("*"):
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        relative = path.relative_to(weekend).parts
        folder = relative[0] if len(relative) > 1 else path.parent.name
        match = re.match(r"(\d{4})_(\d+)차", folder)
        if not match:
            continue
        date = f"2026-{match.group(1)[:2]}-{match.group(1)[2:]}"
        event = f"주말 조모임 {match.group(2)}"
        for name in names_in_file(path, members):
            activities[(name, event, date, "")] = {"name": name, "type": "주말 조모임", "date": date, "event": event, "session": "", "source": path}
            weekend_attendees[event].add(name)
    attendance.update(weekend_attendees)

    for directory, (event, date) in OFFICIAL.items():
        event_dir = root / directory / "7조"
        present = set()
        for path in event_dir.rglob("*") if event_dir.is_dir() else []:
            if path.suffix.lower() in IMAGE_SUFFIXES:
                present.update(names_in_file(path, members))
        attendance[event] = present
        for name in present:
            activities[(name, event, date, "")] = {"name": name, "type": "필수행사", "date": date, "event": event, "session": "", "source": event_dir}
    return activities, attendance


def sync_activity(df: pd.DataFrame, activities: dict) -> tuple[pd.DataFrame, int, int]:
    df = df.fillna("").copy()
    added = deduplicated = 0
    for item in activities.values():
        required_match = df["필수행사명"].astype(str) == item["event"] if item["type"] == "필수행사" else pd.Series(True, index=df.index)
        mask = ((df["이름"].astype(str) == item["name"]) & (df["유형"].astype(str) == item["type"]) &
                (df["날짜"].astype(str) == item["date"]) & required_match)
        indexes = list(df.index[mask])
        session = item.get("session", "")
        marker = f"[증빙세션:{session}]" if session else ""
        if marker:
            exact = [index for index in indexes if marker in str(df.at[index, "내용"])]
            if exact:
                indexes = exact
            elif session == "점심":
                indexes = [index for index in indexes if "점심" in str(df.at[index, "내용"])]
            elif session == "저녁":
                dinner = [index for index in indexes if "저녁" in str(df.at[index, "내용"]) or "춘자" in str(df.at[index, "내용"])]
                unmarked = [index for index in indexes if "[증빙세션:" not in str(df.at[index, "내용"])]
                indexes = dinner or unmarked
        if indexes:
            approved = [index for index in indexes if str(df.at[index, "승인상태"]) == "승인"]
            keep = approved[0] if approved else indexes[0]
            df.at[keep, "승인상태"] = "승인"
            if marker and marker not in str(df.at[keep, "내용"]):
                df.at[keep, "내용"] = (str(df.at[keep, "내용"]).strip() + " " + marker).strip()
            for index in indexes:
                if index != keep and str(df.at[index, "승인상태"]) == "승인":
                    df.at[index, "승인상태"] = "반려"
                    df.at[index, "반려사유"] = "7조 출석 증빙 동기화: 중복 기록"
                    deduplicated += 1
            continue
        row = {column: "" for column in df.columns}
        detail = item["event"] or item["type"]
        if session:
            detail += f" {session} {marker}"
        row.update({"이름": item["name"], "조": "7조", "날짜": item["date"], "유형": item["type"],
                    "내용": f"7조 출석 폴더 기준 반영: {detail}", "승인상태": "승인",
                    "제출시간": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "필수행사명": item["event"]})
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        added += 1
    return df, added, deduplicated


def sync_attendance(df: pd.DataFrame, members: list[str], attendance: dict) -> tuple[pd.DataFrame, int]:
    df = df.fillna("").copy()
    updated = 0
    for event, present in attendance.items():
        event_date = EVENT_DATES[event]
        for name in members:
            target = "출석" if name in present else "결석"
            mask = (df["이름"].astype(str) == name) & (df["일정명"].astype(str).str.replace(" ", "", regex=False) == event.replace(" ", ""))
            rows = list(df.index[mask])
            if rows:
                index = rows[-1]
                current = str(df.at[index, "상태"])
                # Evidence proves presence, but does not override a recorded late status.
                status = current if target == "출석" and current in {"출석", "참석", "지각", "공결"} else target
                df.at[index, "상태"] = status
                df.at[index, "날짜"] = event_date
                df.at[index, "조"] = "7조"
                for duplicate in rows[:-1]:
                    df = df.drop(index=duplicate)
                updated += 1
            else:
                df = pd.concat([df, pd.DataFrame([{"이름": name, "일정명": event, "상태": target, "날짜": event_date,
                                                   "조": "7조", "체크시간": "증빙동기화"}])], ignore_index=True)
                updated += 1
    return df.reset_index(drop=True), updated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    users = pd.read_csv(args.data_root / "data/users.csv").fillna("")
    members = korean_members(users)
    activities, attendance = collect(args.source, members)
    activity_path = args.data_root / "kuba_activity_db.csv"
    attendance_path = args.data_root / "kuba_attendance_db.csv"
    activity, added, deduped = sync_activity(pd.read_csv(activity_path), activities)
    att, att_updates = sync_attendance(pd.read_csv(attendance_path), members, attendance)
    print(f"7조 조원 {len(members)}명 / 증빙 활동 {len(activities)}건 / 활동 추가 {added}건 / 승인 중복 정리 {deduped}건 / 출석 반영 {att_updates}건")
    if not args.apply:
        print("Dry run입니다. --apply를 지정하면 반영합니다.")
        return
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = args.data_root / "data/backups" / f"group7_attendance_{stamp}"
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copy2(activity_path, backup / activity_path.name)
    shutil.copy2(attendance_path, backup / attendance_path.name)
    for path, frame in ((activity_path, activity), (attendance_path, att)):
        temporary = Path(f"{path}.{os.getpid()}.tmp")
        frame.to_csv(temporary, index=False)
        os.replace(temporary, path)
    print(f"반영 완료. 백업: {backup}")


if __name__ == "__main__":
    main()
