from __future__ import annotations

import tempfile
import unittest
import posixpath
import json
import io
import urllib.error
from pathlib import Path
from unittest.mock import patch

from app import organizer
from app.config import load_config
from app.service import AppService, ServiceError


def apply_legacy_movie_rename(config: dict) -> None:
    config["rename"].update(
        {
            "movie_folder": "{title}.{year}<.[[tmdbid={tmdb_id}]]>",
            "movie_file": "{title}<.{en_title.replace('.', ' ')}>.{year}<.{resource_type}><.{resource_effect.replace('.', ' ')}><.{resource_pix}><.{video_encode}><.{audio_encode}>{ext}",
        }
    )


class OrganizerModuleTests(unittest.TestCase):
    def test_parse_movie_and_episode_names(self) -> None:
        movie = organizer.parse_media_filename(
            "钢铁侠.2008.1080p.BluRay.x264-TnT.mkv"
        )
        self.assertEqual(movie["title"], "钢铁侠")
        self.assertEqual(movie["year"], 2008)
        self.assertEqual(movie["media_type"], "movie")
        self.assertEqual(movie["resolution"], "1080")
        self.assertEqual(movie["source"], "bluray")
        self.assertEqual(movie["group"], "TnT")
        episode = organizer.parse_media_filename(
            "绝命毒师.S01E02.2160p.WEB-DL.mkv"
        )
        self.assertEqual(episode["title"], "绝命毒师")
        self.assertEqual(episode["media_type"], "tv")
        self.assertEqual(episode["season"], 1)
        self.assertEqual(episode["episode"], 2)

    def test_category_rules_and_template_rendering(self) -> None:
        rules = organizer.parse_category_rules(
            "电影/动画电影 | type=movie | genre=动画,动漫\n"
            "电影/华语电影 | type=movie | lang=zh,cn\n"
            "电影/未分类 | type=movie"
        )
        item = {
            "media_type": "movie",
            "genres": ["动画"],
            "original_language": "ja",
        }
        self.assertEqual(
            organizer._select_category(item, rules), "电影/动画电影"
        )
        item["genres"] = []
        item["original_language"] = "zh"
        self.assertEqual(
            organizer._select_category(item, rules), "电影/华语电影"
        )
        item["original_language"] = ""
        self.assertEqual(
            organizer._select_category(item, rules), "电影/未分类"
        )
        self.assertEqual(
            organizer._render_template(
                "{title} ({year})/Season {season:02d}",
                {"title": "测试剧", "year": "", "season": 1},
            ),
            "测试剧/Season 01",
        )
        self.assertEqual(
            organizer._render_template(
                "{title.upper()} - S{season:02d}",
                {"title": "Breaking Bad", "season": 1},
            ),
            "BREAKING BAD - S01",
        )
        self.assertEqual(
            organizer._render_template(
                "{title.lower().replace(' ', '.')}",
                {"title": "Iron Man"},
            ),
            "iron.man",
        )

    def test_config_validation(self) -> None:
        config = organizer.merge_organizer_config(
            None,
            {
                "directories": {
                    "source_dirs": "/media/待整理\n/media/下载",
                    "extensions": "mkv, mp4",
                },
                "wash": {"mode": "always"},
                "ai": {
                    "enabled": True,
                    "api_url": "http://127.0.0.1:11434/v1",
                    "model": "qwen",
                },
            },
        )
        self.assertEqual(
            config["directories"]["source_dirs"],
            ["/media/待整理", "/media/下载"],
        )
        self.assertEqual(config["directories"]["extensions"], ".mkv,.mp4")
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"rename": {"movie_file": "../escape"}}
            )
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"category": {"rules": "bad | unknown=1"}}
            )

    def test_tmdb_lookup_enriches_metadata(self) -> None:
        def fake_request(path, params, settings, proxy):
            if path == "/search/movie":
                return {
                    "results": [
                        {
                            "id": 1726,
                            "title": "钢铁侠",
                            "release_date": "2008-04-30",
                            "original_language": "en",
                            "genre_ids": [28, 878],
                        }
                    ]
                }
            if path == "/genre/movie/list":
                return {
                    "genres": [
                        {"id": 28, "name": "动作"},
                        {"id": 878, "name": "科幻"},
                    ]
                }
            return {}

        parsed = organizer.parse_media_filename("钢铁侠.2008.1080p.mkv")
        with patch.object(organizer, "_tmdb_request", side_effect=fake_request):
            metadata = organizer._tmdb_lookup(
                parsed,
                {"tmdb_api_key": "test-key", "tmdb_base_url": "https://api.themoviedb.org"},
                "",
                {},
            )
        self.assertIsNotNone(metadata)
        self.assertEqual(metadata["title"], "钢铁侠")
        self.assertEqual(metadata["year"], 2008)
        self.assertEqual(metadata["original_language"], "en")
        self.assertEqual(metadata["genres"], ["动作", "科幻"])

    def test_tmdb_lookup_rejects_title_mismatch_and_scores_results(self) -> None:
        parsed = organizer.parse_media_filename("想你了.2026.WEB-DL.1080p.mkv")
        settings = {
            "tmdb_api_key": "key",
            "tmdb_language": "zh-CN",
            "tmdb_base_url": "https://api.themoviedb.org",
        }

        def fake_request(path, params, settings, proxy):
            if path == "/search/movie":
                return {
                    "results": [
                        {
                            "id": 1684320,
                            "title": "My Left Hand is a Part of Me",
                            "original_title": "My Left Hand is a Part of Me",
                            "release_date": "2026-04-11",
                            "original_language": "pt",
                            "popularity": 99,
                        },
                        {
                            "id": 1713529,
                            "title": "想你了",
                            "original_title": "想你了",
                            "release_date": "2026-07-17",
                            "original_language": "zh",
                            "popularity": 5,
                        },
                    ]
                }
            if path == "/genre/movie/list":
                return {"genres": []}
            raise AssertionError(path)

        with patch.object(organizer, "_tmdb_request", side_effect=fake_request):
            result = organizer._tmdb_lookup(parsed, settings, "", {})
        self.assertEqual(result["tmdb_id"], "1713529")
        self.assertEqual(result["title"], "想你了")

        def wrong_only(path, params, settings, proxy):
            if path == "/search/movie":
                return {
                    "results": [
                        {
                            "id": 1684320,
                            "title": "My Left Hand is a Part of Me",
                            "original_title": "My Left Hand is a Part of Me",
                            "release_date": "2026-04-11",
                        }
                    ]
                }
            if path == "/genre/movie/list":
                return {"genres": []}
            raise AssertionError(path)

        with patch.object(organizer, "_tmdb_request", side_effect=wrong_only):
            self.assertIsNone(organizer._tmdb_lookup(parsed, settings, "", {}))

    def test_tmdb_lookup_uses_english_alias_fallback(self) -> None:
        parsed = organizer.parse_media_filename(
            "A.Part.of.Me.2026.1080p.WEB-DL.H265.AAC2.0-DreamHD.mkv"
        )
        settings = {
            "tmdb_api_key": "key",
            "tmdb_language": "zh-CN",
            "tmdb_base_url": "https://api.themoviedb.org",
        }

        def fake_request(path, params, settings, proxy):
            if path == "/search/movie":
                if params.get("language") == "zh-CN":
                    return {
                        "results": [
                            {
                                "id": 1147949,
                                "title": "A Part of Me",
                                "original_title": "A Part of Me",
                                "release_date": "2023-10-17",
                                "original_language": "en",
                            },
                            {
                                "id": 1713529,
                                "title": "想你了",
                                "original_title": "想你了",
                                "release_date": "2026-07-17",
                                "original_language": "zh",
                            },
                        ]
                    }
                return {
                    "results": [
                        {
                            "id": 1713529,
                            "title": "A Part of Me",
                            "original_title": "A Part of Me",
                            "release_date": "2026-07-17",
                            "original_language": "zh",
                        }
                    ]
                }
            if path == "/movie/1713529":
                return {
                    "id": 1713529,
                    "title": "想你了",
                    "original_title": "想你了",
                    "release_date": "2026-07-17",
                    "original_language": "zh",
                    "genres": [{"id": 18, "name": "剧情"}],
                }
            if path == "/genre/movie/list":
                return {"genres": [{"id": 18, "name": "剧情"}]}
            raise AssertionError((path, params))

        with patch.object(organizer, "_tmdb_request", side_effect=fake_request):
            result = organizer._tmdb_lookup(parsed, settings, "", {})
        self.assertEqual(result["tmdb_id"], "1713529")
        self.assertEqual(result["title"], "想你了")
        self.assertEqual(result["genres"], ["剧情"])

    def test_optional_rename_blocks_and_default_templates(self) -> None:
        parsed = organizer.parse_media_filename(
            "钢铁侠.2008.BluRay.DV.HDR.2160p.H265.10bit.TrueHD.7.1.mkv"
        )
        values = organizer._rename_values(parsed)
        values["tmdb_id"] = "1726"
        folder_template = organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["movie_folder"]
        file_template = organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["movie_file"]
        self.assertEqual(
            organizer._render_template(folder_template, values),
            "G-钢铁侠-2008-(tmdb = 1726)",
        )
        self.assertEqual(
            organizer._render_template(file_template, values),
            "钢铁侠.2008.2160p.BluRay.DV HDR.H265.TrueHD.7.1.mkv",
        )
        rich_movie = organizer._rename_values(
            {
                "title": "钢铁侠",
                "year": 2008,
                "media_type": "movie",
                "resolution": "2160p",
                "source": "bluray",
                "codec": "H265",
                "audio": "TrueHD.7.1",
                "group": "TnT",
                "fps": "60FPS",
                "resource_version": "IMAX",
                "dv": True,
                "hdr": True,
                "ext": ".mkv",
            }
        )
        self.assertEqual(
            organizer._render_template(file_template, rich_movie),
            "钢铁侠.2008.2160p.60FPS.IMAX.TnT.BluRay.DV HDR.H265.TrueHD.7.1-TnT.mkv",
        )
        values["year"] = ""
        values["tmdb_id"] = ""
        self.assertEqual(organizer._render_template(folder_template, values), "G-钢铁侠")
        self.assertEqual(values["first_letter"], "G")
        tv_values = organizer._rename_values(
            organizer.parse_media_filename(
                "长安的荔枝.2025.S01E02.2160p.WEB-DL.H265.mkv"
            )
        )
        self.assertEqual(
            organizer._render_template(
                organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["tv_folder"], tv_values
            ),
            "C-长安的荔枝-2025",
        )
        self.assertEqual(
            organizer._render_template(
                organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["tv_file"], tv_values
            ),
            "长安的荔枝.2025.S01E02.2160p.WEB-DL.H265.mkv",
        )
        rich_tv = organizer._rename_values(
            {
                "title": "长安的荔枝",
                "year": 2025,
                "media_type": "tv",
                "season": 1,
                "episode": 2,
                "resolution": "2160p",
                "source": "web-dl",
                "codec": "H265",
                "audio": "TrueHD.7.1",
                "group": "TnT",
                "fps": "60FPS",
                "resource_version": "IMAX",
                "dv": True,
                "hdr": True,
                "ext": ".mkv",
            }
        )
        self.assertEqual(
            organizer._render_template(
                organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["tv_file"], rich_tv
            ),
            "长安的荔枝.2025.S01E02.2160p.60FPS.IMAX.TnT.WEB-DL.DV HDR.H265.TrueHD.7.1-TnT.mkv",
        )

    def test_legacy_default_templates_migrate_but_custom_templates_remain(self) -> None:
        legacy = organizer.load_organizer_config(
            {
                "rename": {
                    "movie_folder": "{first_letter}-{title} - {year} - [(tmdb = {tmdb_id})]",
                    "movie_file": "{title}.{year}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect}><.{video_encode}><.{audio_encode}><-{resource_team}>",
                    "tv_file": "{custom}",
                }
            }
        )
        self.assertEqual(legacy["rename"]["movie_folder"], "{first_letter}-{title}-{year}-(tmdb = {tmdb_id})")
        self.assertEqual(
            legacy["rename"]["movie_file"],
            "{title}<.{year}>.{resource_pix}<.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect.replace('.', ' ')}><.{video_encode}><.{audio_encode}><-{resource_team}>{ext}",
        )
        self.assertEqual(legacy["rename"]["tv_file"], "{custom}")

    def test_duplicate_english_title_is_omitted_from_rename(self) -> None:
        values = organizer._rename_values(
            {
                "title": "想你了",
                "en_title": "想你了",
                "year": 2026,
                "media_type": "movie",
                "resolution": "1080",
                "source": "web-dl",
                "codec": "H265",
                "audio": "AAC",
            }
        )
        self.assertEqual(values["en_title"], "")
        old_template = (
            "{title}<.{en_title.replace('.', ' ')}>.{year}"
            "<.{resource_type}><.{resource_effect.replace('.', ' ')}>"
            "<.{resource_pix}><.{video_encode}><.{audio_encode}>{ext}"
        )
        self.assertEqual(
            organizer._render_template(old_template, values),
            "想你了.2026.WEB-DL.1080p.H265.AAC",
        )

    def test_moviepilot_category_yaml(self) -> None:
        rules = organizer.parse_category_yaml(organizer.DEFAULT_CATEGORY_YAML)
        self.assertEqual(
            [rule["category"] for rule in rules if rule["media_type"] == "movie"],
            ["电影/动画电影", "电影/华语电影", "电影/外语电影"],
        )
        self.assertEqual(
            [rule["category"] for rule in rules if rule["media_type"] == "tv"],
            [
                "电视剧/国漫",
                "电视剧/日番",
                "电视剧/纪录片",
                "电视剧/儿童",
                "电视剧/综艺",
                "电视剧/国产剧",
                "电视剧/欧美剧",
                "电视剧/日韩剧",
                "电视剧/未分类",
            ],
        )
        prefixed_rules = organizer.parse_category_yaml(
            "movie:\n"
            "  /电影/动画电影:\n"
            "    genre_ids: '16'\n"
            "  movie/日影:\n"
            "    original_language: 'ja'\n"
        )
        self.assertEqual(
            [rule["category"] for rule in prefixed_rules],
            ["电影/动画电影", "电影/日影"],
        )
        movie = {
            "media_type": "movie",
            "genre_ids": [16],
            "original_language": "en",
            "origin_country": [],
            "production_countries": [],
            "year": 2024,
        }
        self.assertEqual(
            organizer._select_category_yaml(movie, rules), "电影/动画电影"
        )
        movie["genre_ids"] = [28]
        movie["original_language"] = "zh"
        self.assertEqual(
            organizer._select_category_yaml(movie, rules), "电影/华语电影"
        )
        movie["original_language"] = "en"
        self.assertEqual(
            organizer._select_category_yaml(movie, rules), "电影/外语电影"
        )
        tv = {
            "media_type": "tv",
            "genre_ids": [16],
            "original_language": "ja",
            "origin_country": ["JP"],
            "production_countries": [],
            "year": 2024,
        }
        self.assertEqual(
            organizer._select_category_yaml(tv, rules), "电视剧/日番"
        )
        tv["genre_ids"] = [18]
        tv["origin_country"] = ["US"]
        self.assertEqual(
            organizer._select_category_yaml(tv, rules), "电视剧/欧美剧"
        )
        custom = organizer.parse_category_yaml(
            "movie:\n"
            "  新片:\n"
            "    release_year: '2020-2024'\n"
            "    original_language: '!zh,en'\n"
            "  其他:\n"
        )
        self.assertEqual(
            organizer._select_category_yaml(
                {
                    "media_type": "movie",
                    "year": 2022,
                    "original_language": "ja",
                },
                custom,
            ),
            "电影/新片",
        )
        self.assertEqual(
            organizer._select_category_yaml(
                {
                    "media_type": "movie",
                    "year": 2022,
                    "original_language": "zh",
                },
                custom,
            ),
            "电影/其他",
        )

    def test_legacy_default_category_yaml_migrates_to_moviepilot_defaults(self) -> None:
        loaded = organizer.load_organizer_config(
            {"category": {"yaml": organizer.LEGACY_DEFAULT_CATEGORY_YAML}}
        )
        rules = organizer.parse_category_yaml(loaded["category"]["yaml"])
        self.assertEqual(
            [rule["category"] for rule in rules if rule["media_type"] == "movie"],
            ["电影/动画电影", "电影/华语电影", "电影/外语电影"],
        )
        custom = organizer.load_organizer_config(
            {"category": {"yaml": "movie:\n  /电影/纪录片:\n    genre_ids: '99'\n"}}
        )
        custom_rules = organizer.parse_category_yaml(custom["category"]["yaml"])
        self.assertIn("电影/纪录片", [rule["category"] for rule in custom_rules])

    def test_wash_yaml_strategies(self) -> None:
        yaml_text = """动画电影1080:
  media_type: movie
  category: 动画电影
  mode: skip
  prefer:
    max_pix: 1080p
    dv: avoid
    size: large
  old_version_target: redundant
默认洗版:
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing
"""
        strategies = organizer.parse_wash_yaml(yaml_text)
        self.assertEqual(strategies[1]["mode"], "better")
        selected = organizer._select_wash_strategy(
            strategies,
            {"media_type": "movie"},
            "电影/动画电影",
        )
        self.assertEqual(selected["mode"], "skip")
        self.assertEqual(selected["prefer_resolution"], "1080p")
        self.assertEqual(selected["prefer_dv"], "avoid")
        self.assertEqual(selected["tie_size"], "large")
        self.assertEqual(selected["loser_dir"], "redundant")
        selected_tv = organizer._select_wash_strategy(
            strategies, {"media_type": "tv"}, "电视剧/国产剧"
        )
        self.assertEqual(selected_tv["mode"], "better")
        defaults = organizer.parse_wash_yaml(organizer.DEFAULT_WASH_YAML)
        self.assertEqual(
            [item["name"] for item in defaults],
            [
                "电影洗版策略",
                "剧集洗版策略",
                "小姐姐洗版策略",
                "小姐姐兜底策略",
                "电影兜底策略",
                "剧集兜底策略",
            ],
        )
        movie_strategy = defaults[0]
        self.assertGreater(
            organizer._wash_priority_rank(
                movie_strategy,
                organizer.parse_media_filename(
                    "测试电影.2024.1080p.BluRay.H265.mkv"
                ),
            ),
            organizer._wash_priority_rank(
                movie_strategy,
                organizer.parse_media_filename(
                    "测试电影.2024.2160p.WEB-DL.H265.mkv"
                ),
            ),
        )

    def test_wash_priority_levels_scope_and_modes(self) -> None:
        yaml_text = """电影1080P:
  mode: replace
  scope: group
  media_type: movie
  priority_level:
    - resource_pix: "1080p"
      resource_type: "BluRay"
      resource_team: "WiKi"
    - resource_pix: "1080p"
电影2160P:
  mode: replace
  scope: group
  media_type: movie
  priority_level:
    - resource_team: "WiKi"
      resource_effect: "!DV"
    - resource_pix: "2160p,4k"
      resource_type: "BluRay"
      resource_effect: "!DV"
    - resource_pix: "1080p"
电影兜底:
  media_type: movie
  mode: max_size
"""
        strategies = organizer.parse_wash_yaml(yaml_text)
        self.assertEqual(strategies[0]["mode"], "replace")
        self.assertEqual(strategies[0]["scope"], "group")
        self.assertEqual(len(strategies[1]["priority_level"]), 3)
        self.assertEqual(strategies[2]["mode"], "max_size")
        self.assertTrue(
            organizer._priority_condition_matches("2160p", "2160p,4k")
        )
        self.assertTrue(
            organizer._priority_condition_matches("DV HDR", "!DV") is False
        )
        self.assertTrue(organizer._priority_condition_matches("HDR", "!DV"))
        wiki = organizer.parse_media_filename(
            "测试电影.2024.2160p.BluRay.H265.HDR-WiKi.mkv"
        )
        dv = organizer.parse_media_filename(
            "测试电影.2024.2160p.BluRay.H265.DV.HDR-WiKi.mkv"
        )
        hd = organizer.parse_media_filename(
            "测试电影.2024.1080p.BluRay.H265.mkv"
        )
        self.assertEqual(strategies[1]["priority_level"][0]["resource_effect"], "!DV")
        self.assertEqual(organizer._wash_priority_rank(strategies[1], wiki), 3)
        self.assertEqual(organizer._wash_priority_rank(strategies[1], dv), 0)
        self.assertEqual(
            organizer._select_wash_strategy(strategies, wiki, "电影/未分类")["name"],
            "电影2160P",
        )
        self.assertEqual(
            organizer._select_wash_strategy(strategies, hd, "电影/未分类")["name"],
            "电影1080P",
        )
        self.assertEqual(organizer._wash_group_key(wiki), "2160")
        self.assertEqual(organizer._wash_group_key(hd), "1080")
        max_wash = strategies[2]
        self.assertEqual(
            organizer._decide_wash(
                0, 0, 200, 100, max_wash, new_rank=1, old_rank=1
            ),
            "replace",
        )
        self.assertEqual(
            organizer._decide_wash(
                0, 0, 50, 100, max_wash, new_rank=1, old_rank=1
            ),
            "skip",
        )
        min_wash = {**max_wash, "mode": "min_size"}
        self.assertEqual(
            organizer._decide_wash(
                0, 0, 50, 100, min_wash, new_rank=1, old_rank=1
            ),
            "replace",
        )
        self.assertEqual(
            organizer._decide_wash(
                0, 0, 50, 100, strategies[1], new_rank=3, old_rank=1
            ),
            "replace",
        )
        self.assertEqual(
            organizer._decide_wash(
                0, 0, 50, 100, strategies[1], new_rank=1, old_rank=3
            ),
            "skip",
        )
        self.assertEqual(
            organizer._decide_wash(
                400, 300, 50, 100, strategies[1], new_rank=1, old_rank=1
            ),
            "replace",
        )
        self.assertEqual(
            organizer._decide_wash(
                300, 400, 50, 100, strategies[1], new_rank=1, old_rank=1
            ),
            "skip",
        )
        coexist = {**max_wash, "mode": "coexist"}
        self.assertEqual(
            organizer._decide_wash(0, 0, 1, 1, coexist), "coexist"
        )

    def test_yaml_config_validation(self) -> None:
        config = organizer.merge_organizer_config(
            None,
            {
                "category": {"yaml": organizer.DEFAULT_CATEGORY_YAML},
                "wash": {"yaml": organizer.DEFAULT_WASH_YAML},
            },
        )
        self.assertIn("movie:", config["category"]["yaml"])
        self.assertIn("mode: replace", config["wash"]["yaml"])
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"category": {"yaml": "movie: [broken"}}
            )
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"wash": {"yaml": "默认:\n  mode: unknown\n"}}
            )

    def test_organizer_directories_save_without_strm_output(self) -> None:
        config = organizer.merge_organizer_config(
            None,
            {
                "directories": {
                    "storage": "p115",
                    "source_dirs": ["/影视整理/等待整理"],
                    "existing_dir": "/影视整理/存在目录",
                    "redundant_dir": "/影视整理/冗余目录",
                }
            },
        )
        self.assertEqual(
            config["directories"]["source_dirs"], ["/影视整理/等待整理"]
        )
        self.assertEqual(config["directories"]["existing_dir"], "/影视整理/存在目录")
        self.assertEqual(config["directories"]["redundant_dir"], "/影视整理/冗余目录")
        saved = organizer.merge_organizer_config(
            config, {"directories": {"strm_output_dir": ""}}
        )
        self.assertEqual(saved["directories"]["strm_output_dir"], "")

    def test_one_click_creates_three_organizer_directories(self) -> None:
        class FakeClient:
            def __init__(self, base_exists: bool, existing_subdirs: tuple[str, ...]):
                self.children = {"100": {}}
                self.mkdir_calls = []
                self.next_id = 200
                if base_exists:
                    self.children["100"] = {
                        name: str(self.next_id + index)
                        for index, name in enumerate(existing_subdirs)
                    }
                    self.next_id += len(existing_subdirs)
                self.base_exists = base_exists

            def fs_mkdir(self, name, pid=0):
                self.mkdir_calls.append((name, int(pid)))
                if int(pid) == 0:
                    if self.base_exists:
                        raise RuntimeError("目录已存在")
                    self.base_exists = True
                    return {"state": True}
                children = self.children.setdefault(str(pid), {})
                if name in children:
                    raise RuntimeError("目录已存在")
                children[name] = str(self.next_id)
                self.next_id += 1
                return {"state": True}

        def run_case(base_exists: bool, existing_subdirs: tuple[str, ...]):
            client = FakeClient(base_exists, existing_subdirs)

            def fake_list(_client, cid, base_path):
                if int(cid) == 0:
                    return (
                        [{"name": "影视整理", "path": "/影视整理", "cid": "100"}]
                        if client.base_exists
                        else []
                    )
                return [
                    {"name": name, "path": f"{base_path}/{name}", "cid": cid_value}
                    for name, cid_value in client.children.get(str(cid), {}).items()
                ]

            with (
                patch("app.cloud._new_p115_client", return_value=client),
                patch.object(organizer, "_list_p115_child_dirs", side_effect=fake_list),
            ):
                result = organizer.ensure_p115_organizer_directories("fake-cookie")
            return result, client

        result, client = run_case(False, ())
        self.assertEqual(
            result["directories"],
            [
                "/影视整理/等待整理",
                "/影视整理/存在目录",
                "/影视整理/冗余目录",
            ],
        )
        self.assertEqual(result["created"], ["/影视整理"] + result["directories"])
        self.assertEqual(result["reused"], [])
        self.assertEqual(
            client.mkdir_calls,
            [
                ("影视整理", 0),
                ("等待整理", 100),
                ("存在目录", 100),
                ("冗余目录", 100),
            ],
        )

        result, client = run_case(True, ("等待整理", "存在目录", "冗余目录"))
        self.assertEqual(result["created"], [])
        self.assertEqual(result["reused"], ["/影视整理"] + result["directories"])
        self.assertEqual(client.mkdir_calls, [])

        result, client = run_case(True, ("等待整理",))
        self.assertEqual(
            result["created"],
            ["/影视整理/存在目录", "/影视整理/冗余目录"],
        )
        self.assertIn("/影视整理/等待整理", result["reused"])
        self.assertEqual(
            client.mkdir_calls,
            [("存在目录", 100), ("冗余目录", 100)],
        )

    def test_adult_filename_scheme_category_and_wash(self) -> None:
        parsed = organizer.parse_media_filename(
            "SSIS-123.三上悠亚.作品名.1080p.WEB-DL.x264.mkv"
        )
        self.assertEqual(parsed["media_type"], "adult")
        self.assertEqual(parsed["code"], "SSIS-123")
        self.assertEqual(parsed["studio"], "SSIS")
        self.assertEqual(parsed["number"], "123")
        self.assertIn("三上悠亚", parsed["title"])
        values = organizer._rename_values(parsed)
        self.assertEqual(
            organizer._render_template("{code}", values), "SSIS-123"
        )
        self.assertEqual(
            organizer._render_template(
                organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["adult_file"], values
            ),
            "SSIS-123.三上悠亚 作品名.WEB-DL.1080p.x264.mkv",
        )
        category_rules = organizer.parse_category_yaml(
            organizer.DEFAULT_CATEGORY_YAML
        )
        adult_rules = [
            rule for rule in category_rules if rule["media_type"] == "adult"
        ]
        category = organizer._select_category_yaml(parsed, adult_rules)
        self.assertEqual(category, "小姐姐/日本有码")
        fc2 = organizer.parse_media_filename(
            "FC2-PPV-1234567.素人.无码.1080p.mp4"
        )
        self.assertEqual(
            organizer._select_category_yaml(fc2, adult_rules), "小姐姐/FC2"
        )
        self.assertEqual(
            organizer._media_identity(organizer.parse_media_filename("ssis-001.mp4")),
            organizer._media_identity(organizer.parse_media_filename("SSIS-001.mp4")),
        )
        strategies = organizer.parse_wash_yaml(organizer.DEFAULT_WASH_YAML)
        selected = organizer._select_wash_strategy(
            strategies, parsed, category
        )
        self.assertEqual(selected["name"], "小姐姐洗版策略")
        self.assertEqual(selected["media_type"], "adult")
        self.assertEqual(selected["mode"], "replace")
        self.assertTrue(selected["priority_level"])
        normal = organizer.parse_media_filename(
            "The.Movie.2024.1080p.BluRay.mkv"
        )
        self.assertEqual(normal["media_type"], "movie")
        self.assertFalse(normal.get("code"))

    def test_adult_code_strips_release_suffix(self) -> None:
        for filename in (
            "idpc-018ch.1080p.mp4",
            "IDPC-018C.1080p.mp4",
        ):
            with self.subTest(filename=filename):
                parsed = organizer.parse_media_filename(filename)
                self.assertEqual(parsed["media_type"], "adult")
                self.assertEqual(parsed["code"], "IDPC-018")
                self.assertEqual(parsed["studio"], "IDPC")
                self.assertEqual(parsed["number"], "018")
                rules = organizer.parse_category_yaml(
                    organizer.DEFAULT_CATEGORY_YAML
                )
                adult_rules = [
                    rule for rule in rules if rule["media_type"] == "adult"
                ]
                category = organizer._select_category_yaml(parsed, adult_rules)
                self.assertTrue(category.startswith("小姐姐/"))

    def test_cloud_junk_rejects_promotional_and_tiny_videos(self) -> None:
        self.assertTrue(
            organizer._cloud_junk(
                {"name": "苍老师强力推荐.txt", "size": 5 * 1024 * 1024}
            )
        )
        self.assertTrue(
            organizer._cloud_junk(
                {
                    "name": "全 网 最 劲 体 育 电 竞 直 播 平 台.url",
                    "size": 100,
                }
            )
        )
        self.assertTrue(
            organizer._cloud_small_video(
                {"name": "Unknown.Clip.mp4", "size": 5 * 1024 * 1024},
                30 * 1024 * 1024,
            )
        )
        self.assertFalse(
            organizer._cloud_small_video(
                {"name": "Unknown.Clip.mp4", "size": 5 * 1024 * 1024}, 0
            )
        )
        self.assertFalse(
            organizer._cloud_small_video(
                {"name": "Normal.Movie.2026.1080p.mkv", "size": 2 * 1024 * 1024 * 1024},
                30 * 1024 * 1024,
            )
        )

    def test_existing_yaml_gets_adult_scheme(self) -> None:
        self.assertIn("  /电影/动画电影:", organizer.DEFAULT_CATEGORY_YAML)
        self.assertIn("  /电视剧/国漫:", organizer.DEFAULT_CATEGORY_YAML)
        self.assertIn("  /小姐姐/FC2:", organizer.DEFAULT_CATEGORY_YAML)
        config = organizer.load_organizer_config(
            {
                "category": {"yaml": "movie:\n  外语电影:\n"},
                "wash": {"yaml": "默认洗版:\n  mode: skip\n"},
            }
        )
        self.assertIn("adult:", config["category"]["yaml"])
        self.assertIn("  /电影/外语电影:", config["category"]["yaml"])
        self.assertIn("  /小姐姐/FC2:", config["category"]["yaml"])
        strategies = organizer.parse_wash_yaml(config["wash"]["yaml"])
        self.assertTrue(any(item.get("media_type") == "adult" for item in strategies))
        self.assertEqual(
            config["rename"]["adult_folder"],
            organizer.DEFAULT_ORGANIZER_CONFIG["rename"]["adult_folder"],
        )

    def test_metatube_lookup_enriches_metadata(self) -> None:
        parsed = organizer.parse_media_filename(
            "SSIS-123.广告标题.1080p.WEB-DL.x264.mkv"
        )
        calls = []
        responses = [
            {
                "data": [
                    {
                        "id": "movie-1",
                        "number": "SSIS-123",
                        "title": "搜索标题",
                        "provider": "javbus",
                        "actors": ["三上悠亚"],
                        "release_date": "2024-05-01",
                    }
                ]
            },
            {
                "data": {
                    "id": "movie-1",
                    "number": "SSIS-123",
                    "title": "MetaTube 正式标题",
                    "maker": "S1 NO.1 STYLE",
                    "label": "S1",
                    "series": "测试系列",
                    "genres": ["剧情"],
                    "actors": ["三上悠亚"],
                    "release_date": "2024-05-01",
                    "provider": "javbus",
                }
            },
        ]

        def fake_request_json(request, **kwargs):
            calls.append((request.full_url, request.get_header("Authorization")))
            return responses[len(calls) - 1]

        with patch.object(organizer, "_request_json", side_effect=fake_request_json):
            result = organizer._metatube_lookup(
                parsed,
                {
                    "metatube_enabled": True,
                    "metatube_server": "http://metatube.local:8080/",
                    "metatube_token": "token-1",
                },
                "",
            )
        self.assertEqual(
            calls[0][0],
            "http://metatube.local:8080/v1/movies/search?q=SSIS-123&fallback=true",
        )
        self.assertEqual(
            calls[1][0], "http://metatube.local:8080/v1/movies/javbus/movie-1"
        )
        self.assertEqual(calls[0][1], "Bearer token-1")
        self.assertEqual(result["title"], "MetaTube 正式标题")
        self.assertEqual(result["studio"], "S1 NO.1 STYLE")
        self.assertEqual(result["actress"], "三上悠亚")
        self.assertEqual(result["year"], 2024)
        self.assertEqual(result["genres"], ["剧情"])
        self.assertEqual(result["series"], "测试系列")
        with patch.object(organizer, "_request_json", return_value={"data": []}):
            self.assertEqual(
                organizer._metatube_lookup(
                    parsed,
                    {"metatube_server": "http://metatube.local:8080"},
                    "",
                ),
                {},
            )

    def test_metatube_search_returns_result_cards(self) -> None:
        payload = {
            "data": [
                {
                    "number": "ssis-123",
                    "title": "测试标题",
                    "actors": ["三上悠亚", "测试女优"],
                    "maker": "S1 NO.1 STYLE",
                    "release_date": "2025-01-02",
                    "cover": "https://image.example/cover.jpg",
                }
            ]
        }
        with patch.object(organizer, "_request_json", return_value=payload) as request:
            results = organizer.search_metatube(
                "SSIS-123", {"metatube_server": "http://metatube.local:8080"}, ""
            )
        self.assertEqual(len(results), 1)
        item = results[0]
        self.assertEqual(item["code"], "SSIS-123")
        self.assertEqual(item["title"], "测试标题")
        self.assertEqual(item["actress"], "三上悠亚 测试女优")
        self.assertEqual(item["studio"], "S1 NO.1 STYLE")
        self.assertEqual(item["poster_url"], "https://image.example/cover.jpg")
        self.assertIn("/v1/movies/search?", request.call_args.args[0].full_url)

    def test_metatube_censored_flag_drives_adult_category(self) -> None:
        parsed = organizer.parse_media_filename("IDPC-018CH.1080p.mp4")
        self.assertEqual(parsed["adult_censored"], "有码")
        responses = [
            {"data": [{"id": "m1", "number": "IDPC-018", "provider": "javbus", "title": "标题"}]},
            {"data": {"title": "标题", "tags": ["无码", "高清"]}},
        ]
        calls = []

        def fake_request_json(request, **kwargs):
            calls.append(request.full_url)
            return responses[len(calls) - 1]

        with patch.object(organizer, "_request_json", side_effect=fake_request_json):
            meta = organizer._metatube_lookup(
                parsed,
                {"metatube_server": "http://metatube.local"},
                "",
            )
        self.assertEqual(meta["adult_censored"], "无码")
        metadata = {**parsed, **meta}
        rules = organizer.parse_category_yaml(organizer.DEFAULT_CATEGORY_YAML)
        adult_rules = [rule for rule in rules if rule["media_type"] == "adult"]
        self.assertEqual(
            organizer._select_category_yaml(metadata, adult_rules),
            "小姐姐/无码",
        )
        metadata["adult_censored"] = "有码"
        self.assertEqual(
            organizer._select_category_yaml(metadata, adult_rules),
            "小姐姐/日本有码",
        )

    def test_legacy_adult_prefix_rules_migrate_to_metatube_flag(self) -> None:
        config = organizer.load_organizer_config(
            {
                "category": {
                    "yaml": "adult:\n  /小姐姐/FC2:\n    code_prefix: 'FC2'\n  /小姐姐/无码:\n    title_keywords: '无码,uncensored'\n  /小姐姐/日本有码:\n    code_prefix: 'SSIS,IPX'\n  /小姐姐/其他小姐姐:\n"
                }
            }
        )
        yaml_text = config["category"]["yaml"]
        self.assertIn("adult_censored: '无码'", yaml_text)
        self.assertIn("adult_censored: '有码'", yaml_text)

    def test_metatube_fields_work_in_category_and_wash_rules(self) -> None:
        metadata = organizer.parse_media_filename("IDPC-018CH.1080p.mp4")
        metadata.update(
            {
                "performers": ["三上悠亚"],
                "actress": "三上悠亚",
                "studio": "S1 NO.1 STYLE",
                "series": "测试系列",
                "tags": ["中文字幕", "剧情"],
                "genres": ["剧情"],
                "adult_censored": "有码",
                "meta_provider": "javbus",
            }
        )
        rules = organizer.parse_category_yaml(
            "adult:\n"
            "  /小姐姐/三上悠亚:\n    actress: '三上悠亚'\n"
            "  /小姐姐/S1:\n    studio: 'S1 NO.1 STYLE'\n"
            "  /小姐姐/中文字幕:\n    tags: '中文字幕'\n"
            "  /小姐姐/日本有码:\n    adult_censored: '有码'\n"
        )
        self.assertEqual(
            organizer._select_category_yaml(metadata, rules), "小姐姐/三上悠亚"
        )
        rules2 = organizer.parse_category_yaml(
            "adult:\n  /小姐姐/S1:\n    studio: 'S1'\n  /小姐姐/其他小姐姐:\n"
        )
        self.assertEqual(organizer._select_category_yaml(metadata, rules2), "小姐姐/S1")
        strategies = organizer.parse_wash_yaml(
            "小姐姐优先:\n"
            "  media_type: adult\n"
            "  mode: replace\n"
            "  priority_level:\n"
            "    - actress: '三上悠亚'\n"
            "      tags: '!无码'\n"
            "    - adult_censored: '有码'\n"
        )
        self.assertEqual(organizer._wash_priority_rank(strategies[0], metadata), 2)
        metadata["tags"] = ["中文字幕", "无码"]
        self.assertEqual(organizer._wash_priority_rank(strategies[0], metadata), 1)

    def test_metatube_connection_check(self) -> None:
        calls = []

        def fake_request_json(request, **kwargs):
            calls.append((request.full_url, request.get_header("Authorization")))
            return {"status": "ok", "data": []}

        with patch.object(organizer, "_request_json", side_effect=fake_request_json):
            result = organizer.test_metatube(
                "http://metatube.local:8080/v1", "meta-token", ""
            )
        self.assertTrue(result["ok"])
        self.assertEqual(calls[0][0], "http://metatube.local:8080/")
        self.assertEqual(calls[1][0], "http://metatube.local:8080/healthz")
        self.assertIn("/v1/movies/search?", calls[2][0])
        self.assertIn("q=SSIS-123", calls[2][0])
        self.assertEqual(calls[2][1], "Bearer meta-token")

        def root_identity_only(request, **kwargs):
            if request.full_url in {
                "http://metatube.local:8080",
                "http://metatube.local:8080/",
            }:
                return {
                    "data": {
                        "app": "metatube",
                        "version": "v1.4.1-d530c13",
                    }
                }
            if request.full_url.endswith("/healthz"):
                raise organizer.OrganizerError(
                    "MetaTube 服务请求失败（HTTP 404）"
                )
            return {"data": []}

        with patch.object(
            organizer, "_request_json", side_effect=root_identity_only
        ):
            result = organizer.test_metatube(
                "http://metatube.local:8080", "", ""
            )
        self.assertTrue(result["ok"])
        self.assertIn("v1.4.1-d530c13", result["message"])

        def unauthorized(request, **kwargs):
            if request.full_url.endswith("/healthz"):
                return {"status": "ok"}
            raise organizer.OrganizerError("MetaTube 搜索请求失败（HTTP 401）")

        with patch.object(organizer, "_request_json", side_effect=unauthorized):
            with self.assertRaises(organizer.OrganizerError) as raised:
                organizer.test_metatube("http://metatube.local:8080", "", "")
        self.assertIn("Token 认证失败", str(raised.exception))

    def test_p115_get_id_path_unbound_workaround(self) -> None:
        calls = []

        def fake_get_id(client, id=-1, path="", ensure_file=None, refresh=False):
            if isinstance(id, dict):
                path = id["path"]
            if str(path).startswith("/"):
                raise UnboundLocalError(
                    "cannot access local variable 'patht' where it is not associated with a value"
                )
            calls.append(("relative", path))
            return 42

        result = organizer._p115_get_id(
            fake_get_id, object(), "/影视整理", ensure_file=False
        )
        self.assertEqual(result, 42)
        self.assertEqual(calls, [("relative", "影视整理")])

    def test_ai_response_parsing(self) -> None:
        parsed = organizer.parse_media_filename("Unknown.Movie.mkv")
        response = {
            "choices": [
                {
                    "message": {
                        "content": '```json\n{"title":"未知电影","year":2024,"media_type":"movie","genres":["科幻"],"original_language":"en"}\n```'
                    }
                }
            ]
        }
        with patch.object(organizer, "_request_json", return_value=response):
            metadata = organizer._ai_identify(
                parsed,
                {
                    "enabled": True,
                    "api_url": "http://127.0.0.1:11434/v1",
                    "model": "test-model",
                    "api_key": "",
                },
            )
        self.assertEqual(metadata["title"], "未知电影")
        self.assertEqual(metadata["year"], 2024)
        self.assertEqual(metadata["genres"], ["科幻"])

    def test_ai_modes_and_deepseek_defaults(self) -> None:
        config = organizer.load_organizer_config(None)
        self.assertEqual(config["ai"]["mode"], "off")
        self.assertEqual(config["ai"]["api_url"], "https://api.deepseek.com")
        self.assertEqual(config["ai"]["model"], "deepseek-flash")
        legacy = organizer.load_organizer_config(
            {
                "ai": {
                    "enabled": True,
                    "api_url": "https://api.openai.com/v1",
                    "model": "",
                }
            }
        )
        self.assertEqual(legacy["ai"]["mode"], "assist")
        self.assertEqual(legacy["ai"]["api_url"], "https://api.deepseek.com")
        self.assertEqual(legacy["ai"]["model"], "deepseek-flash")
        forced = organizer.merge_organizer_config(
            config, {"ai": {"mode": "force", "api_key": "sk-test"}}
        )
        self.assertEqual(forced["ai"]["mode"], "force")
        self.assertEqual(forced["ai"]["model"], "deepseek-flash")
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(config, {"ai": {"mode": "unknown"}})
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"ai": {"mode": "assist", "model": ""}}
            )
        parsed = organizer.parse_media_filename("钢铁侠.2008.1080p.BluRay.mkv")
        with patch.object(organizer, "_request_json") as request:
            self.assertIsNone(organizer._ai_identify(parsed, config["ai"], ""))
        request.assert_not_called()
        metadata = {"title": "旧标题", "genres": [], "original_language": ""}
        organizer._merge_ai_metadata(
            metadata,
            {
                "title": "AI 标题",
                "year": 2008,
                "genres": ["动作"],
                "original_language": "en",
            },
            fill_only=True,
        )
        self.assertEqual(metadata["title"], "旧标题")
        self.assertEqual(metadata["year"], 2008)
        self.assertEqual(metadata["genres"], ["动作"])

    def test_analyze_organizer_yaml_outline_and_errors(self) -> None:
        category = organizer.analyze_organizer_yaml(
            "category", organizer.DEFAULT_CATEGORY_YAML
        )
        self.assertTrue(category["ok"])
        self.assertEqual(category["issues"], [])
        self.assertEqual(
            [section["key"] for section in category["sections"]],
            ["movie", "tv", "adult"],
        )
        self.assertIn("动画(16)", category["sections"][0]["items"][0]["tags"][0])

        wash_text = """
电影洗版:
  mode: replace
  media_type: movie
  priority_level:
    - resource_team: Wiki
      resource_pix: 2160p,1080p
    - resource_effect: '!DV'
  old_version_target: redundant
默认洗版:
  mode: max_size
"""
        wash = organizer.analyze_organizer_yaml("wash", wash_text)
        self.assertTrue(wash["ok"])
        self.assertEqual(wash["summary"], "共 2 条策略")
        first = wash["sections"][0]["items"][0]
        self.assertEqual(first["title"], "电影洗版")
        self.assertTrue(any("优先级 1" in detail for detail in first["details"]))
        self.assertTrue(any("制作组：Wiki" in detail for detail in first["details"]))

        warning = organizer.analyze_organizer_yaml(
            "wash", "默认洗版:\n  mode: max_size\n  unknown_option: yes\n"
        )
        self.assertTrue(warning["ok"])
        self.assertTrue(
            any("unknown_option" in issue["message"] for issue in warning["issues"])
        )
        invalid = organizer.analyze_organizer_yaml("category", "movie:\n  动画:\n    genre_ids: abc\n")
        self.assertFalse(invalid["ok"])
        self.assertTrue(invalid["issues"])


class OrganizerRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-organizer-")
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.target = self.root / "media"
        self.existing = self.root / "existing"
        self.redundant = self.root / "redundant"
        self.strm = self.root / "STRM"
        self.source.mkdir()
        self.config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(self.config)
        self.config["category"]["yaml"] = "movie:\n  未分类:\ntv:\n  未分类:\n"
        self.config["directories"].update(
            {
                "storage": "local",
                "source_dirs": [str(self.source)],
                "target_dir": str(self.target),
                "existing_dir": str(self.existing),
                "redundant_dir": str(self.redundant),
                "strm_output_dir": str(self.strm),
                "strm_enabled": True,
            }
        )
        self.settings = {"tmdb_api_key": ""}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_adult_scheme_recognizes_code_without_tmdb(self) -> None:
        video = self.source / "SSIS-123.三上悠亚.作品名.1080p.WEB-DL.x264.mkv"
        video.write_bytes(b"x" * 100)
        self.config["category"]["yaml"] = organizer.DEFAULT_CATEGORY_YAML
        self.config["category"]["rules"] = ""
        self.config["wash"]["yaml"] = organizer.DEFAULT_WASH_YAML
        with patch.object(
            organizer,
            "_tmdb_lookup",
            side_effect=AssertionError("小姐姐不应调用 TMDB"),
        ):
            result = organizer.run_organizer(
                self.config,
                settings={"tmdb_api_key": "fake-key"},
                dry_run=False,
            )
        self.assertEqual(result["moved"], 1)
        target = (
            self.target
            / "小姐姐"
            / "日本有码"
            / "SSIS-123"
            / "SSIS-123.三上悠亚 作品名.WEB-DL.1080p.x264.mkv"
        )
        self.assertTrue(target.exists())
        self.assertEqual(result["items"][0]["source_type"], "filename_code")

    def test_ai_force_uses_ai_before_tmdb(self) -> None:
        video = self.source / "神秘片名.mkv"
        video.write_bytes(b"x" * 100)
        self.config["ai"].update(
            {"mode": "force", "api_key": "sk-test", "model": "deepseek-flash"}
        )
        ai_meta = {
            "title": "AI 识别片名",
            "year": 2024,
            "media_type": "movie",
            "genres": ["动作"],
            "original_language": "ja",
        }
        with (
            patch.object(organizer, "_ai_identify", return_value=ai_meta) as ai,
            patch.object(
                organizer,
                "_tmdb_lookup",
                side_effect=AssertionError("强制 AI 模式应先使用 AI"),
            ) as tmdb,
        ):
            result = organizer.run_organizer(
                self.config,
                settings={"tmdb_api_key": "key"},
                dry_run=False,
            )
        ai.assert_called_once()
        tmdb.assert_not_called()
        self.assertEqual(result["moved"], 1)
        self.assertEqual(result["items"][0]["title"], "AI 识别片名")
        self.assertEqual(result["items"][0]["source_type"], "ai_force")

    def test_ai_assist_skips_ai_when_tmdb_is_complete(self) -> None:
        video = self.source / "钢铁侠.2008.1080p.BluRay.mkv"
        video.write_bytes(b"x" * 100)
        self.config["ai"].update(
            {"mode": "assist", "api_key": "sk-test", "model": "deepseek-flash"}
        )
        with (
            patch.object(organizer, "_ai_identify") as ai,
            patch.object(
                organizer,
                "_tmdb_lookup",
                return_value={
                    "title": "钢铁侠",
                    "year": 2008,
                    "media_type": "movie",
                    "genres": ["动作"],
                    "original_language": "en",
                    "tmdb_id": "1726",
                },
            ),
        ):
            result = organizer.run_organizer(
                self.config,
                settings={"tmdb_api_key": "key"},
                dry_run=False,
            )
        ai.assert_not_called()
        self.assertEqual(result["items"][0]["source_type"], "tmdb")

    def test_sha1_duplicate_moves_to_existing_before_recognition(self) -> None:
        old = self.target / "电影" / "已有目录" / "任意旧文件名.mkv"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"same-content" * 20)
        incoming = self.source / "完全不同的名字.mkv"
        incoming.write_bytes(b"same-content" * 20)
        result = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(result["existing_sha1"], 1)
        self.assertEqual(result["moved"], 0)
        self.assertEqual(result["unrecognized"], 0)
        self.assertTrue(old.exists())
        self.assertFalse(incoming.exists())
        self.assertTrue((self.existing / incoming.name).exists())
        self.assertEqual(result["items"][0]["action"], "existing")

    def test_wash_priority_outweighs_resolution(self) -> None:
        old = (
            self.target
            / "电影"
            / "未分类"
            / "测试电影.2020"
            / "测试电影 (2020) 1080p WEB-DL-WiKi.mkv"
        )
        old.parent.mkdir(parents=True)
        old.write_bytes(b"old" * 20)
        incoming = self.source / "测试电影.2020.2160p.BluRay.mkv"
        incoming.write_bytes(b"new" * 100)
        self.config["wash"]["yaml"] = """电影优先级:
  mode: replace
  media_type: movie
  priority_level:
    - resource_team: "WiKi"
    - resource_pix: "2160p"
"""
        result = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(result["kept_existing"], 1)
        self.assertTrue(old.exists())
        self.assertFalse(incoming.exists())

    def test_wash_group_scope_keeps_different_resolutions(self) -> None:
        old = (
            self.target
            / "电影"
            / "未分类"
            / "测试电影.2020"
            / "测试电影 (2020) 2160p BluRay.mkv"
        )
        old.parent.mkdir(parents=True)
        old.write_bytes(b"old" * 20)
        incoming = self.source / "测试电影.2020.1080p.BluRay.mkv"
        incoming.write_bytes(b"new" * 100)
        self.config["wash"]["yaml"] = """电影分组:
  mode: replace
  media_type: movie
  scope: group
  priority_level:
    - resource_pix: "2160p"
    - resource_pix: "1080p"
"""
        result = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(result["moved"], 1)
        self.assertEqual(result["replaced"], 0)
        self.assertTrue(old.exists())
        self.assertTrue(
            (
                self.target
                / "电影"
                / "未分类"
                / "测试电影.2020"
                / "测试电影.2020.BluRay.1080p.mkv"
            ).exists()
        )

    def test_dry_run_and_actual_move_with_sidecars(self) -> None:
        movie = self.source / "钢铁侠.2008.1080p.BluRay.x264-TnT.mkv"
        subtitle = self.source / "钢铁侠.2008.1080p.BluRay.x264-TnT.srt"
        episode = self.source / "绝命毒师.S01E01.1080p.WEB-DL.mkv"
        unknown = self.source / "S01E01.mkv"
        for path in (movie, subtitle, episode, unknown):
            path.write_bytes(b"x" * 100)
        dry = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=True
        )
        self.assertEqual(dry["scanned"], 3)
        self.assertEqual(dry["moved"], 2)
        self.assertEqual(dry["unrecognized"], 1)
        self.assertTrue(movie.exists())
        self.assertFalse(self.target.exists())

        actual = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(actual["scanned"], 3)
        self.assertEqual(actual["moved"], 2)
        self.assertEqual(actual["unrecognized"], 1)
        self.assertEqual(actual["strm_created"], 2)
        self.assertEqual(actual["strm_failed"], 0)
        self.assertFalse(movie.exists())
        self.assertFalse(episode.exists())
        self.assertTrue((self.target / "电影" / "未分类" / "钢铁侠.2008" / "钢铁侠.2008.BluRay.1080p.x264.mkv").exists())
        self.assertTrue((self.target / "电影" / "未分类" / "钢铁侠.2008" / "钢铁侠.2008.BluRay.1080p.x264.srt").exists())
        self.assertTrue((self.target / "电视剧" / "未分类" / "J-绝命毒师" / "绝命毒师.S01E01.1080p.WEB-DL.mkv").exists())
        self.assertTrue((self.redundant / "S01E01.mkv").exists())
        movie_target = (
            self.target / "电影" / "未分类" / "钢铁侠.2008" / "钢铁侠.2008.BluRay.1080p.x264.mkv"
        )
        movie_strm = (
            self.strm / "电影" / "未分类" / "钢铁侠.2008" / "钢铁侠.2008.BluRay.1080p.x264.strm"
        )
        self.assertTrue(movie_strm.exists())
        self.assertEqual(
            movie_strm.read_text(encoding="utf-8").strip(),
            movie_target.resolve().as_posix(),
        )
        self.assertTrue(
            (
                self.strm
                / "电视剧"
                / "未分类"
                / "J-绝命毒师"
                / "绝命毒师.S01E01.1080p.WEB-DL.strm"
            ).exists()
        )

    def test_better_version_replaces_existing_and_keeps_old(self) -> None:
        old = (
            self.target
            / "电影"
            / "未分类"
            / "测试电影.2020"
            / "测试电影 (2020) 1080p BluRay.mkv"
        )
        old.parent.mkdir(parents=True)
        old.write_bytes(b"old" * 20)
        new = self.source / "测试电影.2020.2160p.BluRay.mkv"
        new.write_bytes(b"new" * 100)
        result = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(result["replaced"], 1)
        self.assertFalse(new.exists())
        self.assertTrue(
            (
                self.target
                / "电影"
                / "未分类"
                / "测试电影.2020"
                / "测试电影.2020.BluRay.2160p.mkv"
            ).exists()
        )
        self.assertTrue(
            (
                self.strm
                / "电影"
                / "未分类"
                / "测试电影.2020"
                / "测试电影.2020.BluRay.2160p.strm"
            ).exists()
        )
        self.assertTrue(
            (
                self.existing
                / "电影"
                / "未分类"
                / "测试电影.2020"
                / "测试电影.2020.BluRay.2160p.mkv"
            ).exists()
        )


    def test_unmatched_tmdb_is_not_treated_as_movie(self) -> None:
        video = self.source / "苍老师强力推荐.mp4"
        video.write_bytes(b"x" * 100)
        self.settings = {"tmdb_api_key": "fake-key"}
        with patch.object(organizer, "_tmdb_lookup", return_value=None):
            result = organizer.run_organizer(
                self.config, settings=self.settings, dry_run=False
            )
        self.assertEqual(result["moved"], 0)
        self.assertEqual(result["unrecognized"], 1)
        self.assertTrue((self.redundant / "苍老师强力推荐.mp4").exists())
        self.assertEqual(result["items"][0]["message"], "TMDB 未识别到影片")

    def test_min_video_size_zero_disables_small_video_filter(self) -> None:
        video = self.source / "小样本视频.mp4"
        video.write_bytes(b"x" * (2 * 1024 * 1024))
        self.config["directories"]["min_video_size_mb"] = 30
        result = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(result["moved"], 0)
        self.assertEqual(result["unrecognized"], 1)
        self.assertTrue((self.redundant / "小样本视频.mp4").exists())
        self.settings = {"tmdb_api_key": "fake-key"}
        merged = organizer.merge_organizer_config(
            self.config,
            {"directories": {"min_video_size_mb": 0}},
        )
        self.assertEqual(merged["directories"]["min_video_size_mb"], 0)
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                self.config, {"directories": {"min_video_size_mb": -1}}
            )

    def test_adult_code_wins_over_promotional_words_and_uses_metatube(self) -> None:
        video = self.source / "idpc-018ch强力推荐.mp4"
        video.write_bytes(b"x" * 100)
        self.config["category"]["yaml"] = organizer.DEFAULT_CATEGORY_YAML
        self.config["category"]["rules"] = ""
        self.config["wash"]["yaml"] = organizer.DEFAULT_WASH_YAML
        settings = {
            "tmdb_api_key": "fake-key",
            "metatube_enabled": True,
            "metatube_server": "http://metatube.local",
        }
        with (
            patch.object(organizer, "_tmdb_lookup", side_effect=AssertionError("小姐姐不应调用 TMDB")),
            patch.object(
                organizer,
                "_metatube_lookup",
                return_value={"title": "MetaTube 标题", "year": 2024},
            ) as lookup,
        ):
            result = organizer.run_organizer(
                self.config, settings=settings, dry_run=False
            )
        self.assertEqual(result["moved"], 1)
        self.assertEqual(result["unrecognized"], 0)
        lookup.assert_called_once()
        target = str(result["items"][0]["target"])
        self.assertIn("小姐姐", target)
        self.assertIn("IDPC-018", target)
        self.assertNotIn("IDPC-018CH", target)
        self.assertNotIn("冗余", target)


class OrganizerServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-organizer-service-")
        root = Path(self._tmp.name)
        self.config = load_config(
            {
                "STRMBANK_CONFIG_DIR": str(root / "config"),
                "STRMBANK_MEDIA_ROOT": str(root / "media"),
                "STRMBANK_LOGO_DIR": str(root / "logo"),
            }
        )
        self.service = AppService(self.config)
        self.addCleanup(self.service.close)
        self.addCleanup(self._tmp.cleanup)

    def test_create_organizer_directories_uses_115_account(self) -> None:
        payload = {
            "base": "/影视整理",
            "source_dirs": ["/影视整理/等待整理"],
            "existing_dir": "/影视整理/存在目录",
            "redundant_dir": "/影视整理/冗余目录",
            "directories": [
                "/影视整理/等待整理",
                "/影视整理/存在目录",
                "/影视整理/冗余目录",
            ],
        }
        with (
            patch.object(self.service, "p115_cookies", return_value="fake-cookie"),
            patch(
                "app.service.organizer.ensure_p115_organizer_directories",
                return_value=payload,
            ) as create,
        ):
            result = self.service.create_organizer_directories()
        for key, value in payload.items():
            self.assertEqual(result[key], value)
        self.assertEqual(
            result["organizer"]["config"]["directories"]["source_dirs"],
            ["/影视整理/等待整理"],
        )
        create.assert_called_once_with("fake-cookie")
        saved = self.service.get_organizer()["config"]["directories"]
        self.assertEqual(saved["source_dirs"], ["/影视整理/等待整理"])
        self.assertEqual(saved["existing_dir"], "/影视整理/存在目录")
        self.assertEqual(saved["redundant_dir"], "/影视整理/冗余目录")

    def test_activity_log_is_mirrored_to_console(self) -> None:
        with self.assertLogs("strmbank.activity", level="INFO") as captured:
            self.service.add_log(
                "控制台日志检查", "warning", "test", "detail-check"
            )
        self.assertTrue(
            any(
                "控制台日志检查" in line and "detail-check" in line
                for line in captured.output
            )
        )

    def test_organizer_yaml_files_saved_in_config_dir(self) -> None:
        config_dir = self.config.config_dir
        category_file = config_dir / "category.yaml"
        wash_file = config_dir / "wash.yaml"
        data = self.service.get_organizer()
        self.assertTrue(category_file.is_file())
        self.assertTrue(wash_file.is_file())
        self.assertIn("/电影/动画电影:", category_file.read_text(encoding="utf-8"))
        self.assertIn("小姐姐洗版策略:", wash_file.read_text(encoding="utf-8"))
        updated = self.service.update_organizer(
            {
                "category": {
                    "yaml": "movie:\n  /电影/测试分类:\n    genre_ids: '16'\n"
                },
                "wash": {
                    "yaml": "测试洗版:\n  mode: skip\n  old_version_target: existing\n"
                },
            }
        )
        self.assertIn("测试分类", category_file.read_text(encoding="utf-8"))
        self.assertIn("mode: skip", wash_file.read_text(encoding="utf-8"))
        self.assertIsInstance(updated["config"], dict)
        category_file.write_text(
            "movie:\n  /电影/文件直改:\n    genre_ids: '99'\n",
            encoding="utf-8",
        )
        self.assertEqual(
            self.service.get_organizer()["config"]["category"]["yaml"],
            "movie:\n  /电影/文件直改:\n    genre_ids: '99'\n",
        )

    def test_metatube_connection_uses_saved_proxy(self) -> None:
        with (
            patch.object(
                self.service, "p115_cookies", return_value=""
            ),
            patch(
                "app.service.organizer.test_metatube",
                return_value={"ok": True, "message": "MetaTube 连接成功"},
            ) as test,
        ):
            result = self.service.test_metatube_connection(
                {
                    "metatube_server": "http://metatube.local:8080/v1",
                    "metatube_token": "token-1",
                }
            )
        self.assertTrue(result["ok"])
        test.assert_called_once_with(
            "http://metatube.local:8080", "token-1", ""
        )
        saved = self.service.get_settings()
        self.assertTrue(saved["metatube_enabled"])
        self.assertEqual(saved["metatube_server"], "http://metatube.local:8080")
        self.assertEqual(saved["metatube_token"], "token-1")

    def test_update_organizer_and_dry_run(self) -> None:
        source = Path(self._tmp.name) / "source"
        target = Path(self._tmp.name) / "target"
        existing = Path(self._tmp.name) / "existing"
        redundant = Path(self._tmp.name) / "redundant"
        source.mkdir()
        (source / "示例电影.2021.1080p.WEB-DL.mkv").write_bytes(b"x" * 20)
        saved = self.service.update_organizer(
            {
                "directories": {
                    "storage": "local",
                    "source_dirs": str(source),
                    "target_dir": str(target),
                    "existing_dir": str(existing),
                    "redundant_dir": str(redundant),
                }
            }
        )
        self.assertEqual(saved["config"]["directories"]["target_dir"], str(target))
        result = self.service.run_organizer(dry_run=True)
        self.assertTrue(result["last_run"]["dry_run"])
        self.assertEqual(result["last_run"]["moved"], 1)
        self.assertTrue((source / "示例电影.2021.1080p.WEB-DL.mkv").exists())
        self.assertIsNotNone(self.service.get_organizer()["last_run"])

    def test_test_organizer_ai_uses_current_values(self) -> None:
        with patch(
            "app.service.organizer.test_ai", return_value={"ok": True}
        ) as test_ai:
            result = self.service.test_organizer_ai(
                {
                    "api_url": "http://127.0.0.1:11434/v1",
                    "model": "qwen",
                    "api_key": "",
                }
            )
        self.assertTrue(result["ok"])
        test_ai.assert_called_once()
        self.assertEqual(test_ai.call_args.args[0]["model"], "qwen")

    def test_activity_logs_store_and_clear(self) -> None:
        self.service.add_log("整理已完成", "success", "organizer", "详情")
        data = self.service.get_logs(10)
        self.assertEqual(data["logs"][0]["message"], "整理已完成")
        self.assertEqual(data["logs"][0]["source"], "organizer")
        self.assertGreaterEqual(data["total"], 1)
        self.service.clear_logs()
        self.assertEqual(self.service.get_logs(10)["total"], 0)

    def test_cloud_organizer_uses_full_sync_library(self) -> None:
        with self.service.db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO media_sync_config "
                "(id, source_path, output_dir, extensions, image_extensions, "
                "data_extensions, cron_expression, updated_at) "
                "VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "/我的影视库",
                    "/media",
                    ".mkv",
                    ".jpg",
                    ".nfo",
                    "",
                    "2026-01-01T00:00:00Z",
                ),
            )
        self.service.update_organizer(
            {
                "directories": {
                    "storage": "p115",
                    "source_dirs": ["/等待整理"],
                    "existing_dir": "/已存在",
                    "redundant_dir": "/冗余",
                }
            }
        )
        fake_run = {
            "storage": "p115",
            "dry_run": True,
            "scanned": 0,
            "moved": 0,
            "replaced": 0,
            "kept_existing": 0,
            "coexisting": 0,
            "unrecognized": 0,
            "failed": 0,
            "strm_created": 0,
            "strm_updated": 0,
            "strm_failed": 0,
            "items": [],
        }
        with (
            patch.object(self.service, "p115_cookies", return_value="cookie"),
            patch(
                "app.service.organizer.run_p115_organizer",
                return_value=fake_run,
            ) as run_cloud,
        ):
            result = self.service.run_organizer(dry_run=True)
        self.assertEqual(result["last_run"]["storage"], "p115")
        self.assertEqual(
            run_cloud.call_args.kwargs["library_root"], "/我的影视库"
        )
        self.assertEqual(run_cloud.call_args.kwargs["cookies"], "cookie")


    def test_subscription_add_deduplicates_and_removes(self) -> None:
        self.assertEqual(self.service.get_subscriptions()["total"], 0)
        payload = {
            "tmdb_id": "1713529",
            "media_type": "movie",
            "title": "想你了",
            "original_title": "想你了",
            "year": "2026",
            "overview": "测试简介",
            "poster_url": "https://image.tmdb.org/t/p/w342/test.jpg",
        }
        added = self.service.add_subscription(payload)
        self.assertEqual(added["total"], 1)
        self.assertFalse(added["already_subscribed"])
        self.assertEqual(added["items"][0]["title"], "想你了")
        again = self.service.add_subscription(payload)
        self.assertTrue(again["already_subscribed"])
        self.assertEqual(again["total"], 1)
        completed = self.service.set_subscription_completed(
            {"id": "movie-1713529", "completed": True}
        )
        self.assertTrue(completed["items"][0]["completed"])
        self.assertTrue(completed["items"][0]["completed_at"])
        resumed = self.service.set_subscription_completed(
            {"id": "movie-1713529", "completed": False}
        )
        self.assertFalse(resumed["items"][0]["completed"])
        self.assertEqual(resumed["items"][0]["completed_at"], "")
        removed = self.service.remove_subscription({"id": "movie-1713529"})
        self.assertEqual(removed["total"], 0)

    def test_adult_subscription_adds_metadata_and_deduplicates(self) -> None:
        with patch.object(
            organizer,
            "_metatube_lookup",
            return_value={
                "title": "测试小姐姐标题",
                "year": 2025,
                "release_date": "2025-01-02",
                "actress": "测试女优",
                "studio": "测试片商",
                "series": "测试系列",
                "genres": ["剧情"],
                "poster_url": "https://image.example/cover.jpg",
            },
        ) as lookup:
            added = self.service.add_adult_subscription({"code": "ssis-123"})
        self.assertEqual(added["total"], 1)
        self.assertFalse(added["already_subscribed"])
        self.assertTrue(added["metadata_found"])
        item = added["items"][0]
        self.assertEqual(item["id"], "adult-ssis-123")
        self.assertEqual(item["media_type"], "adult")
        self.assertEqual(item["code"], "SSIS-123")
        self.assertEqual(item["title"], "SSIS-123")
        self.assertEqual(item["original_title"], "测试小姐姐标题")
        self.assertEqual(item["actress"], "测试女优")
        self.assertEqual(item["studio"], "测试片商")
        self.assertEqual(item["poster_url"], "https://image.example/cover.jpg")
        self.assertEqual(lookup.call_args.args[0]["code"], "SSIS-123")
        again = self.service.add_adult_subscription({"code": "SSIS 123"})
        self.assertTrue(again["already_subscribed"])
        self.assertEqual(again["total"], 1)
        with self.assertRaises(ServiceError):
            self.service.add_adult_subscription({"code": "???"})

    def test_subscription_detail_queries_enabled_sources(self) -> None:
        self.service.add_subscription(
            {
                "tmdb_id": "1713529",
                "media_type": "movie",
                "title": "测试电影",
                "year": "2026",
            }
        )
        self.service.update_subscription_settings(
            {
                "providers": {
                    "盘搜": {"enabled": True, "base_url": "https://pansou.example"},
                    "观影": {"enabled": True, "base_url": "https://gy.example"},
                }
            }
        )

        def fake_search(name, provider, query, browser_ready=False, **kwargs):
            if name == "盘搜":
                return {
                    "status": "ok",
                    "message": "找到 1 条盘搜资源",
                    "items": [
                        {
                            "title": query + " 4K",
                            "url": "magnet:?xt=urn:btih:demo",
                            "type": "magnet",
                            "source": name,
                        }
                    ],
                }
            if name == "观影":
                return {"status": "empty", "message": "观影没有找到匹配资源", "items": []}
            return {"status": "unavailable", "message": "待接入", "items": []}

        with patch("app.service.search_source", side_effect=fake_search):
            detail = self.service.get_subscription_detail({"id": "movie-1713529"})
        self.assertEqual(detail["total"], 1)
        sources = {item["name"]: item for item in detail["sources"]}
        self.assertEqual(sources["盘搜"]["status"], "ok")
        self.assertEqual(sources["观影"]["status"], "empty")
        self.assertEqual(sources["RE0"]["status"], "disabled")

    def test_subscription_detail_works_without_subscription(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "盘搜": {"enabled": True, "base_url": "https://pansou.example"},
                }
            }
        )
        with patch(
            "app.service.search_source",
            return_value={
                "status": "ok",
                "message": "找到 1 条盘搜资源",
                "items": [{"title": "埃什夫·泰克 4K", "url": "magnet:?xt=urn:btih:demo", "type": "magnet", "source": "盘搜"}],
            },
        ):
            detail = self.service.get_subscription_detail(
                {
                    "id": "tv-337372",
                    "title": "埃什夫·泰克",
                    "media_type": "tv",
                    "tmdb_id": "337372",
                    "year": "2026",
                    "overview": "测试简介",
                }
            )
        self.assertEqual(detail["subscription"]["title"], "埃什夫·泰克")
        self.assertFalse(detail["subscription"]["subscribed"])
        self.assertEqual(detail["total"], 1)
        sources = {item["name"]: item for item in detail["sources"]}
        self.assertEqual(sources["盘搜"]["status"], "ok")

    def test_subscription_detail_passes_project_proxy_to_tg(self) -> None:
        self.service.update_settings({"project_proxy": "http://127.0.0.1:7890"})
        self.service.update_subscription_settings(
            {"providers": {"TG 频道": {"enabled": True, "channels": "@demo"}}}
        )
        with patch(
            "app.service.search_source",
            return_value={"status": "empty", "message": "没有资源", "items": []},
        ) as search:
            self.service.get_subscription_detail(
                {
                    "id": "movie-1",
                    "title": "测试电影",
                    "media_type": "movie",
                    "tmdb_id": "1",
                }
            )
        search.assert_called_once()
        self.assertEqual(search.call_args.kwargs.get("proxy"), "http://127.0.0.1:7890")

    def test_scraper_config_persists_and_auto_starts_after_sync(self) -> None:
        initial = self.service.get_scraper()
        self.assertFalse(initial["enabled"])
        self.assertTrue(initial["options"]["write_nfo"])
        updated = self.service.update_scraper_config(
            {
                "enabled": True,
                "options": {
                    "write_nfo": False,
                    "download_images": True,
                    "overwrite": False,
                },
            }
        )
        self.assertTrue(updated["enabled"])
        self.assertEqual(
            updated["options"],
            {
                "overwrite": False,
                "download_images": True,
                "write_nfo": False,
                "upload_to_115": False,
                "upload_target": "",
            },
        )
        self.assertFalse(self.service.get_scraper()["options"]["write_nfo"])
        with (
            patch.object(self.service, "get_settings", return_value={"tmdb_api_key": "key"}),
            patch.object(self.service, "start_scrape") as start,
        ):
            self.service._maybe_start_scraper_after_sync()
        start.assert_called_once()
        self.assertNotIn("limit", start.call_args.args[0])
        self.assertFalse(start.call_args.args[0]["write_nfo"])
        self.service.update_scraper_config({"enabled": False})
        with patch.object(self.service, "start_scrape") as start_again:
            self.service._maybe_start_scraper_after_sync()
        start_again.assert_not_called()

    def test_strm_completion_notifies_emby_before_scraper(self) -> None:
        events = []
        with (
            patch.object(
                self.service,
                "get_settings",
                return_value={"emby_url": "http://emby.local:8096", "emby_api_key": "key"},
            ),
            patch(
                "app.service.emby.refresh_libraries",
                side_effect=lambda *args, **kwargs: events.append("emby"),
            ),
            patch.object(
                self.service,
                "_maybe_start_scraper_after_sync",
                side_effect=lambda: events.append("scraper"),
            ),
        ):
            self.assertTrue(self.service._notify_emby_after_strm())
        self.assertEqual(events, ["emby"])

    def test_subscription_tmdb_search_normalizes_results(self) -> None:
        class FakeSettings(dict):
            def get(self, key, default=None):
                if key == "tmdb_api_key":
                    return "key"
                return super().get(key, default)

        fake_response = {
            "results": [
                {
                    "id": 1713529,
                    "title": "想你了",
                    "original_title": "想你了",
                    "release_date": "2026-07-17",
                    "overview": "国产电影",
                    "poster_path": "/poster.jpg",
                }
            ]
        }
        with (
            patch.object(
                self.service,
                "get_settings",
                return_value=FakeSettings(
                    tmdb_image_url="https://image.tmdb.org",
                    tmdb_language="zh-CN",
                ),
            ),
            patch.object(
                organizer, "_tmdb_request", return_value=fake_response
            ) as request,
        ):
            result = self.service._tmdb_subscription_search(
                {"query": "想你了", "media_type": "movie"}
            )
        self.assertEqual(result["results"][0]["tmdb_id"], "1713529")
        self.assertEqual(result["results"][0]["year"], "2026")
        self.assertEqual(
            result["results"][0]["poster_url"],
            "https://image.tmdb.org/t/p/w342/poster.jpg",
        )
        self.assertEqual(request.call_args.args[0], "/search/movie")

    def test_aliyun_transfer_config_preserves_saved_token(self) -> None:
        initial = self.service.get_aliyun_config()
        self.assertFalse(initial["configured"])
        saved = self.service.update_aliyun_config(
            {
                "enabled": True,
                "refresh_token": "secret-token",
                "default_folder": "/影视资源",
                "target_path": "/影视整理/等待整理",
                "auto_transfer": True,
            }
        )
        self.assertTrue(saved["configured"])
        self.assertTrue(saved["config"]["refresh_token_set"])
        self.assertNotIn("secret-token", json.dumps(saved, ensure_ascii=False))
        updated = self.service.update_aliyun_config(
            {"enabled": False, "default_folder": "/新目录"}
        )
        self.assertTrue(updated["config"]["refresh_token_set"])
        self.assertEqual(updated["config"]["default_folder"], "/新目录")
        cleared = self.service.update_aliyun_config({"clear_refresh_token": True})
        self.assertFalse(cleared["config"]["refresh_token_set"])

    def test_subscription_trending_returns_backdrops_and_target(self) -> None:
        class FakeSettings(dict):
            def get(self, key, default=None):
                if key == "tmdb_api_key":
                    return "key"
                return super().get(key, default)

        fake_response = {
            "results": [
                {
                    "id": 1001,
                    "media_type": "movie",
                    "title": "趋势电影",
                    "release_date": "2026-01-02",
                    "vote_average": 8.26,
                    "poster_path": "/p.jpg",
                    "backdrop_path": "/b.jpg",
                    "overview": "趋势简介",
                },
                {
                    "id": 1002,
                    "media_type": "tv",
                    "name": "趋势剧集",
                    "first_air_date": "2026-02-03",
                    "vote_average": 7.5,
                    "poster_path": "/tp.jpg",
                    "backdrop_path": "/tb.jpg",
                },
                {"id": 1003, "media_type": "person", "name": "人物"},
            ]
        }
        with (
            patch.object(
                self.service,
                "get_settings",
                return_value=FakeSettings(
                    tmdb_image_url="https://image.tmdb.org",
                    tmdb_language="zh-CN",
                ),
            ),
            patch.object(
                self.service,
                "get_aliyun_config",
                return_value={"config": {"target_path": "/自定义/等待整理"}},
            ),
            patch.object(
                organizer, "_tmdb_request", return_value=fake_response
            ) as request,
        ):
            result = self.service.get_subscription_trending()
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["target_path"], "/自定义/等待整理")
        self.assertEqual(
            result["items"][0]["backdrop_url"],
            "https://image.tmdb.org/t/p/w780/b.jpg",
        )
        self.assertEqual(result["items"][0]["rating"], 8.3)
        self.assertEqual(request.call_args.args[0], "/trending/all/week")

    def test_aliyun_qr_login_saves_refresh_token(self) -> None:
        generate_payload = {
            "text": "https://openapi.alipan.com/oauth/qrcode/test-sid",
            "sid": "test-sid",
        }
        with patch.object(
            self.service,
            "_aliyun_qr_request",
            side_effect=[
                json.dumps(generate_payload).encode("utf-8"),
                b"\xff\xd8\xff\xd9",
            ],
        ):
            qr = self.service.start_aliyun_qr_login()
        self.assertEqual(qr["status"], "waiting")
        self.assertEqual(len(qr["session_id"]), 32)
        self.assertIn("data:image/jpeg;base64", qr["qr_image"])

        with patch.object(
            self.service,
            "_aliyun_qr_request",
            return_value=json.dumps({"status": "WaitLogin"}).encode("utf-8"),
        ):
            waiting = self.service.poll_aliyun_qr_login(qr["session_id"])
        self.assertEqual(waiting["status"], "waiting")

        with (
            patch.object(
                self.service,
                "_aliyun_qr_request",
                return_value=json.dumps(
                    {"status": "LoginSuccess", "authCode": "auth-code"}
                ).encode("utf-8"),
            ),
            patch.object(
                self.service,
                "_aliyun_exchange_auth_code",
                return_value={"refresh_token": "qr-refresh-token"},
            ) as exchange,
        ):
            polled = self.service.poll_aliyun_qr_login(qr["session_id"])
        exchange.assert_called_once()
        self.assertEqual(exchange.call_args.args[1], "test-sid")
        self.assertEqual(polled["status"], "logged_in")
        self.assertTrue(polled["config"]["config"]["refresh_token_set"])

    def test_aliyun_qr_exchange_uses_qr_sid_as_code(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"access_token":"a","refresh_token":"r"}'

            def geturl(self):
                return "https://api.oplist.org/alicloud/callback"

        class FakeOpener:
            def __init__(self):
                self.url = ""

            def open(self, request, timeout=15):
                self.url = request.full_url
                return FakeResponse()

        opener = FakeOpener()
        session = {
            "data": {"base": "https://api.oplist.org", "sid": "test-sid"},
            "jar": None,
        }
        with patch(
            "app.service.urllib.request.build_opener", return_value=opener
        ):
            result = self.service._aliyun_exchange_auth_code(
                session, "test-sid"
            )
        self.assertEqual(result["refresh_token"], "r")
        self.assertIn("code=test-sid", opener.url)

    def test_aliyun_account_requires_login(self) -> None:
        result = self.service.get_aliyun_account()
        self.assertFalse(result["logged_in"])
        self.assertIsNone(result["account"])

    def test_aliyun_account_returns_profile_and_capacity(self) -> None:
        self.service.update_aliyun_config({"refresh_token": "refresh-token"})
        profile = {
            "user_id": "user-1",
            "nick_name": "测试账号",
            "user_name": "fallback-name",
            "avatar": "https://example.com/avatar.png",
        }
        capacity = {
            "personal_space_info": {
                "used_size": 100,
                "total_size": 400,
            },
        }
        with (
            patch.object(
                self.service,
                "_aliyun_access_context",
                return_value=("access-token", "drive-id"),
            ),
            patch.object(
                self.service,
                "_aliyun_api_json",
                side_effect=[profile, capacity],
            ) as request,
        ):
            result = self.service.get_aliyun_account()
        self.assertTrue(result["logged_in"])
        account = result["account"]
        self.assertEqual(account["nick_name"], "测试账号")
        self.assertEqual(account["user_id"], "user-1")
        self.assertEqual(account["avatar"], "https://example.com/avatar.png")
        self.assertEqual(account["capacity"]["total"], 400)
        self.assertEqual(account["capacity"]["used"], 100)
        self.assertEqual(account["capacity"]["remaining"], 300)
        self.assertEqual(account["capacity"]["used_percent"], 25.0)
        self.assertEqual(
            [call.args[1] for call in request.call_args_list],
            [
                "/adrive/v1.0/user/getDriveInfo",
                "/adrive/v1.0/user/getSpaceInfo",
            ],
        )

    def test_aliyun_account_handles_expired_credentials(self) -> None:
        self.service.update_aliyun_config({"refresh_token": "refresh-token"})
        with patch.object(
            self.service,
            "_aliyun_access_context",
            side_effect=ServiceError(
                "读取阿里云盘登录状态失败：expired", 502, "aliyun_token_failed"
            ),
        ):
            result = self.service.get_aliyun_account()
        self.assertFalse(result["logged_in"])
        self.assertIsNone(result["account"])
        self.assertIn("expired", result["message"])

    def test_aliyun_account_handles_profile_failure(self) -> None:
        self.service.update_aliyun_config({"refresh_token": "refresh-token"})
        with (
            patch.object(
                self.service,
                "_aliyun_access_context",
                return_value=("access-token", "drive-id"),
            ),
            patch.object(
                self.service,
                "_aliyun_api_json",
                side_effect=[
                    ServiceError(
                        "读取阿里云盘账号资料失败：HTTP 500",
                        502,
                        "aliyun_account_failed",
                    ),
                    ServiceError(
                        "读取阿里云盘账号资料失败：HTTP 500",
                        502,
                        "aliyun_account_failed",
                    ),
                ],
            ),
        ):
            result = self.service.get_aliyun_account()
        self.assertFalse(result["logged_in"])
        self.assertIsNone(result["account"])
        self.assertIn("HTTP 500", result["message"])

    def test_aliyun_account_handles_capacity_failure(self) -> None:
        self.service.update_aliyun_config({"refresh_token": "refresh-token"})
        profile = {"nick_name": "测试账号", "user_id": "user-1"}
        with (
            patch.object(
                self.service,
                "_aliyun_access_context",
                return_value=("access-token", "drive-id"),
            ),
            patch.object(
                self.service,
                "_aliyun_api_json",
                side_effect=[
                    profile,
                    ServiceError(
                        "读取阿里云盘容量失败：HTTP 500", 502, "aliyun_account_failed"
                    ),
                    ServiceError(
                        "读取阿里云盘容量失败：HTTP 500", 502, "aliyun_account_failed"
                    ),
                ],
            ),
        ):
            result = self.service.get_aliyun_account()
        self.assertTrue(result["logged_in"])
        self.assertEqual(result["account"]["nick_name"], "测试账号")
        self.assertIsNone(result["account"]["capacity"])
        self.assertIn("容量", result["message"])

    def test_aliyun_api_json_falls_back_on_unexpected_payload(self) -> None:
        class FakeResponse:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self.body

        with patch(
            "app.service.urllib.request.urlopen",
            side_effect=[
                FakeResponse(b'{"message":"misconfigured"}'),
                FakeResponse(b'{"user_id":"u","nick_name":"n"}'),
            ],
        ) as urlopen:
            result = self.service._aliyun_api_json(
                "access-token",
                "/v2/user/get",
                required=("user_id", "nick_name"),
            )
        self.assertEqual(result["user_id"], "u")
        self.assertEqual(urlopen.call_count, 2)
        urls = [call.args[0].full_url for call in urlopen.call_args_list]
        self.assertTrue(urls[0].startswith("https://openapi.alipan.com"))
        self.assertTrue(urls[1].startswith("https://openapi.aliyundrive.com"))

    def test_incremental_organizer_skips_during_shutdown(self) -> None:
        self.service.stop_event.set()
        with (
            patch.object(
                self.service,
                "_load_organizer_config_files",
                return_value={
                    "directories": {"source_dirs": ["/影视整理/等待整理"]}
                },
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "run_organizer") as run,
        ):
            self.service._organize_after_incremental_sync()
        run.assert_not_called()

    def test_aliyun_refresh_prefers_auth_endpoint(self) -> None:
        self.service.update_aliyun_config({"refresh_token": "refresh-token"})

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    {
                        "access_token": "access-token",
                        "default_drive_id": "drive-id",
                        "refresh_token": "refresh-token",
                    }
                ).encode("utf-8")

        with patch(
            "app.service.urllib.request.urlopen",
            return_value=FakeResponse(),
        ) as urlopen:
            token, drive_id = self.service._aliyun_access_context()
        self.assertEqual(token, "access-token")
        self.assertEqual(drive_id, "drive-id")
        self.assertTrue(
            urlopen.call_args.args[0].full_url.startswith(
                "https://auth.alipan.com"
            )
        )

    def test_aliyun_refresh_does_not_fall_back_to_oplist(self) -> None:
        self.service.update_aliyun_config({"refresh_token": "refresh-token"})
        calls = []

        def fake_urlopen(request, timeout=15):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(
                request.full_url,
                400,
                "Bad Request",
                {},
                io.BytesIO(b'{"message":"invalid refresh token"}'),
            )

        with patch(
            "app.service.urllib.request.urlopen", side_effect=fake_urlopen
        ):
            with self.assertRaises(ServiceError):
                self.service._aliyun_access_context()
        self.assertTrue(calls)
        self.assertTrue(all("/v2/account/token" in url for url in calls))
        self.assertFalse(any("oplist" in url or "renewapi" in url for url in calls))


