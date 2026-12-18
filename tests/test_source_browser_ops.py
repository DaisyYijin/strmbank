from __future__ import annotations

import json
import unittest

from app import source_browser_ops as ops
from app import subscription_sources as sources


class SourceBrowserOperationTests(unittest.TestCase):
    def test_guanying_detail_builds_magnets_and_pan_links(self) -> None:
        detail = {
            "downlist": {
                "list": {
                    "m": ["A" * 40],
                    "t": ["永夜星河 1080P"],
                    "s": ["16GB"],
                    "n": ["2天前"],
                }
            },
            "panlist": {
                "name": ["永夜星河 4K"],
                "p": ["abcd"],
                "url": ["https://115.com/s/demo?password=abcd"],
                "time": ["2026-01-01"],
            },
        }
        items = sources.parse_guanying_detail_items(detail)
        self.assertEqual(len(items), 2)
        self.assertTrue(items[0]["url"].startswith("magnet:?xt=urn:btih:" + "a" * 40))
        self.assertEqual(items[0]["size"], "16GB")
        self.assertEqual(items[1]["type"], "115")
        self.assertEqual(items[1]["password"], "abcd")

    def test_guanying_title_picker_respects_type_title_and_year(self) -> None:
        titles = [
            {"id": "1", "d": "mv", "title": "永夜星河", "year": "2024"},
            {"id": "2", "d": "tv", "title": "永夜星河", "year": "2024"},
            {"id": "3", "d": "tv", "title": "永夜星河 动画版", "year": "2026"},
        ]
        picked = ops._pick_guanying_title("tv", ["永夜星河"], "2024", titles)
        self.assertEqual(picked["id"], "2")
        self.assertIsNone(ops._pick_guanying_title("movie", ["完全不同"], "2024", titles))

    def test_re0_rsc_reference_resolution(self) -> None:
        records = {
            "a": {"groupData": "$b"},
            "b": {"115": "$c"},
            "c": [
                {
                    "slug": "demo_slug-1",
                    "title": "测试 115 资源",
                    "website": "115",
                    "share_size": "12GB",
                    "unlock_points": 2,
                }
            ],
        }
        raw = "\n".join(key + ":" + json.dumps(value, ensure_ascii=False) for key, value in records.items())
        rows = ops._re0_parse_resources(raw)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["slug"], "demo_slug-1")
        self.assertEqual(rows[0]["points"], 2)

    def test_mukaku_recursive_resource_scan(self) -> None:
        payload = {
            "data": {
                "items": [
                    {"seed_name": "资源 A", "link": "magnet:?xt=urn:btih:demo", "code": "null"},
                    {"nested": [{"seed_name": "资源 B", "link": "https://115.com/s/demo", "code": "1234"}]},
                ]
            }
        }
        rows = ops._mukaku_scan_resources(payload)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["code"], "1234")

    def test_dian_resource_key_is_urlsafe(self) -> None:
        key = ops.dian_resource_key("tv", "12345")
        self.assertTrue(key)
        self.assertNotIn("=", key)
        self.assertRegex(key, r"^[A-Za-z0-9_-]+$")


if __name__ == "__main__":
    unittest.main()
