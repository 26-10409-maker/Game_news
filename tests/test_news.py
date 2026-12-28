import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("fetch_news", ROOT / "scripts" / "fetch_news.py")
news = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(news)

class NewsCollectorTests(unittest.TestCase):
    def test_roblox_story_is_not_misclassified_as_esports(self):
        self.assertNotEqual(news.category("로블록스", "Roblox expands creator platform and AI tools"), "e스포츠")
        self.assertEqual(news.category("로블록스", "Roblox expands creator platform and AI tools"), "플랫폼")

    def test_pubg_competition_is_esports(self):
        self.assertEqual(news.category("배틀그라운드", "2027 PUBG Esports Championship"), "e스포츠")

    def test_pubg_uses_official_news_page_not_empty_steam_feed(self):
        source = news.SOURCES["배틀그라운드"]
        self.assertEqual(source["kind"], "html")
        self.assertEqual(source["domain"], "pubg.com")
        self.assertIn("pubg.com/en/news", source["url"])

    def test_pubg_article_card_parser_reads_image_alt_and_article_link(self):
        parser = news.Links()
        parser.feed('<a href="/en/news/12345"><img alt="PUBG Patch Notes thumbnail"></a>')
        self.assertEqual(parser.items, [("/en/news/12345", "PUBG Patch Notes thumbnail")])

    def test_pubg_collector_returns_official_article(self):
        html = b'<a href="/en/news/12345"><img alt="PUBG Patch Notes thumbnail"></a>'
        translated = (("PUBG 패치 노트", True, "translated"), ("", False, "empty"))
        with patch.object(news, "fetch", return_value=html), patch.object(news, "translate_pair", return_value=translated):
            items = news.collect("배틀그라운드", news.SOURCES["배틀그라운드"], {})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://pubg.com/en/news/12345")
        self.assertEqual(items[0]["category"], "업데이트")

    def test_game_specific_steam_sources_exist(self):
        for game in ("에이펙스 레전드", "카운터 스트라이크 2", "테라리아", "도타 2", "엘든 링", "발더스 게이트 3"):
            self.assertEqual(news.SOURCES[game]["kind"], "steam")
            self.assertIn("appid=", news.SOURCES[game]["url"])

    def test_unconfigured_games_have_official_fallback_page(self):
        for game in ("젤다의 전설", "EA SPORTS FC", "스팀 인기 신작"):
            self.assertIn(game, news.GAME_PAGES)
            self.assertNotIn(game, news.SOURCES)

    def test_translation_fallback_is_korean_for_common_story(self):
        with patch.object(news, "fetch", side_effect=RuntimeError("offline")):
            value, changed, status = news.safe_translate("Join the Snowball Showdown", {})
        self.assertIn("눈덩이 대결", value)
        self.assertEqual(status, "fallback")

    def test_interest_score_is_numeric(self):
        item = {"title": "Major Season Update", "category": "업데이트", "published": ""}
        self.assertGreater(news.attention_score(item), 0)

    def test_html_source_domain_is_checked(self):
        self.assertTrue(news.allowed_host(news.urlparse("https://playvalorant.com/ko-kr/news/"), "playvalorant.com"))
        self.assertFalse(news.allowed_host(news.urlparse("https://example.com/news/"), "playvalorant.com"))

if __name__ == "__main__":
    unittest.main()
