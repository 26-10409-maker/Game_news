#!/usr/bin/env python3
"""Collect official game news, translate English text to Korean, and write news.json."""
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

HEADERS = {"User-Agent": "GG-News-Bot/1.0 (GG NEWS game news reader)"}
TRANSLATE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
TRANSLATION_MARKER = "GGNEWSSEPARATORZXQ"
CACHE_PATH = Path("translation_cache.json")
SOURCES = {
    "배틀그라운드": {"kind": "steam", "url": "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=578080&count=20&maxlength=500&format=json", "domain": "steam", "label": "배틀그라운드 공식 Steam 뉴스"},
    "발로란트": {"kind": "html", "url": "https://playvalorant.com/ko-kr/news/", "domain": "playvalorant.com", "label": "발로란트 공식 뉴스"},
    "마인크래프트": {"kind": "rss", "url": "https://www.minecraft.net/en-us/feeds/community-content/rss", "domain": "minecraft.net", "label": "마인크래프트 공식 RSS"},
    "로블록스": {"kind": "html", "url": "https://about.roblox.com/ko/newsroom", "domain": "about.roblox.com", "label": "로블록스 공식 뉴스룸"},
    "오버워치 2": {"kind": "html", "url": "https://overwatch.blizzard.com/en-us/news/", "domain": "overwatch.blizzard.com", "label": "오버워치 2 공식 뉴스"},
    "리그 오브 레전드": {"kind": "html", "url": "https://www.leagueoflegends.com/ko-kr/news/", "domain": "leagueoflegends.com", "label": "리그 오브 레전드 공식 뉴스"},
}

def fetch(url, timeout=30):
    last_error = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise last_error

def has_korean(text):
    if not text:
        return False
    korean = len(re.findall(r"[\uac00-\ud7a3]", text))
    letters = len(re.findall(r"[A-Za-z\uac00-\ud7a3]", text))
    return letters > 0 and korean / letters >= 0.22

def fallback_korean(text):
    """Small safety net for well-known PUBG phrases if automatic translation is unavailable."""
    value = text
    replacements = [
        (r"PUBG:\s*BATTLEGROUNDS", "배틀그라운드"),
        (r"PUBG Esports", "PUBG e스포츠"),
        (r"Weekly Bans Notice", "주간 제재 안내"),
        (r"Grand Finals", "그랜드 파이널"),
        (r"Participants Revealed", "참가팀 공개"),
        (r"Day (\d+) is LIVE!!?", r"\1일 차 경기 진행 중!"),
        (r"Survival Stage", "서바이벌 스테이지"),
        (r"Qualifying Stage", "예선"),
        (r"Patch Notes", "패치 노트"),
        (r"Map Service Report", "맵 서비스 안내"),
        (r"Store Update", "상점 업데이트"),
        (r"Special Drops", "특별 보상"),
        (r"Update (\d+(?:\.\d+)*)", r"\1 업데이트"),
        (r"December", "12월"),
        (r"November", "11월"),
        (r"October", "10월"),
        (r"September", "9월"),
        (r"August", "8월"),
        (r"July", "7월"),
        (r"June", "6월"),
        (r"May", "5월"),
        (r"April", "4월"),
        (r"March", "3월"),
        (r"February", "2월"),
        (r"January", "1월"),
        (r"Weekly", "주간"),
        (r"Notice", "안내"),
        (r"Update", "업데이트"),
        (r"Event", "이벤트"),
        (r"News", "소식"),
    ]
    for pattern, replacement in replacements:
        value = re.sub(pattern, replacement, value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip()

def translate_to_korean(text, cache):
    text = (text or "").strip()
    if not text or has_korean(text):
        return text, False
    if text in cache and cache[text]:
        return cache[text], cache[text] != text
    params = urllib.parse.urlencode({
        "client": "gtx",
        "sl": "auto",
        "tl": "ko",
        "dt": "t",
        "q": text[:4500],
    })
    payload = json.loads(fetch(TRANSLATE_ENDPOINT + "?" + params, timeout=20).decode("utf-8"))
    segments = payload[0] if isinstance(payload, list) and payload else []
    translated = "".join(segment[0] for segment in segments if isinstance(segment, list) and segment and isinstance(segment[0], str)).strip()
    if not translated:
        raise ValueError("Translation service returned an empty result")
    cache[text] = translated
    time.sleep(0.15)
    return translated, translated != text

def clean_summary(value):
    value = html.unescape(value or "")
    value = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\{STEAM_[^}]+\}", " ", value)
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    if value.lower() in ("read the full announcement here!", "read more", "더 보기"):
        return ""
    return value[:700]

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.current = None
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href", "")
            if href:
                self.current = [href, ""]
    def handle_data(self, data):
        if self.current is not None:
            self.current[1] += " " + data
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            self.items.append((self.current[0], re.sub(r"\s+", " ", self.current[1]).strip()))
            self.current = None

