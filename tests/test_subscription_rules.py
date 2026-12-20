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

    def test_wash_and_keywords_combine_keywords_first(self) -> None:
        from app import organizer

        strategy = organizer.parse_wash_yaml(
            "电影洗版:\n"
            "  media_type: movie\n"
            "  priority_level:\n"
            "    - resource_pix: 1080p\n"
            "    - resource_pix: 2160p\n"
        )[0]
        items = [
            {"title": "Movie 2160p FRDS", "url": "a", "source": "s", "type": "115", "size": ""},
            {"title": "Movie 1080p", "url": "b", "source": "s", "type": "115", "size": ""},
            {"title": "Movie 1080p FRDS", "url": "c", "source": "s", "type": "115", "size": ""},
        ]
        filters = {
            "use_wash": True,
            "custom_priority": "FRDS",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 0,
        }
        result = subscription_rules.filter_and_rank(
            items,
            filters,
            wash_strategy=strategy,
            subscription={"title": "Movie", "media_type": "movie"},
        )
        self.assertEqual([item["url"] for item in result], ["c", "a", "b"])

    def test_keywords_work_without_wash_strategy(self) -> None:
        items = [
            {"title": "Movie 1080p", "url": "1080", "source": "s", "type": "115", "size": ""},
            {"title": "Movie 1080p FRDS", "url": "frds", "source": "s", "type": "115", "size": ""},
        ]
        filters = {
            "use_wash": True,
            "custom_priority": "FRDS",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 0,
        }
        result = subscription_rules.filter_and_rank(
            items, filters, wash_strategy=None
        )
        self.assertEqual([item["url"] for item in result], ["frds", "1080"])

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

    def test_select_wash_strategy_uses_media_type_and_yaml_order(self) -> None:
        strategies = [
            {
                "name": "分类策略",
                "media_type": "movie",
                "categories": ["电影/科幻"],
            },
            {"name": "电影一", "media_type": "movie", "categories": []},
            {"name": "电影二", "media_type": "movie", "categories": []},
        ]
        selected = subscription_rules.select_wash_strategy(strategies, "movie")
        self.assertEqual(selected["name"], "电影一")
        self.assertIsNone(
            subscription_rules.select_wash_strategy(strategies, "tv")
        )

    def test_wash_priority_uses_strategy_preference(self) -> None:
        from app import organizer

        strategy = organizer.parse_wash_yaml(
            "电影洗版:\n  media_type: movie\n  prefer:\n    max_pix: 1080p\n"
        )[0]
        items = [
            {
                "title": "Movie 4K",
                "url": "4k",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Movie 1080p",
                "url": "1080",
                "source": "s",
                "type": "115",
                "size": "",
            },
        ]
        filters = {
            "priority": "wash",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(
            items, filters, wash_strategy=strategy
        )
        self.assertEqual([item["url"] for item in result], ["1080", "4k"])

    def test_wash_without_strategy_falls_back_to_basic(self) -> None:
        items = [
            {
                "title": "Movie 1080p",
                "url": "1080",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Movie 4K",
                "url": "4k",
                "source": "s",
                "type": "magnet",
                "size": "",
            },
        ]
        filters = {
            "priority": "wash",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(
            items, filters, wash_strategy=None
        )
        self.assertEqual([item["url"] for item in result], ["4k", "1080"])

    def test_wash_priority_matches_subscription_metadata(self) -> None:
        from app import organizer

        strategy = organizer.parse_wash_yaml(
            "剧集洗版:\n"
            "  media_type: tv\n"
            "  priority_level:\n"
            "    - title: 测试剧\n"
            "      resource_pix: 1080p\n"
            "    - title: 测试剧\n"
        )[0]
        items = [
            {
                "title": "Show 2160p",
                "url": "2160",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Show 1080p",
                "url": "1080",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Show 1080p TC",
                "url": "tc",
                "source": "s",
                "type": "115",
                "size": "",
            },
        ]
        filters = {
            "priority": "wash",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "TC",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(
            items,
            filters,
            wash_strategy=strategy,
            subscription={
                "title": "测试剧",
                "year": "2026",
                "tmdb_id": "1",
                "original_title": "Show",
                "media_type": "tv",
            },
        )
        self.assertEqual([item["url"] for item in result], ["1080", "2160"])

    def test_wash_en_title_matches_when_equal_to_localized_title(self) -> None:
        from app import organizer

        strategy = organizer.parse_wash_yaml(
            "剧集洗版:\n"
            "  media_type: tv\n"
            "  priority_level:\n"
            "    - en_title: Show Name\n"
            "      resource_pix: 720p\n"
            "    - en_title: Show Name\n"
            "      resource_pix: 1080p\n"
        )[0]
        items = [
            {
                "title": "Show Name 1080p",
                "url": "1080",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Show Name 720p",
                "url": "720",
                "source": "s",
                "type": "115",
                "size": "",
            },
        ]
        filters = {
            "priority": "wash",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "",
            "top_n": 0,
            "custom_priority": "",
        }
        result = subscription_rules.filter_and_rank(
            items,
            filters,
            wash_strategy=strategy,
            subscription={
                "title": "Show Name",
                "original_title": "Show Name",
                "year": "2026",
                "tmdb_id": "1",
                "media_type": "tv",
            },
        )
        self.assertEqual([item["url"] for item in result], ["720", "1080"])

    def test_custom_priority_keywords_and_exclude_words(self) -> None:
        items = [
            {
                "title": "Movie 简中",
                "url": "zh",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Movie 繁中",
                "url": "cht",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Movie 英字",
                "url": "en",
                "source": "s",
                "type": "115",
                "size": "",
            },
            {
                "title": "Movie 简中 TC",
                "url": "tc",
                "source": "s",
                "type": "115",
                "size": "",
            },
        ]
        filters = {
            "priority": "custom",
            "custom_priority": "简中,繁中,英字",
            "min_size_gb": 0,
            "max_size_gb": 0,
            "chinese_subs": False,
            "exclude_words": "TC",
            "top_n": 0,
        }
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual([item["url"] for item in result], ["zh", "cht", "en"])


if __name__ == "__main__":
    unittest.main()
