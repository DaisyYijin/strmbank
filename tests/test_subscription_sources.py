import json
import unittest
from unittest.mock import patch

from app import subscription_sources


class SubscriptionSourceTests(unittest.TestCase):
    def test_pansou_search_groups_cloud_types(self) -> None:
        payload = {
            "code": 0,
            "data": {
                "total": 2,
                "merged_by_type": {
                    "115": [{"url": "https://115.com/s/abc", "password": "1234", "note": "测试电影 4K", "datetime": "2026-01-01"}],
                    "magnet": [{"url": "magnet:?xt=urn:btih:1234", "note": "测试电影", "datetime": "2026-01-02"}],
                },
            },
        }
        with patch.object(subscription_sources, "_get", return_value=(200, json.dumps(payload).encode())):
            result = subscription_sources.search_pansou("https://pansou.example", "测试电影")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["items"]), 2)
        self.assertEqual(result["items"][0]["type"], "115")
        self.assertEqual(result["items"][0]["password"], "1234")
        self.assertEqual(result["items"][1]["type"], "magnet")

    def test_tg_search_extracts_magnet_and_share(self) -> None:
        page = (
            '<div class="tgme_widget_message_wrap">message 1 <a href="magnet:?xt=urn:btih:abcd">'
            'magnet:?xt=urn:btih:abcd</a> 提取码: abcd</div>'
            '<div class="tgme_widget_message_wrap">message 2 '
            '<a href="https://115.com/s/demo">https://115.com/s/demo</a></div>'
        )
        with patch.object(subscription_sources, "_get", return_value=(200, page.encode())):
            result = subscription_sources.search_tg("@demo", "电影")
        urls = [item["url"] for item in result["items"]]
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any(url.startswith("magnet:") for url in urls))
        self.assertIn("https://115.com/s/demo", urls)
        self.assertTrue(all(item["source"] == "TG 频道" for item in result["items"]))

    def test_browser_only_sources_report_pending_adapter(self) -> None:
        result = subscription_sources.search_source("RE0", {}, "测试")
        self.assertEqual(result["status"], "unavailable")

    def test_guanying_search_normalizes_unicode_domain(self) -> None:
        class FakeOpener:
            pass

        seen = []

        def fake_get(url, **kwargs):
            seen.append(url)
            return 200, b"_obj.search = {\"l\": {\"d\": [\"bt\"], \"i\": [\"1\"], \"title\": [\"test\"], \"size\": [\"1GB\"]}};"

        with (
            patch.object(subscription_sources, "_guanying_login", return_value=(True, "ok", FakeOpener())),
            patch.object(subscription_sources, "_get", side_effect=fake_get),
        ):
            result = subscription_sources._guanying_search("https://教父.com", "user", "pass", "测试")
        self.assertEqual(result["status"], "ok")
        self.assertTrue(seen[0].startswith("https://xn--"))


if __name__ == "__main__":
    unittest.main()
