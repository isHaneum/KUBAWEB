import unittest

from app.hoi_grounding import (
    extract_grounding_sources,
    extract_search_entry_point,
    merge_sources,
)


class HoiGroundingTests(unittest.TestCase):
    def test_extracts_unique_safe_web_sources(self):
        candidate = {
            "groundingMetadata": {
                "groundingChunks": [
                    {"web": {"uri": "https://example.org/a", "title": "Official A"}},
                    {"web": {"uri": "https://example.org/a", "title": "Duplicate"}},
                    {"web": {"uri": "javascript:alert(1)", "title": "Unsafe"}},
                    {"web": {"uri": "https://example.org/b", "title": "Official B"}},
                ]
            }
        }

        self.assertEqual(
            extract_grounding_sources(candidate),
            [
                {"label": "Official A", "url": "https://example.org/a"},
                {"label": "Official B", "url": "https://example.org/b"},
            ],
        )

    def test_extracts_google_search_entry_point(self):
        candidate = {
            "groundingMetadata": {
                "searchEntryPoint": {"renderedContent": "<div>Search</div>"}
            }
        }
        self.assertEqual(extract_search_entry_point(candidate), "<div>Search</div>")

    def test_merges_sources_without_duplicates(self):
        first = [{"label": "A", "url": "https://example.org/a"}]
        second = [
            {"label": "A duplicate", "url": "https://example.org/a"},
            {"label": "B", "url": "https://example.org/b"},
        ]
        self.assertEqual(
            merge_sources(first, second),
            [
                {"label": "A", "url": "https://example.org/a"},
                {"label": "B", "url": "https://example.org/b"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
