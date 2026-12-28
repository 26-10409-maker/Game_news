#!/usr/bin/env python3
"""Fetch game news from official publisher pages and write news.json."""
import json, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

HEADERS = {"User-Agent": "GG-News-Bot/1.0"}
SOURCES = {
 "배틀그라운드": {"kind":"steam","url":"https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=578080&count=20&maxlength=500&format=json","domain":"steam","label":"Steam 공식 게임 뉴스 API(PUBG 개발사 공지)"},
 "발로란트": {"kind":"html","url":"https://playvalorant.com/ko-kr/news/","domain":"playvalorant.com","label":"VALORANT 공식 새 소식"},
 "마인크래프트": {"kind":"rss","url":"https://www.minecraft.net/en-us/feeds/community-content/rss","domain":"minecraft.net","label":"Minecraft 공식 RSS"},
 "로블록스": {"kind":"html","url":"https://about.roblox.com/ko/newsroom","domain":"about.roblox.com","label":"Roblox 공식 뉴스룸"},
 "오버워치 2": {"kind":"html","url":"https://overwatch.blizzard.com/en-us/news/","domain":"overwatch.blizzard.com","label":"Overwatch 공식 뉴스"},
 "리그 오브 레전드": {"kind":"html","url":"https://www.leagueoflegends.com/ko-kr/news/","domain":"leagueoflegends.com","label":"리그 오브 레전드 공식 뉴스"},
}
def fetch(url):
 last_error=None
 for attempt in range(3):
  try:
   req=urllib.request.Request(url,headers=HEADERS)
   with urllib.request.urlopen(req,timeout=30) as r: return r.read()
  except Exception as exc:
   last_error=exc
   if attempt<2: time.sleep(2*(attempt+1))
 raise last_error
class Links(HTMLParser):
 def __init__(self): super().__init__(); self.items=[]; self.cur=None
 def handle_starttag(self,tag,attrs):
  if tag.lower()=="a":
   href=dict(attrs).get("href","")
   if href: self.cur=[href,""]
 def handle_data(self,data):
  if self.cur is not None: self.cur[1]+=" "+data
 def handle_endtag(self,tag):
  if tag.lower()=="a" and self.cur is not None:
   self.items.append((self.cur[0],re.sub(r"\s+"," ",self.cur[1]).strip())); self.cur=None
def category(game,title):
 t=title.lower()
 if game=="배틀그라운드":
  if any(k in t for k in ("esports","e스포츠","pgc","pgs","tournament","championship")): return "e스포츠"
  if any(k in t for k in ("patch","update","업데이트","패치","맵 서비스")): return "업데이트"
  if any(k in t for k in ("event","이벤트","drops","보상")): return "이벤트"
  return "공지"
 if game=="발로란트":
  if any(k in t for k in ("vct","e스포츠","esports","챔피언스","마스터스","대회","토너먼트")): return "e스포츠"
  if any(k in t for k in ("patch","update","게임 업데이트","패치","요원","밸런스")): return "업데이트"
  if any(k in t for k in ("event","이벤트","스킨","보상")): return "이벤트"
  return "공지"
 if game=="마인크래프트":
  if any(k in t for k in ("snapshot","release","update","출시","업데이트","버전","패치")): return "업데이트"
  if any(k in t for k in ("challenge","event","이벤트","챌린지","축제")): return "커뮤니티"
  return "소식"
 if game=="오버워치 2":
  if any(k in t for k in ("esports","owcs","overwatch world cup","대회")): return "e스포츠"
  if any(k in t for k in ("patch","update","season","시즌","패치","영웅","밸런스")): return "업데이트"
  if any(k in t for k in ("event","이벤트","보상")): return "이벤트"
  return "공지"
 if game=="리그 오브 레전드":
  if any(k in t for k in ("worlds","msi","lck","esports","e스포츠","대회","챔피언십")): return "e스포츠"
  if any(k in t for k in ("patch","update","패치","업데이트","밸런스")): return "업데이트"
  if any(k in t for k in ("event","이벤트","보상","스킨")): return "이벤트"
  return "공지"
 if game=="로블록스":
  if any(k in t for k in ("engineering","엔지니어링","safety","안전","trust","보안")): return "안전·기술"
  if any(k in t for k in ("community","커뮤니티","creator","크리에이터")): return "커뮤니티"
  if any(k in t for k in ("product","제품","platform","플랫폼")): return "플랫폼"
  return "기업·플랫폼 소식"
 return "소식"
def normalize(game,entries,base,domain):
 out=[]; seen=set()
 for url,title,summary,published in entries:
  url=urljoin(base,url); parsed=urlparse(url)
  if parsed.scheme not in ("http","https") or domain not in parsed.netloc: continue
  title=re.sub(r"\s+"," ",title or "").strip()
  if len(title)<8 or title.lower() in ("read more","더 보기","more") or url in seen: continue
  seen.add(url)
  out.append({"game":game,"title":title[:180],"summary":re.sub(r"\s+"," ",summary or "").strip()[:320],"url":url,"published":published or "","category":category(game,title)})
  if len(out)>=24: break
 return out
def collect(game,s):
 if s["kind"]=="steam":
  payload=json.loads(fetch(s["url"]).decode("utf-8")); rows=[]
  for item in payload.get("appnews",{}).get("newsitems",[]):
   stamp=item.get("date","")
   if isinstance(stamp,(int,float)): stamp=datetime.fromtimestamp(stamp,timezone.utc).isoformat()
   rows.append((item.get("url",""),item.get("title",""),item.get("contents",""),stamp))
  return normalize(game,rows,s["url"],s["domain"])
 if s["kind"]=="rss":
  root=ET.fromstring(fetch(s["url"])); rows=[]
  for item in root.findall(".//item"):
   rows.append((item.findtext("link",""),item.findtext("title",""),item.findtext("description",""),item.findtext("pubDate","")))
  return normalize(game,rows,s["url"],s["domain"])
 p=Links(); p.feed(fetch(s["url"]).decode("utf-8",errors="replace")); rows=[]
 for href,title in p.items:
  path=urlparse(urljoin(s["url"],href)).path.lower()
  if game in ("발로란트","오버워치 2") and "/news/" not in path: continue
  if game=="배틀그라운드" and not any(k in title.lower() for k in ("pubg","battlegrounds")): continue
  if game=="로블록스" and not any(x in path for x in ("/newsroom/","/news/")): continue
  if game=="리그 오브 레전드" and "/news/" not in path: continue
  rows.append((href,title,"",""))
 return normalize(game,rows,s["url"],s["domain"])
def main():
 data={"generated_at":datetime.now(timezone.utc).isoformat(),"refresh_minutes":30,"games":{},"sources":{}}
 failed=0
 for game,s in SOURCES.items():
  try:
   items=collect(game,s); data["games"][game]=items
   data["sources"][game]={"name":s["label"],"url":s["url"],"status":"ok" if items else "empty","count":len(items)}
   print(game+": "+str(len(items))+" articles")
  except Exception as e:
   failed+=1; data["games"][game]=[]
   data["sources"][game]={"name":s["label"],"url":s["url"],"status":"error","message":str(e)[:200],"count":0}
   print("WARNING "+game+": "+str(e),file=sys.stderr)
 Path("news.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 if failed==len(SOURCES): raise SystemExit("All official sources failed; not publishing empty data.")
if __name__=="__main__": main()