class FakeP115OrganizerBackend:
    def __init__(self, roots: list[str], files: list[dict]):
        self.dirs = set(roots)
        self.files = {
            item["id"]: {
                "id": item["id"],
                "name": item["name"],
                "path": item["path"],
                "size": item.get("size", 0),
                "pickcode": item.get("pickcode", ""),
                "sha1": item.get("sha1", ""),
            }
            for item in files
        }
        self.calls = []

    def list_files(self, root_path: str) -> list[dict]:
        root = organizer.normalize_source_path(root_path)
        if root not in self.dirs:
            raise organizer.OrganizerError(f"115 目录不存在：{root}")
        entries = []
        prefix = root.rstrip("/") + "/"
        for item in self.files.values():
            if not item["path"].startswith(prefix):
                continue
            rel_path = item["path"][len(prefix) :]
            entries.append(
                {
                    **item,
                    "rel_path": rel_path,
                }
            )
        return sorted(entries, key=lambda item: item["rel_path"])

    def move_file(self, entry: dict, target_dir: str, new_name: str | None = None) -> None:
        target = organizer.normalize_source_path(target_dir)
        current = target
        while current and current != "/":
            self.dirs.add(current)
            current = posixpath.dirname(current)
        record = self.files[entry["id"]]
        if new_name:
            record["name"] = new_name
        record["path"] = posixpath.join(target, record["name"])
        self.calls.append((entry["id"], target, new_name))


