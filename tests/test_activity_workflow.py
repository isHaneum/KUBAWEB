import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.requests import Request

from app import scoring
from app.api import activities
from app.auth.dependencies import User
from app.config import OFFICIAL_EVENTS


def _request(path: str = "/api/activities/") -> Request:
    return Request({
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("test", 1234),
        "server": ("test", 80),
    })


def _png_upload(name: str, color: str) -> UploadFile:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 24), color).save(buffer, "PNG")
    buffer.seek(0)
    return UploadFile(file=buffer, filename=name)


class ActivityConfigurationTests(unittest.TestCase):
    def test_fall_event_dates_and_tbd_events(self):
        events = {event["name"]: event for event in OFFICIAL_EVENTS}
        self.assertEqual(events["조원 OT"]["date"], "2026-08-21")
        self.assertEqual(events["전체 OT"]["date"], "2026-08-26")
        self.assertEqual(events["전체 OT"]["location"], "인촌기념관")
        self.assertEqual(events["응원 OT"]["date"], "2026-08-29")
        self.assertEqual(events["Field Day"]["date"], "")
        self.assertEqual(events["ISF"]["date"], "")
        self.assertNotIn("City Tour", events)

    def test_tbd_events_do_not_receive_attendance_penalties(self):
        with patch.object(scoring, "load_csv", return_value=pd.DataFrame()):
            statuses = {item["name"]: item for item in scoring.get_official_events_status("테스트")}
        self.assertEqual(statuses["Field Day"]["status"], "미정")
        self.assertEqual(statuses["Field Day"]["point"], 0.0)
        self.assertEqual(statuses["ISF"]["status"], "미정")
        self.assertEqual(statuses["ISF"]["point"], 0.0)

    def test_historical_ot_name_without_space_still_matches(self):
        attendance = pd.DataFrame([{
            "이름": "테스트", "일정명": "조원OT", "상태": "출석",
        }])
        with patch.object(scoring, "load_csv", return_value=attendance):
            statuses = {item["name"]: item for item in scoring.get_official_events_status("테스트")}
        self.assertEqual(statuses["조원 OT"]["status"], "출석")
        self.assertEqual(statuses["조원 OT"]["point"], 0.0)

    def test_event_specific_staff_points(self):
        self.assertEqual(activities._staff_bonus_points("전체 OT"), 1.0)
        self.assertEqual(activities._staff_bonus_points("Field Day"), 1.0)
        self.assertEqual(activities._staff_bonus_points("응원 OT"), 0.5)


class ActivityUploadWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_group_submission_is_leader_only_and_does_not_block_personal_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = {
                "activity": pd.DataFrame(columns=[
                    "이름", "조", "날짜", "유형", "내용", "사진", "승인상태",
                    "제출시간", "스태프", "필수행사명",
                ]),
                "users": pd.DataFrame([
                    {"이름": "조장", "조": "5조", "역할": "leader"},
                    {"이름": "조원", "조": "5조", "역할": "member"},
                ]),
            }

            def load_csv(key):
                return frames.get(key, pd.DataFrame()).copy()

            def save_csv(key, frame):
                frames[key] = frame.copy()

            current_user = [User(name="조원", group="5조", role="member")]
            with (
                patch.object(activities, "DATA_ROOT", root),
                patch.object(activities, "UPLOAD_DIR", str(root / "uploads" / "activity")),
                patch.object(activities, "load_csv", side_effect=load_csv),
                patch.object(activities, "save_csv", side_effect=save_csv),
                patch.object(activities, "get_current_user", side_effect=lambda request: current_user[0]),
            ):
                with self.assertRaises(HTTPException) as denied:
                    await activities.create_activity(
                        request=_request(), activity_type="밥조", date="2026-08-26",
                        photo=_png_upload("member-group.png", "red"), is_group="true",
                        selected_members="조원", members="", place="", extra_photos=[],
                        required_event="", is_staff="",
                    )
                self.assertEqual(denied.exception.status_code, 403)

                current_user[0] = User(name="조장", group="5조", role="leader")
                grouped = await activities.create_activity(
                    request=_request(), activity_type="밥조", date="2026-08-26",
                    photo=_png_upload("leader-group.png", "blue"), is_group="true",
                    selected_members="조원", members="", place="안암", extra_photos=[],
                    required_event="", is_staff="",
                )
                self.assertTrue(grouped["success"])

                current_user[0] = User(name="조원", group="5조", role="member")
                personal = await activities.create_activity(
                    request=_request(), activity_type="밥조", date="2026-08-26",
                    photo=_png_upload("member-personal.png", "green"), is_group="",
                    selected_members="", members="", place="안암", extra_photos=[],
                    required_event="", is_staff="",
                )
                self.assertTrue(personal["success"])
                member_rows = frames["activity"][frames["activity"]["이름"] == "조원"]
                self.assertEqual(len(member_rows), 2)

    async def test_photo_staff_registration_approval_and_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = {
                "activity": pd.DataFrame(columns=[
                    "이름", "조", "날짜", "유형", "내용", "사진", "승인상태",
                    "제출시간", "스태프", "필수행사명",
                ]),
                "bonus_points": pd.DataFrame(columns=[
                    "이름", "조", "사유", "점수", "부여자", "날짜",
                ]),
                "attendance": pd.DataFrame(columns=["이름", "일정명", "상태"]),
                "users": pd.DataFrame(columns=["이름", "조", "역할"]),
            }

            def load_csv(key):
                return frames.get(key, pd.DataFrame()).copy()

            def save_csv(key, frame):
                frames[key] = frame.copy()

            current_user = [User(name="조원", group="5조", role="member")]
            upload_dir = root / "uploads" / "activity"
            archive_dir = root / "uploads" / "archive"

            with (
                patch.object(activities, "DATA_ROOT", root),
                patch.object(activities, "UPLOAD_DIR", str(upload_dir)),
                patch.object(activities, "ARCHIVE_DIR", str(archive_dir)),
                patch.object(activities, "load_csv", side_effect=load_csv),
                patch.object(activities, "save_csv", side_effect=save_csv),
                patch.object(activities, "get_current_user", side_effect=lambda request: current_user[0]),
                patch.object(activities, "_write_admin_log"),
            ):
                result = await activities.create_activity(
                    request=_request(),
                    activity_type="필수행사",
                    date="2026-08-26",
                    members="",
                    place="",
                    photo=_png_upload("proof.png", "red"),
                    extra_photos=[_png_upload("extra.png", "blue")],
                    required_event="전체 OT",
                    is_staff="true",
                    is_group="",
                    selected_members="",
                )

                self.assertTrue(result["success"])
                activity = frames["activity"].iloc[0]
                self.assertEqual(activity["스태프"], "Y")
                self.assertEqual(activity["필수행사명"], "전체 OT")
                photo_paths = activity["사진"].split(",")
                self.assertEqual(len(photo_paths), 2)
                self.assertTrue(all((root / path).exists() for path in photo_paths))

                current_user[0] = User(name="조장", group="5조", role="leader")
                approved = await activities.approve_activity(0, _request("/api/activities/0/approve"))

                self.assertTrue(approved["success"])
                self.assertEqual(frames["activity"].at[0, "승인상태"], "승인")
                self.assertEqual(len(frames["bonus_points"]), 1)
                self.assertEqual(float(frames["bonus_points"].iloc[0]["점수"]), 1.0)
                self.assertEqual(frames["attendance"].iloc[0]["일정명"], "전체 OT")
                self.assertEqual(len(list((archive_dir / "전체_OT" / "5조").glob("*.jpg"))), 2)


if __name__ == "__main__":
    unittest.main()
