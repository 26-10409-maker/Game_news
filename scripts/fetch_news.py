#!/usr/bin/env python3
"""Collect game-specific official news, translate display text to Korean, and rank important stories."""
import email.utils
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

HEADERS = {"User-Agent": "GG-News/2.0 (+https://github.com/26-10409-maker/Game_news)"}
TRANSLATE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
CACHE_PATH = Path("translation_cache.json")
DATA_PATH = Path("news.json")

GAME_PAGES = {
    "배틀그라운드": "https://www.pubg.com/en/news/",
    "포트나이트": "https://www.fortnite.com/news",
    "에이펙스 레전드": "https://www.ea.com/games/apex-legends/news",
    "발로란트": "https://playvalorant.com/ko-kr/news/",
    "오버워치 2": "https://overwatch.blizzard.com/en-us/news/",
    "카운터 스트라이크 2": "https://www.counter-strike.net/news",
    "콜 오브 듀티": "https://www.callofduty.com/blog",
    "마인크래프트": "https://www.minecraft.net/en-us/article",
    "로블록스": "https://about.roblox.com/ko/newsroom",
    "테라리아": "https://forums.terraria.org/index.php?forums/announcements.5/",
    "리그 오브 레전드": "https://www.leagueoflegends.com/ko-kr/news/",
    "도타 2": "https://www.dota2.com/news",
    "GTA 5": "https://www.rockstargames.com/newswire",
    "젤다의 전설": "https://www.nintendo.com/us/whatsnew/",
    "엘든 링": "https://en.bandainamcoent.eu/elden-ring/news",
    "EA SPORTS FC": "https://www.ea.com/games/ea-sports-fc/news",
    "FC 온라인": "https://fconline.nexon.com/news/notice",
    "포르자 호라이즌": "https://forza.net/news",
    "원신": "https://genshin.hoyoverse.com/en/news",
    "붕괴: 스타레일": "https://hsr.hoyoverse.com/en-us/news",
    "발더스 게이트 3": "https://baldursgate3.game/news",
    "Among Us": "https://www.innersloth.com/news/",
    "폴가이즈": "https://www.fallguys.com/en-US/news",
    "스팀 인기 신작": "https://store.steampowered.com/explore/new/",
}

# Steam's official per-app news endpoint; IDs identify the exact game.
STEAM_APPS = {
    "배틀그라운드": 578080,
    "에이펙스 레전드": 1172470,
    "카운터 스트라이크 2": 730,
    "콜 오브 듀티": 1938090,
    "테라리아": 105600,
    "도타 2": 570,
    "GTA 5": 271590,
    "엘든 링": 1245620,
    "포르자 호라이즌": 1551360,
    "발더스 게이트 3": 1086940,
    "Among Us": 945360,
    "폴가이즈": 1097150,
}
SOURCES = {
    "배틀그라운드": {"kind": "html", "url": "https://pubg.com/en/news", "domain": "pubg.com", "label": "배틀그라운드 공식 뉴스"},
    "발로란트": {"kind": "html", "url": "https://playvalorant.com/ko-kr/news/", "domain": "playvalorant.com", "label": "발로란트 공식 뉴스"},
    "마인크래프트": {"kind": "rss", "url": "https://www.minecraft.net/en-us/feeds/community-content/rss", "domain": "minecraft.net", "label": "마인크래프트 공식 RSS"},
    "로블록스": {"kind": "html", "url": "https://about.roblox.com/ko/newsroom", "domain": "about.roblox.com", "label": "로블록스 공식 뉴스룸"},
    "오버워치 2": {"kind": "html", "url": "https://overwatch.blizzard.com/en-us/news/", "domain": "overwatch.blizzard.com", "label": "오버워치 2 공식 뉴스"},
    "리그 오브 레전드": {"kind": "html", "url": "https://www.leagueoflegends.com/ko-kr/news/", "domain": "leagueoflegends.com", "label": "리그 오브 레전드 공식 뉴스"},
    "포트나이트": {"kind": "html", "url": "https://www.fortnite.com/news", "domain": "fortnite.com", "label": "포트나이트 공식 뉴스"},
    "FC 온라인": {"kind": "html", "url": "https://fconline.nexon.com/news/notice", "domain": "fconline.nexon.com", "label": "FC 온라인 공식 공지"},
    "원신": {"kind": "html", "url": "https://genshin.hoyoverse.com/en/news", "domain": "genshin.hoyoverse.com", "label": "원신 공식 뉴스"},
    "붕괴: 스타레일": {"kind": "html", "url": "https://hsr.hoyoverse.com/en-us/news", "domain": "hsr.hoyoverse.com", "label": "붕괴: 스타레일 공식 뉴스"},
}
for game, appid in STEAM_APPS.items():
    SOURCES[game] = {
        "kind": "steam",
        "url": "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=" + str(appid) + "&count=30&maxlength=1200&format=json",
        "domain": "steam",
        "label": game + " 공식 Steam 게임 뉴스",
    }