class P115OrganizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-cloud-organizer-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cloud_organize_and_duplicate_placement(self) -> None:
        backend = FakeP115OrganizerBackend(
            ["/waiting", "/library", "/existing", "/redundant"],
            [
                {
                    "id": "1",
                    "name": "新电影.2024.1080p.BluRay.mkv",
                    "path": "/waiting/新电影.2024.1080p.BluRay.mkv",
                    "pickcode": "newpick",
                    "size": 100,
                },
                {
                    "id": "2",
                    "name": "新电影.2024.1080p.BluRay.srt",
                    "path": "/waiting/新电影.2024.1080p.BluRay.srt",
                },
                {
                    "id": "3",
                    "name": "旧电影.2020.1080p.WEB-DL.mkv",
                    "path": "/waiting/旧电影.2020.1080p.WEB-DL.mkv",
                    "pickcode": "oldnew",
                    "size": 100,
                },
                {
                    "id": "4",
                    "name": "S01E01.mkv",
                    "path": "/waiting/S01E01.mkv",
                    "pickcode": "unknown",
                },
                {
                    "id": "5",
                    "name": "广告.url",
                    "path": "/waiting/广告.url",
                },
                {
                    "id": "10",
                    "name": "旧电影 (2020) 1080p WEB-DL.mkv",
                    "path": "/library/电影/未分类/旧电影 (2020)/旧电影 (2020) 1080p WEB-DL.mkv",
                    "pickcode": "oldlib",
                    "size": 200,
                },
            ],
        )
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["category"]["yaml"] = "movie:\n  未分类:\ntv:\n  未分类:\n"
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
                "strm_enabled": True,
                "strm_output_dir": str(self.root / "strm"),
            }
        )
        config["wash"]["yaml"] = "默认洗版:\n  mode: skip\n  old_version_target: existing\n"
        result = organizer.run_p115_organizer(
            config,
            settings={
                "gateway_public_url": "http://gw.example.com",
                "strm_format": "pick_code_name",
                "strm_keep_ext": "true",
                "tmdb_api_key": "",
            },
            cookies="fake-cookie",
            library_root="/library",
            dry_run=False,
            backend=backend,
        )
        self.assertEqual(result["storage"], "p115")
        self.assertEqual(result["scanned"], 3)
        self.assertEqual(result["moved"], 1)
        self.assertEqual(result["kept_existing"], 1)
        self.assertEqual(result["unrecognized"], 2)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(
            backend.files["1"]["path"],
            "/library/电影/未分类/新电影.2024/新电影.2024.BluRay.1080p.mkv",
        )
        self.assertEqual(
            backend.files["2"]["path"],
            "/library/电影/未分类/新电影.2024/新电影.2024.BluRay.1080p.srt",
        )
        self.assertEqual(
            backend.files["3"]["path"],
            "/existing/电影/未分类/旧电影.2020/旧电影.2020.WEB-DL.1080p.mkv",
        )
        self.assertEqual(
            backend.files["10"]["path"],
            "/library/电影/未分类/旧电影 (2020)/旧电影 (2020) 1080p WEB-DL.mkv",
        )
        self.assertEqual(backend.files["4"]["path"], "/redundant/S01E01.mkv")
        self.assertEqual(backend.files["5"]["path"], "/redundant/广告.url")

    def test_cloud_sha1_duplicate_uses_current_library(self) -> None:
        backend = FakeP115OrganizerBackend(
            ["/waiting", "/library", "/existing", "/redundant"],
            [
                {
                    "id": "1",
                    "name": "完全不认识的名称.mkv",
                    "path": "/waiting/完全不认识的名称.mkv",
                    "pickcode": "newpick",
                    "size": 100,
                    "sha1": "ABCDEF123456",
                },
                {
                    "id": "2",
                    "name": "已有电影 (2024) 1080p.mkv",
                    "path": "/library/电影/未分类/已有电影 (2024)/已有电影 (2024) 1080p.mkv",
                    "pickcode": "libpick",
                    "size": 100,
                    "sha1": "abcdef123456",
                },
            ],
        )
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["category"]["yaml"] = "movie:\n  未分类:\ntv:\n  未分类:\n"
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
                "strm_enabled": False,
            }
        )
        result = organizer.run_p115_organizer(
            config,
            settings={"tmdb_api_key": ""},
            cookies="fake-cookie",
            library_root="/library",
            dry_run=False,
            backend=backend,
        )
        self.assertEqual(result["existing_sha1"], 1)
        self.assertEqual(result["moved"], 0)
        self.assertEqual(result["unrecognized"], 0)
        self.assertEqual(
            backend.files["1"]["path"],
            "/existing/完全不认识的名称.mkv",
        )
        self.assertEqual(result["items"][0]["action"], "existing")

    def test_cloud_stale_sync_record_does_not_block_organizing(self) -> None:
        backend = FakeP115OrganizerBackend(
            ["/waiting", "/library", "/existing", "/redundant"],
            [
                {
                    "id": "1",
                    "name": "新电影.2024.1080p.BluRay.mkv",
                    "path": "/waiting/新电影.2024.1080p.BluRay.mkv",
                    "pickcode": "newpick",
                    "size": 100,
                    "sha1": "abcdef123456",
                },
            ],
        )
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["category"]["yaml"] = "movie:\n  未分类:\ntv:\n  未分类:\n"
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
                "strm_enabled": False,
            }
        )
        result = organizer.run_p115_organizer(
            config,
            settings={"tmdb_api_key": ""},
            cookies="fake-cookie",
            library_root="/library",
            dry_run=False,
            backend=backend,
        )
        # 媒体库当前没有这个 SHA1 的文件（同步记录里即使有旧记录也不算数）
        self.assertEqual(result["existing_sha1"], 0)
        self.assertEqual(result["moved"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertTrue(
            backend.files["1"]["path"].startswith(
                "/library/电影/未分类/新电影.2024/"
            )
        )

    def test_cloud_tv_sync_record_duplicate_moves_to_existing(self) -> None:
        backend = FakeP115OrganizerBackend(
            ["/waiting", "/library", "/existing", "/redundant"],
            [
                {
                    "id": "1",
                    "name": "某剧.S01E01.1080p.WEB-DL.mkv",
                    "path": "/waiting/某剧.S01E01.1080p.WEB-DL.mkv",
                    "pickcode": "newep",
                    "size": 100,
                },
                {
                    "id": "2",
                    "name": "某剧.S01E01.1080p.WEB-DL.mkv",
                    "path": "/library/电视剧/未分类/某剧/Season 1/某剧.S01E01.1080p.WEB-DL.mkv",
                    "pickcode": "libep",
                    "size": 100,
                },
            ],
        )
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["category"]["yaml"] = "movie:\n  未分类:\ntv:\n  未分类:\n"
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
                "strm_enabled": False,
            }
        )
        result = organizer.run_p115_organizer(
            config,
            settings={"tmdb_api_key": ""},
            cookies="fake-cookie",
            library_root="/library",
            dry_run=False,
            backend=backend,
            synced_output_rels={
                "电视剧/未分类/某剧/Season 1/某剧.S01E01.1080p.WEB-DL.mkv"
            },
        )
        self.assertEqual(result["existing_synced"], 1)
        self.assertEqual(result["moved"], 0)
        self.assertEqual(
            backend.files["1"]["path"],
            "/existing/某剧.S01E01.1080p.WEB-DL.mkv",
        )

    def test_cloud_moves_leftover_folders_to_redundant(self) -> None:
        class LeftoverBackend(FakeP115OrganizerBackend):
            def __init__(self):
                super().__init__(
                    ["/waiting", "/library", "/existing", "/redundant"], []
                )
                self.dir_moves = []

            def list_tree(self, root_path):
                if str(root_path).rstrip("/") == "/waiting":
                    return [
                        {
                            "id": "d1",
                            "name": "残留电影目录",
                            "rel_path": "残留电影目录",
                            "path": "/waiting/残留电影目录",
                            "is_dir": True,
                        }
                    ]
                return []

            def move_file(self, entry, target_dir, new_name=None):
                self.dir_moves.append((entry["id"], target_dir, new_name))

        backend = LeftoverBackend()
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["category"]["yaml"] = "movie:\n  未分类:\n"
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
                "strm_enabled": False,
            }
        )
        result = organizer.run_p115_organizer(
            config,
            settings={"tmdb_api_key": ""},
            cookies="fake-cookie",
            library_root="/library",
            dry_run=False,
            backend=backend,
        )
        self.assertEqual(result["redundant_leftovers"], 1)
        self.assertEqual(backend.dir_moves, [("d1", "/redundant", "残留电影目录")])

    def test_cloud_replace_moves_old_version_to_existing_dir(self) -> None:
        backend = FakeP115OrganizerBackend(
            ["/waiting", "/library", "/existing", "/redundant"],
            [
                {
                    "id": "1",
                    "name": "测试电影.2020.2160p.BluRay.mkv",
                    "path": "/waiting/测试电影.2020.2160p.BluRay.mkv",
                    "pickcode": "better",
                    "size": 300,
                },
                {
                    "id": "10",
                    "name": "测试电影 (2020) 1080p BluRay.mkv",
                    "path": "/library/电影/未分类/测试电影 (2020)/测试电影 (2020) 1080p BluRay.mkv",
                    "pickcode": "older",
                    "size": 100,
                },
            ],
        )
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["category"]["yaml"] = "movie:\n  未分类:\ntv:\n  未分类:\n"
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
                "strm_enabled": True,
                "strm_output_dir": str(self.root / "strm"),
            }
        )
        config["wash"].update({"mode": "better", "prefer_resolution": "max"})
        result = organizer.run_p115_organizer(
            config,
            settings={
                "gateway_public_url": "http://gw.example.com",
                "strm_format": "pick_code_name",
                "strm_keep_ext": "true",
                "tmdb_api_key": "",
            },
            cookies="fake-cookie",
            library_root="/library",
            dry_run=False,
            backend=backend,
        )
        self.assertEqual(result["replaced"], 1)
        self.assertEqual(
            backend.files["1"]["path"],
            "/library/电影/未分类/测试电影.2020/测试电影.2020.BluRay.2160p.mkv",
        )
        self.assertEqual(
            backend.files["10"]["path"],
            "/existing/电影/未分类/测试电影 (2020)/测试电影 (2020) 1080p BluRay.mkv",
        )

    def test_cloud_movie_category_creates_movie_and_animation_dirs(self) -> None:
        backend = FakeP115OrganizerBackend(
            ["/waiting", "/爱优腾芒", "/existing", "/redundant"],
            [
                {
                    "id": "1",
                    "name": "新电影.2024.1080p.BluRay.mkv",
                    "path": "/waiting/新电影.2024.1080p.BluRay.mkv",
                    "pickcode": "pick",
                    "size": 100,
                }
            ],
        )
        config = organizer.load_organizer_config(None)
        apply_legacy_movie_rename(config)
        config["directories"].update(
            {
                "storage": "p115",
                "source_dirs": ["/waiting"],
                "existing_dir": "/existing",
                "redundant_dir": "/redundant",
            }
        )
        with patch.object(
            organizer,
            "_tmdb_lookup",
            return_value={
                "title": "新电影",
                "year": 2024,
                "media_type": "movie",
                "genres": ["动画"],
                "genre_ids": [16],
                "original_language": "ja",
                "origin_country": [],
                "production_countries": [],
                "tmdb_id": "16",
            },
        ):
            result = organizer.run_p115_organizer(
                config,
                settings={"tmdb_api_key": "key"},
                cookies="fake-cookie",
                library_root="/爱优腾芒",
                dry_run=False,
                backend=backend,
            )
        self.assertEqual(result["moved"], 1)
        self.assertTrue(
            backend.files["1"]["path"].startswith(
                "/爱优腾芒/电影/动画电影/新电影.2024"
            )
        )
        self.assertIn("/爱优腾芒/电影", backend.dirs)
        self.assertIn("/爱优腾芒/电影/动画电影", backend.dirs)

    def test_p115_backend_creates_nested_category_dirs(self) -> None:
        class FakeClient:
            def __init__(self):
                self.next_id = 100
                self.children = {0: {}}
                self.calls = []

            def fs_mkdir(self, part, pid=0):
                child = self.next_id
                self.next_id += 1
                self.children.setdefault(int(pid), {})[part] = child
                self.children.setdefault(child, {})
                self.calls.append((part, int(pid)))
                return {"state": True}

        client = FakeClient()

        def get_id(_client, *, path, ensure_file=False, refresh=False):
            cid = 0
            for part in [item for item in path.split("/") if item]:
                cid = client.children.get(cid, {}).get(part, 0)
                if not cid:
                    return 0
            return cid

        backend = organizer.P115OrganizerBackend(
            client, lambda *args, **kwargs: iter(()), get_id
        )
        cid = backend._cid("/电影/动画电影/新电影.2024", create=True)
        self.assertGreater(cid, 0)
        self.assertEqual(
            [name for name, _pid in client.calls],
            ["电影", "动画电影", "新电影.2024"],
        )

    def test_p115_backend_wrapper_uses_client_operations(self) -> None:
        class FakeClient:
            def __init__(self):
                self.calls = []

            def fs_makedirs(self, path):
                self.calls.append(("makedirs", path))

            def fs_rename(self, payload):
                self.calls.append(("rename", payload))

            def fs_move(self, payload, pid=0):
                self.calls.append(("move", payload, pid))

        client = FakeClient()
        ids = {"/waiting": 10, "/library/电影": 20}

        def get_id(_client, *, path, ensure_file=False, refresh=False):
            return ids.get(path, 0)

        def iter_files(_client, cid, **kwargs):
            yield {
                "id": 1,
                "name": "Movie.mkv",
                "path": "Movie.mkv",
                "is_dir": False,
                "size": 100,
                "pickcode": "pick",
            }

        backend = organizer.P115OrganizerBackend(client, iter_files, get_id)
        entries = backend.list_files("/waiting")
        self.assertEqual(entries[0]["rel_path"], "Movie.mkv")
        backend.move_file(entries[0], "/library/电影", "New.mkv")
        self.assertIn(("rename", ("1", "New.mkv")), client.calls)
        self.assertIn(("move", "1", 20), client.calls)


if __name__ == "__main__":
    unittest.main()
