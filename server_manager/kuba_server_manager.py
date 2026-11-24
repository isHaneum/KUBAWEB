"""Small Windows control panel for the production KUBA web service."""

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Callable


SERVICE_NAME = "fastapi-kuba"
WSL_DISTRO = "Ubuntu"
INTERNAL_HEALTH_URL = "http://127.0.0.1:8502/health"
PUBLIC_HEALTH_URL = "https://kuba46.art/health"
PUBLIC_SITE_URL = "https://kuba46.art"


@dataclass(frozen=True)
class HealthResult:
    ok: bool
    label: str
    detail: str
    latency_ms: int | None = None


@dataclass(frozen=True)
class ServerStatus:
    healthy: bool
    service_state: str
    pid: int
    internal: HealthResult
    public: HealthResult
    checked_at: str


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


class ServerController:
    def __init__(
        self,
        runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
        urlopen: Callable[..., object] = urllib.request.urlopen,
    ) -> None:
        self._runner = runner
        self._urlopen = urlopen

    def _run(self, args: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
        return self._runner(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            creationflags=_creation_flags(),
            check=False,
        )

    def _wsl(self, *args: str, timeout: int = 10) -> subprocess.CompletedProcess[str]:
        return self._run(["wsl.exe", "-d", WSL_DISTRO, "--", *args], timeout=timeout)

    def service_state(self) -> tuple[str, int]:
        state_result = self._wsl("systemctl", "is-active", SERVICE_NAME)
        state = (state_result.stdout or state_result.stderr).strip() or "unknown"
        pid_result = self._wsl(
            "systemctl", "show", SERVICE_NAME, "-p", "MainPID", "--value"
        )
        try:
            pid = int(pid_result.stdout.strip())
        except (TypeError, ValueError):
            pid = 0
        return state, pid

    @staticmethod
    def _parse_health(body: str) -> tuple[bool, str]:
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return False, "잘못된 헬스 체크 응답"
        ok = payload.get("status") == "ok"
        version = payload.get("version")
        detail = f"정상 · v{version}" if ok and version else ("정상" if ok else "status가 ok가 아님")
        return ok, detail

    def internal_health(self) -> HealthResult:
        started = time.perf_counter()
        result = self._wsl(
            "curl",
            "--silent",
            "--show-error",
            "--fail",
            "--max-time",
            "5",
            INTERNAL_HEALTH_URL,
            timeout=8,
        )
        latency = round((time.perf_counter() - started) * 1000)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip() or f"curl 종료 코드 {result.returncode}"
            return HealthResult(False, "내부 서버", detail, latency)
        ok, detail = self._parse_health(result.stdout)
        return HealthResult(ok, "내부 서버", detail, latency)

    def public_health(self) -> HealthResult:
        started = time.perf_counter()
        request = urllib.request.Request(
            PUBLIC_HEALTH_URL,
            headers={"User-Agent": "KUBA-Server-Manager/1.0", "Cache-Control": "no-cache"},
        )
        try:
            with self._urlopen(request, timeout=8) as response:
                status_code = int(getattr(response, "status", 0))
                body = response.read().decode("utf-8", errors="replace")
            latency = round((time.perf_counter() - started) * 1000)
            ok, detail = self._parse_health(body)
            ok = ok and status_code == 200
            return HealthResult(ok, "공개 사이트", f"HTTP {status_code} · {detail}", latency)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
            latency = round((time.perf_counter() - started) * 1000)
            return HealthResult(False, "공개 사이트", str(exc), latency)

    def collect_status(self) -> ServerStatus:
        state, pid = self.service_state()
        internal = self.internal_health()
        public = self.public_health()
        healthy = state == "active" and pid > 1 and internal.ok and public.ok
        return ServerStatus(
            healthy=healthy,
            service_state=state,
            pid=pid,
            internal=internal,
            public=public,
            checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

    def _start_inactive_service(self) -> None:
        attempts = (
            ("systemctl", "start", SERVICE_NAME),
            ("sudo", "-n", "systemctl", "start", SERVICE_NAME),
        )
        errors: list[str] = []
        for command in attempts:
            result = self._wsl(*command, timeout=12)
            if result.returncode == 0:
                return
            errors.append((result.stderr or result.stdout).strip())
        raise RuntimeError("서비스를 시작할 수 없습니다: " + " / ".join(filter(None, errors)))

    def restart(self, timeout_seconds: int = 60) -> ServerStatus:
        state, old_pid = self.service_state()
        if state == "active" and old_pid > 1:
            result = self._wsl("kill", "-KILL", str(old_pid))
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                raise RuntimeError(f"기존 프로세스 종료 실패: {detail}")
        else:
            self._start_inactive_service()

        deadline = time.monotonic() + timeout_seconds
        last_status: ServerStatus | None = None
        while time.monotonic() < deadline:
            time.sleep(2)
            last_status = self.collect_status()
            pid_changed = old_pid <= 1 or last_status.pid != old_pid
            if last_status.healthy and pid_changed:
                return last_status
        detail = asdict(last_status) if last_status else "상태를 읽지 못함"
        raise TimeoutError(f"{timeout_seconds}초 안에 정상 복구되지 않았습니다: {detail}")


class ServerManagerApp:
    AUTO_REFRESH_MS = 15_000
    COLORS = {
        "bg": "#F5F2F3",
        "card": "#FFFFFF",
        "text": "#1D191B",
        "muted": "#6F676B",
        "primary": "#8B2635",
        "success": "#197448",
        "danger": "#B4233A",
        "line": "#E5DEE1",
    }

    def __init__(self, controller: ServerController | None = None) -> None:
        import tkinter as tk
        from tkinter import messagebox, ttk

        self.tk = tk
        self.ttk = ttk
        self.messagebox = messagebox
        self.controller = controller or ServerController()
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.busy = False
        self.auto_refresh = True

        self.root = tk.Tk()
        self.root.title("KUBA 서버 관리자")
        self.root.geometry("560x650")
        self.root.minsize(500, 600)
        self.root.configure(bg=self.COLORS["bg"])
        self._configure_style()
        self._build_ui()
        self.root.after(100, self._drain_events)
        self.root.after(250, self.refresh)

    def _configure_style(self) -> None:
        style = self.ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=self.COLORS["bg"])
        style.configure("Card.TFrame", background=self.COLORS["card"])
        style.configure("TLabel", background=self.COLORS["bg"], foreground=self.COLORS["text"])
        style.configure("Card.TLabel", background=self.COLORS["card"], foreground=self.COLORS["text"])
        style.configure("Muted.Card.TLabel", background=self.COLORS["card"], foreground=self.COLORS["muted"])
        style.configure("Primary.TButton", background=self.COLORS["primary"], foreground="#FFFFFF", padding=(16, 12), font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#711E2B"), ("disabled", "#BBA8AD")])
        style.configure("Secondary.TButton", background=self.COLORS["card"], foreground=self.COLORS["text"], padding=(14, 10), font=("Segoe UI", 9, "bold"))

    def _build_ui(self) -> None:
        tk, ttk = self.tk, self.ttk
        outer = ttk.Frame(self.root, padding=22)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="KUBA SERVER", font=("Segoe UI", 10, "bold"), foreground=self.COLORS["primary"]).pack(anchor="w")
        ttk.Label(outer, text="운영 서버 관리자", font=("Segoe UI", 24, "bold")).pack(anchor="w", pady=(2, 16))

        status_card = ttk.Frame(outer, style="Card.TFrame", padding=18)
        status_card.pack(fill="x")
        top = ttk.Frame(status_card, style="Card.TFrame")
        top.pack(fill="x")
        self.status_dot = tk.Label(top, text="●", font=("Segoe UI", 20), bg=self.COLORS["card"], fg=self.COLORS["muted"])
        self.status_dot.pack(side="left")
        self.status_title = ttk.Label(top, text="상태 확인 중", style="Card.TLabel", font=("Segoe UI", 16, "bold"))
        self.status_title.pack(side="left", padx=(8, 0))
        self.checked_label = ttk.Label(status_card, text="", style="Muted.Card.TLabel", font=("Segoe UI", 9))
        self.checked_label.pack(anchor="w", pady=(4, 14))

        self.rows: dict[str, tuple[object, object]] = {}
        for key, title in (("service", "WSL 서비스"), ("internal", "내부 FastAPI"), ("public", "공개 웹사이트")):
            row = ttk.Frame(status_card, style="Card.TFrame")
            row.pack(fill="x", pady=5)
            ttk.Label(row, text=title, style="Muted.Card.TLabel", width=15).pack(side="left")
            value = ttk.Label(row, text="확인 중", style="Card.TLabel", font=("Segoe UI", 10, "bold"))
            value.pack(side="left")
            detail = ttk.Label(row, text="", style="Muted.Card.TLabel", font=("Segoe UI", 9))
            detail.pack(side="right")
            self.rows[key] = (value, detail)

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=16)
        self.restart_button = ttk.Button(actions, text="서버 재시작", style="Primary.TButton", command=self.request_restart)
        self.restart_button.pack(side="left", fill="x", expand=True)
        self.refresh_button = ttk.Button(actions, text="상태 새로고침", style="Secondary.TButton", command=self.refresh)
        self.refresh_button.pack(side="left", padx=(9, 0))
        ttk.Button(actions, text="사이트 열기", style="Secondary.TButton", command=lambda: webbrowser.open(PUBLIC_SITE_URL)).pack(side="left", padx=(9, 0))

        option_row = ttk.Frame(outer)
        option_row.pack(fill="x", pady=(0, 12))
        self.auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(option_row, text="15초마다 자동 상태 확인", variable=self.auto_var, command=self._toggle_auto_refresh).pack(side="left")

        ttk.Label(outer, text="작업 로그", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(4, 7))
        log_card = ttk.Frame(outer, style="Card.TFrame", padding=1)
        log_card.pack(fill="both", expand=True)
        self.log = tk.Text(log_card, height=12, wrap="word", relief="flat", borderwidth=0, padx=12, pady=10, state="disabled", bg=self.COLORS["card"], fg=self.COLORS["text"], insertbackground=self.COLORS["text"], font=("Consolas", 9))
        self.log.pack(fill="both", expand=True)
        self._append_log("관리 앱을 시작했습니다.")

    def _append_log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log.configure(state="normal")
        self.log.insert("end", f"[{stamp}] {message}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.restart_button.configure(state=state)
        self.refresh_button.configure(state=state)

    def _run_background(self, event_name: str, action: Callable[[], object]) -> None:
        def worker() -> None:
            try:
                self.events.put((event_name, action()))
            except Exception as exc:  # UI boundary: show a concise operator error.
                self.events.put(("error", exc))

        threading.Thread(target=worker, daemon=True).start()

    def refresh(self) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.status_title.configure(text="상태 확인 중")
        self._run_background("status", self.controller.collect_status)

    def request_restart(self) -> None:
        if self.busy:
            return
        if not self.messagebox.askyesno("서버 재시작", "KUBA 운영 서버를 지금 재시작할까요?\n잠시 접속이 끊길 수 있습니다."):
            return
        self._set_busy(True)
        self.status_title.configure(text="재시작 중")
        self.status_dot.configure(fg="#D89016")
        self._append_log("서버 재시작을 요청했습니다. 정상 복구를 기다립니다.")
        self._run_background("restarted", self.controller.restart)

    def _render_status(self, status: ServerStatus) -> None:
        color = self.COLORS["success"] if status.healthy else self.COLORS["danger"]
        self.status_dot.configure(fg=color)
        self.status_title.configure(text="정상 운영 중" if status.healthy else "확인 필요")
        self.checked_label.configure(text=f"마지막 확인: {status.checked_at}")

        service_value, service_detail = self.rows["service"]
        service_value.configure(text=status.service_state)
        service_detail.configure(text=f"PID {status.pid}" if status.pid else "PID 없음")
        for key, result in (("internal", status.internal), ("public", status.public)):
            value, detail = self.rows[key]
            value.configure(text="정상" if result.ok else "오류")
            latency = f" · {result.latency_ms}ms" if result.latency_ms is not None else ""
            detail.configure(text=f"{result.detail}{latency}")
        self._append_log(
            f"상태 확인: service={status.service_state}, pid={status.pid}, "
            f"internal={'OK' if status.internal.ok else 'FAIL'}, public={'OK' if status.public.ok else 'FAIL'}"
        )

    def _drain_events(self) -> None:
        try:
            while True:
                name, payload = self.events.get_nowait()
                self._set_busy(False)
                if name in {"status", "restarted"}:
                    status = payload
                    assert isinstance(status, ServerStatus)
                    self._render_status(status)
                    if name == "restarted":
                        self._append_log(f"재시작 완료: 새 PID {status.pid}")
                        self.messagebox.showinfo("재시작 완료", "서버가 정상적으로 재시작되었습니다.")
                elif name == "error":
                    self.status_dot.configure(fg=self.COLORS["danger"])
                    self.status_title.configure(text="작업 실패")
                    self._append_log(f"오류: {payload}")
                    self.messagebox.showerror("작업 실패", str(payload))
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _toggle_auto_refresh(self) -> None:
        self.auto_refresh = bool(self.auto_var.get())

    def _auto_tick(self) -> None:
        if self.auto_refresh and not self.busy:
            self.refresh()
        self.root.after(self.AUTO_REFRESH_MS, self._auto_tick)

    def run(self) -> None:
        self.root.after(self.AUTO_REFRESH_MS, self._auto_tick)
        self.root.mainloop()


def _status_as_json(status: ServerStatus) -> str:
    return json.dumps(asdict(status), ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KUBA production server manager")
    parser.add_argument("--check", action="store_true", help="Print current status as JSON")
    parser.add_argument("--restart", action="store_true", help="Restart and print final status as JSON")
    parser.add_argument("--smoke-ui", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    controller = ServerController()
    if args.check:
        status = controller.collect_status()
        print(_status_as_json(status))
        return 0 if status.healthy else 1
    if args.restart:
        status = controller.restart()
        print(_status_as_json(status))
        return 0
    app = ServerManagerApp(controller)
    if args.smoke_ui:
        app.root.withdraw()
        app.root.update_idletasks()
        app.root.destroy()
        return 0
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