def fetch(url, timeout=12, attempts=2):
    last_error = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1 + attempt)
    raise last_error

def korean_ratio(text):
    letters = re.findall(r"[A-Za-z\uac00-\ud7a3]", text or "")
    if not letters:
        return 1.0
    return len(re.findall(r"[\uac00-\ud7a3]", text or "")) / len(letters)

def fallback_korean(text):
    """Translate common game-news phrases if the translation service is temporarily unavailable."""
    value = text or ""
    replacements = [
        (r"PUBG:\s*BATTLEGROUNDS", "배틀그라운드"),
        (r"PUBG Esports", "배틀그라운드 e스포츠"),
        (r"Weekly Bans Notice", "주간 제재 안내"),
        (r"Grand Finals", "그랜드 파이널"),
        (r"Participants Revealed", "참가팀 공개"),
        (r"Day\s*(\d+)\s*is LIVE!!?", r"\1일 차 경기 진행 중!"),
        (r"Survival Stage", "서바이벌 스테이지"),
        (r"Qualifying Stage", "예선"),
        (r"Patch Notes", "패치 노트"),
        (r"Map Service Report", "맵 서비스 안내"),
        (r"Store Update", "상점 업데이트"),
        (r"Special Drops", "특별 보상"),
        (r"Crack the Case", "사건의 단서를 찾아라"),
        (r"Chasing Shadows", "그림자 추적"),
        (r"Snowball Showdown", "눈덩이 대결"),
        (r"Join the", "참여하세요:"),
        (r"Update\s*(\d+(?:\.\d+)*)", r"\1 업데이트"),
        (r"December", "12월"), (r"November", "11월"), (r"October", "10월"),
        (r"September", "9월"), (r"August", "8월"), (r"July", "7월"),
        (r"June", "6월"), (r"May", "5월"), (r"April", "4월"),
        (r"March", "3월"), (r"February", "2월"), (r"January", "1월"),
        (r"Weekly", "주간"), (r"Notice", "안내"), (r"Update", "업데이트"),
        (r"Event", "이벤트"), (r"News", "소식"),
    ]
    for pattern, replacement in replacements:
        value = re.sub(pattern, replacement, value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip()

def translate_to_korean(text, cache):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not text or korean_ratio(text) >= 0.48:
        return text, False
    if text in cache and cache[text]:
        return cache[text], cache[text] != text
    params = urllib.parse.urlencode({
        "client": "gtx", "sl": "auto", "tl": "ko", "dt": "t", "q": text[:4500],
    })
    payload = json.loads(fetch(TRANSLATE_ENDPOINT + "?" + params, timeout=8, attempts=1).decode("utf-8"))
    segments = payload[0] if isinstance(payload, list) and payload else []
    translated = "".join(
        part[0] for part in segments
        if isinstance(part, list) and part and isinstance(part[0], str)
    ).strip()
    if not translated:
        raise ValueError("번역 결과가 비어 있습니다.")
    cache[text] = translated
    time.sleep(0.12)
    return translated, translated != text

def safe_translate(text, cache):
    if not text:
        return "", False, "empty"
    try:
        value, changed = translate_to_korean(text, cache)
        return value, changed, "translated" if changed else "ko"
    except Exception:
        fallback = fallback_korean(text)
        return fallback, fallback != text, "fallback" if fallback != text else "original"

def translate_pair(title, summary, cache):
    """Translate title and summary in one request to reduce latency."""
    if not summary:
        return safe_translate(title, cache), ("", False, "empty")
    if title in cache and summary in cache:
        return (cache[title], cache[title] != title, "translated"), (cache[summary], cache[summary] != summary, "translated")
    marker = "ZXQGGNEWSSEPZXQ"
    combined = title + "\n" + marker + "\n" + summary
    try:
        translated, changed = translate_to_korean(combined, cache)
        if marker not in translated:
            raise ValueError("번역 결과에서 구분자를 찾을 수 없습니다.")
        title_ko, summary_ko = translated.split(marker, 1)
        title_ko, summary_ko = title_ko.strip(), summary_ko.strip()
        cache[title], cache[summary] = title_ko, summary_ko
        return (title_ko, title_ko != title, "translated"), (summary_ko, summary_ko != summary, "translated")
    except Exception:
        return safe_translate(title, cache), safe_translate(summary, cache)

def clean_text(value):
    value = html.unescape(value or "")
    value = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\{STEAM_[^}]+\}", " ", value)
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:900]

