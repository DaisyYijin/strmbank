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

    def test_tg_search_uses_more_than_eight_channels(self) -> None:
        channels = "\n".join(f"chan{index}" for index in range(10))
        seen: list[str] = []

        def fake_get(url, **kwargs):
            seen.append(url)
            return (
                200,
                f'<div class="tgme_widget_message_wrap"><a href="magnet:?xt=urn:btih:hash{len(seen)}">'
                f"magnet:?xt=urn:btih:hash{len(seen)}</a></div>".encode(),
            )

        with patch.object(subscription_sources, "_get", side_effect=fake_get):
            result = subscription_sources.search_tg(channels, "电影")
        self.assertEqual(len(seen), 10)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["items"]), 10)

    def test_tg_search_retries_connection_error_once(self) -> None:
        page = (
            '<div class="tgme_widget_message_wrap">'
            '<a href="https://115.com/s/demo">https://115.com/s/demo</a></div>'
        )
        calls = {"count": 0}

        def fake_get(url, **kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                raise ConnectionResetError("reset")
            return 200, page.encode()

        with (
            patch.object(subscription_sources, "_get", side_effect=fake_get),
            patch("app.subscription_sources.time.sleep"),
        ):
            result = subscription_sources.search_tg("chan", "电影")
        self.assertEqual(calls["count"], 2)
        self.assertEqual(result["status"], "ok")

    def test_get_uses_configured_proxy(self) -> None:
        class FakeResponse:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"ok"

        class FakeOpener:
            def __init__(self):
                self.calls = []

            def open(self, request, timeout=0):
                self.calls.append((request, timeout))
                return FakeResponse()

        opener = FakeOpener()
        with patch.object(
            subscription_sources.urllib.request,
            "build_opener",
            return_value=opener,
        ) as build:
            status, raw = subscription_sources._get(
                "https://t.me/s/demo", proxy="http://127.0.0.1:7890"
            )
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"ok")
        build.assert_called_once()
        handler = build.call_args.args[0]
        self.assertIsInstance(handler, subscription_sources.urllib.request.ProxyHandler)
        self.assertEqual(
            handler.proxies,
            {"http": "http://127.0.0.1:7890", "https": "http://127.0.0.1:7890"},
        )
        self.assertEqual(len(opener.calls), 1)

    def test_tg_search_passes_proxy_to_http(self) -> None:
        page = (
            '<div class="tgme_widget_message_wrap">'
            '<a href="https://115.com/s/demo">https://115.com/s/demo</a></div>'
        )
        seen: dict = {}

        def fake_get(url, **kwargs):
            seen.update(kwargs)
            return 200, page.encode()

        with patch.object(subscription_sources, "_get", side_effect=fake_get):
            result = subscription_sources.search_tg(
                "demo", "电影", proxy="http://127.0.0.1:7890"
            )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(seen.get("proxy"), "http://127.0.0.1:7890")

    def test_tg_source_forwards_proxy(self) -> None:
        with patch.object(
            subscription_sources,
            "search_tg",
            return_value={"status": "empty", "message": "没有资源", "items": []},
        ) as search:
            subscription_sources.search_source(
                "TG 频道",
                {"channels": "@demo"},
                "电影",
                proxy="http://127.0.0.1:7890",
            )
        search.assert_called_once_with("@demo", "电影", proxy="http://127.0.0.1:7890")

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
        self.assertEqual(result["status"], "empty")
        self.assertEqual(subscription_sources._normalize_base("https://教父.com"), "https://www.xn--wcv59z.com")
        self.assertTrue(seen[0].startswith("https://www.xn--"))

    def test_guanying_login_solves_pow_and_retries(self) -> None:
        responses = [
            (200, '{"code":403,"msg":"浏览器验证已过期，请完成验证后继续。"}'.encode("utf-8")),
            (200, '<script>window.powChallengeId="cid123";</script>'.encode("utf-8")),
            (200, b'{"N":"f","x":"2","t":1,"challenge_id":"cid123"}'),
            (200, b'{"success":true}'),
            (200, '{"code":200,"msg":"登录成功"}'.encode("utf-8")),
        ]
        calls = []

        def fake_get(url, **kwargs):
            calls.append((url, kwargs))
            return responses[len(calls) - 1]

        with patch.object(subscription_sources, "_get", side_effect=fake_get):
            ok, message, opener = subscription_sources._guanying_login(
                "https://movie.example.com", "user", "pass"
            )
        self.assertTrue(ok)
        self.assertEqual(message, "观影账号登录通过")
        self.assertIsNotNone(opener)
        self.assertEqual([url for url, _ in calls], [
            "https://movie.example.com/user/login",
            "https://movie.example.com/",
            "https://movie.example.com/res/pow",
            "https://movie.example.com/res/pow",
            "https://movie.example.com/user/login",
        ])
        self.assertIn(b"y=4&id=cid123", calls[3][1]["data"])
        self.assertEqual(calls[2][1]["headers"]["X-Pow-Id"], "cid123")

    def test_guanying_new_image_captcha_format(self) -> None:
        payload = {
            "type": "jpeg",
            "text_img": ["iVBORw0KGgoAAAANSUhEUg==", "iVBORw0KGgoAAAANSUhEUg=="],
            "img": "/9j/4AAQSkZJRg==",
        }
        with patch.object(
            subscription_sources,
            "_get",
            return_value=(200, json.dumps(payload).encode()),
        ):
            ok, captcha = subscription_sources._guanying_captcha_fetch(object(), "https://movie.example.com")
        self.assertTrue(ok)
        self.assertEqual(captcha["count"], 2)
        self.assertEqual(len(captcha["text_images"]), 2)
        self.assertTrue(captcha["image"].startswith("data:image/jpeg;base64,"))
        self.assertTrue(captcha["text_images"][0].startswith("data:image/png;base64,"))

    def test_guanying_captcha_check_accepts_success_formats(self) -> None:
        for body in (
            b'{"code":1}',
            b'{"code":"200","msg":"success"}',
            b'{"success":true}',
            b"1",
        ):
            with self.subTest(body=body):
                with patch.object(
                    subscription_sources, "_get", return_value=(200, body)
                ):
                    ok, message = subscription_sources._guanying_captcha_check(
                        object(), "https://movie.example.com", "1,2-3,4;350;200"
                    )
                self.assertTrue(ok)
                self.assertEqual(message, "")
        with patch.object(
            subscription_sources,
            "_get",
            return_value=(200, b'{"code":0,"success":false,"msg":"\\u9a8c\\u8bc1\\u7801\\u9519\\u8bef"}'),
        ):
            ok, message = subscription_sources._guanying_captcha_check(
                object(), "https://movie.example.com", "1,2-3,4;350;200"
            )
        self.assertFalse(ok)
        self.assertIn("验证码错误", message)

    def test_sukebei_nyaa_rss_returns_magnets(self) -> None:
        rss = b"""<?xml version="1.0" encoding="utf-8"?>
<rss xmlns:nyaa="https://sukebei.nyaa.si/xmlns/nyaa"><channel><item>
<title>SSIS-123 Test</title><link>https://sukebei.nyaa.si/download/1.torrent</link>
<nyaa:infoHash>ABCDEF1234567890</nyaa:infoHash><nyaa:seeders>12</nyaa:seeders><nyaa:size>1.2 GiB</nyaa:size>
</item></channel></rss>"""
        with patch.object(subscription_sources, "_get", return_value=(200, rss)):
            result = subscription_sources.search_sukebei_nyaa(
                "https://sukebei.nyaa.si", "SSIS-123"
            )
        self.assertEqual(result["status"], "ok")
        item = result["items"][0]
        self.assertEqual(item["title"], "SSIS-123 Test")
        self.assertIn("magnet:?xt=urn:btih:ABCDEF1234567890", item["url"])
        self.assertEqual(item["seeders"], "12")

    def test_javbus_search_extracts_cover_and_code(self) -> None:
        html = '<a class="movie-box" href="/SSIS-123"><div><img src="https://img.example/cover.jpg" title="SSIS-123 测试标题"></div><div class="photo-info"><span>SSIS-123<br><date>2025-01-02</date></span></div></a>'
        with patch.object(
            subscription_sources, "_get", return_value=(200, html.encode("utf-8"))
        ):
            result = subscription_sources.search_javbus_adult(
                "https://www.javbus.com", "SSIS-123"
            )
        self.assertEqual(result["status"], "ok")
        item = result["items"][0]
        self.assertEqual(item["code"], "SSIS-123")
        self.assertEqual(item["poster_url"], "https://img.example/cover.jpg")
        self.assertEqual(item["release_date"], "2025-01-02")


if __name__ == "__main__":
    unittest.main()
