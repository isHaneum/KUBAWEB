import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "server_manager" / "kuba_server_manager.py"
SPEC = importlib.util.spec_from_file_location("kuba_server_manager", MODULE_PATH)
manager = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = manager
SPEC.loader.exec_module(manager)


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return b'{"status":"ok","version":"2.0.0"}'


class ServerManagerTests(unittest.TestCase):
    def test_health_payload_requires_ok_status(self):
        self.assertEqual((True, "정상 · v2.0.0"), manager.ServerController._parse_health('{"status":"ok","version":"2.0.0"}'))
        self.assertFalse(manager.ServerController._parse_health('{"status":"down"}')[0])
        self.assertFalse(manager.ServerController._parse_health("not-json")[0])

    def test_collect_status_combines_service_and_both_health_checks(self):
        calls = []

        def runner(args, **_kwargs):
            calls.append(args)
            if "is-active" in args:
                return subprocess.CompletedProcess(args, 0, "active\n", "")
            if "MainPID" in args:
                return subprocess.CompletedProcess(args, 0, "1234\n", "")
            if "curl" in args:
                return subprocess.CompletedProcess(args, 0, '{"status":"ok","version":"2.0.0"}', "")
            raise AssertionError(args)

        controller = manager.ServerController(runner=runner, urlopen=lambda *_a, **_k: FakeResponse())
        status = controller.collect_status()
        self.assertTrue(status.healthy)
        self.assertEqual(1234, status.pid)
        self.assertTrue(status.internal.ok)
        self.assertTrue(status.public.ok)
        self.assertTrue(all(call[:4] == ["wsl.exe", "-d", "Ubuntu", "--"] for call in calls))

    def test_cli_json_serialization_contains_operator_fields(self):
        health = manager.HealthResult(True, "내부 서버", "정상", 12)
        status = manager.ServerStatus(True, "active", 4321, health, health, "2026-09-08 12:00:00")
        payload = json.loads(manager._status_as_json(status))
        self.assertTrue(payload["healthy"])
        self.assertEqual("active", payload["service_state"])
        self.assertEqual(4321, payload["pid"])
        self.assertEqual(12, payload["internal"]["latency_ms"])


if __name__ == "__main__":
    unittest.main()