def clean_date(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    value = str(value or "").strip()
    if not value:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except Exception:
        return value

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.current = None
    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag.lower() == "a":
            href = values.get("href", "")
            if href:
                self.current = [href, values.get("title", "") or values.get("aria-label", "")]
        elif tag.lower() == "img" and self.current is not None:
            alt = values.get("alt", "")
            if alt:
                self.current[1] += " " + alt
    def handle_data(self, data):
        if self.current is not None:
            self.current[1] += " " + data
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            self.items.append((self.current[0], clean_text(self.current[1])))
            self.current = None

def category(game, title):
    t = (title or "").lower()
    if game == "배틀그라운드":
        if any(k in t for k in ("esports", "e스포츠", "pgc", "pgs", "tournament", "championship")): return "e스포츠"
        if any(k in t for k in ("patch", "update", "업데이트", "패치", "맵 서비스")): return "업데이트"
        if any(k in t for k in ("event", "이벤트", "drops", "보상")): return "이벤트"
        return "공지"
    if game == "발로란트":
        if any(k in t for k in ("vct", "e스포츠", "esports", "챔피언스", "마스터스", "대회", "토너먼트")): return "e스포츠"
        if any(k in t for k in ("patch", "update", "게임 업데이트", "패치", "요원", "밸런스")): return "업데이트"
        if any(k in t for k in ("event", "이벤트", "스킨", "보상")): return "이벤트"
        return "공지"
    if game == "마인크래프트":
        if any(k in t for k in ("snapshot", "release", "update", "출시", "업데이트", "버전", "패치")): return "업데이트"
        if any(k in t for k in ("challenge", "event", "이벤트", "챌린지", "축제")): return "커뮤니티"
        return "소식"
    if game == "로블록스":
        if any(k in t for k in ("engineering", "엔지니어링", "safety", "안전", "trust", "보안")): return "안전·기술"
        if any(k in t for k in ("product", "제품", "platform", "플랫폼", "ai", "인수", "acquisition", "acquisitions", "acquires")): return "플랫폼"
        if any(k in t for k in ("community", "커뮤니티", "creator", "크리에이터")): return "커뮤니티"
        return "기업·플랫폼 소식"
    if game == "오버워치 2":
        if any(k in t for k in ("esports", "owcs", "overwatch world cup", "대회")): return "e스포츠"
        if any(k in t for k in ("patch", "update", "season", "시즌", "패치", "영웅", "밸런스")): return "업데이트"
        if any(k in t for k in ("event", "이벤트", "보상")): return "이벤트"
        return "공지"
    if game == "리그 오브 레전드":
        if any(k in t for k in ("worlds", "msi", "lck", "esports", "e스포츠", "대회", "챔피언십")): return "e스포츠"
        if any(k in t for k in ("patch", "update", "패치", "업데이트", "밸런스")): return "업데이트"
        if any(k in t for k in ("event", "이벤트", "보상", "스킨")): return "이벤트"
        return "공지"
    if game == "도타 2":
        if any(k in t for k in ("international", "tournament", "championship", "esports")): return "e스포츠"
        if any(k in t for k in ("update", "patch", "balance")): return "업데이트"
        return "공지"
    if game in ("에이펙스 레전드", "카운터 스트라이크 2", "콜 오브 듀티"):
        if any(k in t for k in ("esports", "tournament", "championship", "major", "league")): return "e스포츠"
        if any(k in t for k in ("update", "patch", "season", "hotfix")): return "업데이트"
        if any(k in t for k in ("event", "drop", "reward")): return "이벤트"
        return "공지"
    if game in ("테라리아", "엘든 링", "GTA 5", "포르자 호라이즌", "발더스 게이트 3", "Among Us", "폴가이즈"):
        if any(k in t for k in ("update", "patch", "hotfix", "version", "release")): return "업데이트"
        if any(k in t for k in ("event", "festival", "season", "challenge")): return "이벤트"
        return "게임 소식"
    if game == "마인크래프트":
        return "게임 소식"
    return "소식"

def attention_score(item, now=None):
    """Editorial attention score: recency + meaningful game-news signals, not measured views."""
    now = now or datetime.now(timezone.utc)
    title = (item.get("title") or "").lower()
    category_name = item.get("category", "")
    score = {"업데이트": 5, "이벤트": 4, "e스포츠": 4, "공지": 2, "플랫폼": 3, "안전·기술": 3}.get(category_name, 1)
    keywords = {
        "신규": 3, "new": 3, "update": 3, "업데이트": 3, "시즌": 3, "season": 3,
        "출시": 3, "launch": 3, "patch": 3, "패치": 3, "대규모": 3, "major": 3,
        "event": 2, "이벤트": 2, "보상": 2, "esports": 2, "pgc": 2, "챔피언스": 2,
    }
    score += sum(weight for word, weight in keywords.items() if word in title)
    try:
        stamp = datetime.fromisoformat((item.get("published") or "").replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age_days = max(0, (now - stamp.astimezone(timezone.utc)).total_seconds() / 86400)
        score += max(0, 6 - age_days * 0.35)
    except Exception:
        pass
    return round(score, 2)

def allowed_host(parsed, domain):
    if domain == "steam":
        return any(parsed.netloc.endswith(host) for host in ("steampowered.com", "steamcommunity.com", "akamaihd.net"))
    return parsed.netloc == domain or parsed.netloc.endswith("." + domain)

def normalize(game, entries, base, domain, cache):
    output, seen = [], set()
    for url, title, summary, published in entries:
        url = urljoin(base, url)
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not allowed_host(parsed, domain):
            continue
        title = clean_text(title)
        if len(title) < 5 or title.lower() in ("read more", "더 보기", "more", "news", "뉴스"):
            continue
        if url in seen:
            continue
        seen.add(url)
        summary = clean_text(summary)
        title_result, summary_result = translate_pair(title, summary, cache)
        title_ko, title_changed, title_status = title_result
        summary_ko, summary_changed, summary_status = summary_result
        item = {
            "game": game,
            "title": title,
            "title_ko": title_ko,
            "summary": summary,
            "summary_ko": summary_ko,
            "translated": bool(title_changed or summary_changed),
            "translation_status": "ok" if title_status in ("translated", "ko") else title_status,
            "url": url,
            "published": clean_date(published),
            "category": category(game, title),
        }
        item["interest_score"] = attention_score(item)
        output.append(item)
        if len(output) >= 15:
            break
    output.sort(key=lambda x: x.get("published", ""), reverse=True)
    return output

def collect(game, source, cache):
    if source["kind"] == "steam":
        payload = json.loads(fetch(source["url"]).decode("utf-8"))
        rows = []
        for item in payload.get("appnews", {}).get("newsitems", []):
            stamp = clean_date(item.get("date", ""))
            rows.append((item.get("url", ""), item.get("title", ""), item.get("contents", ""), stamp))
        return normalize(game, rows, source["url"], source["domain"], cache)
    if source["kind"] == "rss":
        root = ET.fromstring(fetch(source["url"]))
        rows = []
        for item in root.findall(".//item"):
            rows.append((
                item.findtext("link", ""),
                item.findtext("title", ""),
                item.findtext("description", ""),
                item.findtext("pubDate", ""),
            ))
        return normalize(game, rows, source["url"], source["domain"], cache)
    parser = Links()
    parser.feed(fetch(source["url"]).decode("utf-8", errors="replace"))
    rows = []
    for href, title in parser.items:
        full_url = urljoin(source["url"], href)
        path = urlparse(full_url).path.lower()
        if game == "배틀그라운드":
            # PUBG cards expose article links as /en/news/<numeric-id>; ignore nav/category links.
            if not re.search(r"/en/news/\\d+(?:/|$)", path):
                continue
            title = re.sub(r"^Image:\\s*", "", title, flags=re.I)
            title = re.sub(r"\\s+thumbnail$", "", title, flags=re.I).strip()
        if game == "로블록스" and not any(x in path for x in ("/newsroom/", "/news/")):
            continue
        if game == "리그 오브 레전드" and "/news/" not in path:
            continue
        if game in ("발로란트", "오버워치 2", "포트나이트", "원신", "붕괴: 스타레일") and "/news" not in path:
            continue
        if game == "FC 온라인" and not any(x in path for x in ("/news/", "/notice")):
            continue
        rows.append((href, title, "", ""))
    return normalize(game, rows, source["url"], source["domain"], cache)

def load_json(path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, type(default)) else default
    except Exception:
        return default

def main():
    cache = load_json(CACHE_PATH, {})
    previous = load_json(DATA_PATH, {})
    games, statuses = {}, {}
    failed_count = 0
    for game in GAME_PAGES:
        source = SOURCES.get(game)
        if not source:
            games[game] = []
            statuses[game] = {
                "name": "공식 사이트 바로가기",
                "url": GAME_PAGES[game],
                "status": "not_configured",
                "count": 0,
                "message": "공개 뉴스 수집 경로가 아직 연결되지 않았습니다.",
            }
            continue
        try:
            items = collect(game, source, cache)
            if items:
                games[game] = items
                statuses[game] = {
                    "name": source["label"], "url": source["url"],
                    "status": "ok", "count": len(items),
                }
            else:
                # Keep last successful items if a live page temporarily returns no parseable links.
                old_items = (previous.get("games") or {}).get(game, [])
                games[game] = old_items
                status = "stale" if old_items else "empty"
                statuses[game] = {
                    "name": source["label"], "url": source["url"],
                    "status": status, "count": len(old_items),
                    "message": "새 소식을 찾지 못해 이전 수집 자료를 유지합니다." if old_items else "공식 페이지에서 현재 수집 가능한 소식이 없습니다.",
                }
            print(game + ": " + str(len(games[game])) + " articles (" + statuses[game]["status"] + ")")
        except Exception as exc:
            failed_count += 1
            old_items = (previous.get("games") or {}).get(game, [])
            games[game] = old_items
            statuses[game] = {
                "name": source["label"], "url": source["url"],
                "status": "stale" if old_items else "error",
                "count": len(old_items),
                "message": ("최신 수집에 실패해 이전 자료를 표시합니다. " if old_items else "뉴스 수집에 실패했습니다. ") + str(exc)[:160],
            }
            print("WARNING " + game + ": " + str(exc), file=sys.stderr)

    for game, items in games.items():
        for item in items:
            if not item.get("title_ko"):
                item["title_ko"] = fallback_korean(item.get("title", ""))
            if not item.get("summary_ko"):
                item["summary_ko"] = fallback_korean(item.get("summary", ""))
            if korean_ratio(item["title_ko"]) < 0.18:
                item["title_ko"] = "제목 번역을 불러오지 못했습니다. 공식 원문에서 확인해 주세요."
            if item.get("summary") and korean_ratio(item["summary_ko"]) < 0.18:
                item["summary_ko"] = "요약 번역을 불러오지 못했습니다. 공식 원문에서 확인해 주세요."
            item["interest_score"] = attention_score(item)

    all_items = [item for items in games.values() for item in items]
    all_items.sort(key=lambda x: x.get("published", ""), reverse=True)
    ranked = sorted(all_items, key=lambda x: x.get("interest_score", 0), reverse=True)
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "refresh_minutes": 30,
        "language": "ko",
        "ranking_note": "실제 조회수 순위가 아니라 최신성, 업데이트·이벤트·대회 등 제목 신호를 기준으로 계산한 주목도입니다.",
        "games": games,
        "sources": statuses,
        "featured": {
            "major": all_items[:8],
            "popular": ranked[:8],
        },
        "collection_summary": {
            "configured_games": len(SOURCES),
            "total_games": len(GAME_PAGES),
            "collected_games": sum(1 for value in statuses.values() if value["status"] in ("ok", "stale") and value["count"] > 0),
            "empty_games": sum(1 for value in statuses.values() if value["status"] == "empty"),
            "failed_games": sum(1 for value in statuses.values() if value["status"] in ("error", "not_configured")),
            "total_articles": len(all_items),
        },
    }
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failed_count == len(SOURCES):
        raise SystemExit("All configured sources failed; previous news was preserved where possible.")

if __name__ == "__main__":
    main()