def category(game, title):
    t = title.lower()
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
    if game == "로블록스":
        if any(k in t for k in ("engineering", "엔지니어링", "safety", "안전", "trust", "보안")): return "안전·기술"
        if any(k in t for k in ("community", "커뮤니티", "creator", "크리에이터")): return "커뮤니티"
        if any(k in t for k in ("product", "제품", "platform", "플랫폼")): return "플랫폼"
        return "기업·플랫폼 소식"
    return "소식"

def allowed_host(parsed, domain):
    if domain == "steam":
        return any(parsed.netloc.endswith(host) for host in ("steampowered.com", "steamcommunity.com", "akamaihd.net"))
    return domain in parsed.netloc

def normalize(game, entries, base, domain, cache):
    out, seen = [], set()
    for url, title, summary, published in entries:
        url = urljoin(base, url)
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not allowed_host(parsed, domain):
            continue
        title = re.sub(r"\s+", " ", html.unescape(title or "")).strip()
        if len(title) < 8 or title.lower() in ("read more", "더 보기", "more") or url in seen:
            continue
        seen.add(url)
        summary = clean_summary(summary)
        # Translate title and summary together to reduce requests. The separator is removed before display.
        translated_title, title_changed = translate_to_korean(title, cache)
        translated_summary, summary_changed = translate_to_korean(summary, cache) if summary else ("", False)
        item = {
            "game": game,
            "title": title,
            "title_ko": translated_title,
            "summary": summary,
            "summary_ko": translated_summary,
            "translated": bool(title_changed or summary_changed),
            "url": url,
            "published": published or "",
            "category": category(game, title),
        }
        out.append(item)
        if len(out) >= 24:
            break
    return out

def collect(game, source, cache):
    if source["kind"] == "steam":
        payload = json.loads(fetch(source["url"]).decode("utf-8"))
        rows = []
        for item in payload.get("appnews", {}).get("newsitems", []):
            author = (item.get("author", "") + " " + item.get("feedname", "") + " " + item.get("feedlabel", "")).lower()
            if not any(term in author for term in ("pubg: battlegrounds", "pubg studios", "pubg esports", "krafton")):
                continue
            stamp = item.get("date", "")
            if isinstance(stamp, (int, float)):
                stamp = datetime.fromtimestamp(stamp, timezone.utc).isoformat()
            rows.append((item.get("url", ""), item.get("title", ""), item.get("contents", ""), stamp))
        return normalize(game, rows, source["url"], source["domain"], cache)
    if source["kind"] == "rss":
        root = ET.fromstring(fetch(source["url"]))
        rows = []
        for item in root.findall(".//item"):
            rows.append((item.findtext("link", ""), item.findtext("title", ""), item.findtext("description", ""), item.findtext("pubDate", "")))
        return normalize(game, rows, source["url"], source["domain"], cache)
    parser = Links()
    parser.feed(fetch(source["url"]).decode("utf-8", errors="replace"))
    rows = []
    for href, title in parser.items:
        path = urlparse(urljoin(source["url"], href)).path.lower()
        if game in ("발로란트", "오버워치 2") and "/news/" not in path: continue
        if game == "로블록스" and not any(x in path for x in ("/newsroom/", "/news/")): continue
        if game == "리그 오브 레전드" and "/news/" not in path: continue
        rows.append((href, title, "", ""))
    return normalize(game, rows, source["url"], source["domain"], cache)

def main():
    try:
        cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
        if not isinstance(cache, dict):
            cache = {}
    except Exception:
        cache = {}
    data = {"generated_at": datetime.now(timezone.utc).isoformat(), "refresh_minutes": 30, "language": "ko", "games": {}, "sources": {}}
    failed = 0
    for game, source in SOURCES.items():
        try:
            items = collect(game, source, cache)
            data["games"][game] = items
            data["sources"][game] = {"name": source["label"], "url": source["url"], "status": "ok" if items else "empty", "count": len(items)}
            print(game + ": " + str(len(items)) + " articles")
        except Exception as exc:
            failed += 1
            data["games"][game] = []
            data["sources"][game] = {"name": source["label"], "url": source["url"], "status": "error", "message": str(exc)[:200], "count": 0}
            print("WARNING " + game + ": " + str(exc), file=sys.stderr)
    Path("news.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failed == len(SOURCES):
        raise SystemExit("All official sources failed; not publishing an empty news file.")

if __name__ == "__main__":
    main()
