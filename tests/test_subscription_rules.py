import unittest

from app import subscription_rules


class SubscriptionRulesTests(unittest.TestCase):
    def test_exclude_words_subs_and_size(self) -> None:
        items = [
            {"title": "电影 4K 中字", "url": "magnet:?xt=urn:btih:a", "source": "TG", "type": "magnet", "size": "20 GB"},
            {"title": "电影 CAM 抢先版", "url": "magnet:?xt=urn:btih:b", "source": "TG", "type": "magnet", "size": "2 GB"},
            {"title": "电影 1080p", "url": "https://115.com/s/x", "source": "盘搜", "type": "115", "size": "8 GB"},
        ]
        filters = {
            "exclude_words": "CAM,抢先版",
            "chinese_subs": True,
            "min_size_gb": 1,
            "max_size_gb": 0,
            "priority": "basic",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual([item["url"] for item in result], ["magnet:?xt=urn:btih:a"])

    def test_unknown_size_is_not_filtered(self) -> None:
        items = [
            {"title": "电影 4K 中字", "url": "unknown", "source": "TG", "type": "magnet", "size": ""},
            {"title": "电影 4K 中字", "url": "small", "source": "TG", "type": "magnet", "size": "500 MB"},
        ]
        filters = {
            "exclude_words": "",
            "chinese_subs": False,
            "min_size_gb": 1,
            "max_size_gb": 20,
            "priority": "basic",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual([item["url"] for item in result], ["unknown"])

    def test_custom_priority_and_top_n(self) -> None:
        items = [
            {"title": "Movie 1080p", "url": "u1", "source": "s", "type": "115", "size": "8 GB"},
            {"title": "Movie 4K 杜比", "url": "u2", "source": "s", "type": "magnet", "size": "20 GB"},
            {"title": "Movie unknown", "url": "u3", "source": "s", "type": "magnet", "size": ""},
        ]
        filters = {
            "priority": "custom",
            "custom_priority": "杜比,4K",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 2,
        }
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual([item["url"] for item in result], ["u2", "u1"])

    def test_basic_priority_prefers_quality_then_share_type(self) -> None:
        items = [
            {"title": "Movie 720p", "url": "720-115", "source": "s", "type": "115", "size": ""},
            {"title": "Movie 1080p", "url": "1080-magnet", "source": "s", "type": "magnet", "size": ""},
            {"title": "Movie 1080p", "url": "1080-115", "source": "s", "type": "115", "size": ""},
            {"title": "Movie 4K", "url": "4k-magnet", "source": "s", "type": "magnet", "size": ""},
        ]
        filters = {
            "priority": "basic",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual(
            [item["url"] for item in result],
            ["4k-magnet", "1080-115", "1080-magnet", "720-115"],
        )

    def test_parse_size_units(self) -> None:
        self.assertEqual(subscription_rules.parse_size_gb("1.5 TB"), 1536.0)
        self.assertEqual(subscription_rules.parse_size_gb("8GB"), 8.0)
        self.assertAlmostEqual(subscription_rules.parse_size_gb("500 MB"), 500 / 1024)
        self.assertIsNone(subscription_rules.parse_size_gb(""))


if __name__ == "__main__":
    unittest.main()
