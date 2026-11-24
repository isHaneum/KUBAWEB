import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN_CSS = ROOT / "app" / "static" / "css" / "main.css"


def _luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    lighter, darker = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _variables(block: str) -> dict[str, str]:
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;", block))


class ThemeContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = MAIN_CSS.read_text(encoding="utf-8")
        light_match = re.search(r":root\s*\{(?P<body>.*?)\n\}", cls.css, re.S)
        dark_match = re.search(
            r"\[data-theme=[\"']dark[\"']\]\s*\{(?P<body>.*?)\n\}",
            cls.css,
            re.S,
        )
        if not light_match or not dark_match:
            raise AssertionError("Theme variable blocks are missing")
        cls.light = _variables(light_match.group("body"))
        cls.dark = {**cls.light, **_variables(dark_match.group("body"))}

    def test_body_and_accent_text_meet_wcag_aa(self):
        for name, theme in (("light", self.light), ("dark", self.dark)):
            for foreground, background in (
                ("text-primary", "bg-main"),
                ("text-primary", "bg-card"),
                ("text-secondary", "bg-card"),
                ("text-muted", "bg-card"),
                ("text-accent", "bg-card"),
                ("text-on-primary", "primary"),
            ):
                ratio = _contrast(theme[foreground], theme[background])
                self.assertGreaterEqual(
                    ratio,
                    4.5,
                    f"{name}: {foreground} on {background} is only {ratio:.2f}:1",
                )

    def test_status_tokens_meet_wcag_aa(self):
        for name, theme in (("light", self.light), ("dark", self.dark)):
            for status in ("success", "warning", "danger", "info", "neutral"):
                ratio = _contrast(
                    theme[f"status-{status}-text"],
                    theme[f"status-{status}-bg"],
                )
                self.assertGreaterEqual(
                    ratio,
                    4.5,
                    f"{name}: {status} status is only {ratio:.2f}:1",
                )

    def test_system_dark_mode_cannot_override_explicit_light_mode(self):
        self.assertNotIn("prefers-color-scheme: dark", self.css)

    def test_base_applies_saved_theme_before_first_paint(self):
        base = (ROOT / "app" / "templates" / "base.html").read_text(encoding="utf-8")
        theme_script = base.index("localStorage.getItem('theme')")
        stylesheet = base.index('/static/css/main.css?v=20260901-theme')
        self.assertLess(theme_script, stylesheet)

    def test_primary_is_not_used_as_text_color(self):
        paths = [MAIN_CSS, ROOT / "app" / "static" / "css" / "kumap.css"]
        paths.extend((ROOT / "app" / "templates" / "components").glob("*.html"))
        paths.extend((ROOT / "app" / "templates" / "games").glob("*.html"))
        pattern = re.compile(r"(?<![-\w])color\s*:\s*var\(--primary")
        offenders = []
        for path in paths:
            if pattern.search(path.read_text(encoding="utf-8")):
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual([], offenders)

    def test_attendance_active_colors_are_not_overridden_in_dark_mode(self):
        admin = (ROOT / "app" / "templates" / "components" / "admin.html").read_text(
            encoding="utf-8"
        )
        self.assertNotIn('[data-theme="dark"] .ev-att-btn {', admin)
        for state in ("ok", "late", "absent", "excuse"):
            self.assertIn(f".ev-att-btn.ev-att-{state}.active", admin)


if __name__ == "__main__":
    unittest.main()
