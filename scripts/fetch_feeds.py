#!/usr/bin/env python3
"""懸賞情報のRSSを取得して docs/feed.json にまとめる（GitHub Actions から定期実行）。

- 取得元は scripts/feeds.json（公式にRSS配信されているものだけを登録する）
- 締切をタイトル・本文から読み取り、締切が過ぎたものは除く
- 前回の feed.json とマージし、新しい順に最大 MAX_ITEMS 件を残す
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEEDS = json.loads((ROOT / "scripts" / "feeds.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs" / "feed.json"
MAX_ITEMS = 400
JST = dt.timezone(dt.timedelta(hours=9))

DEADLINE_RES = [
    re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*(?:\([^)]*\)|（[^）]*）)?\s*(?:まで|締切|締め切り|〆)"),
    re.compile(r"(?:締切|締め切り|応募期限|応募期間)[^0-9]{0,20}?(?:\d{4}[/年.-]\d{1,2}[/月.-]\d{1,2}日?\s*[～〜~-]\s*)?(\d{4})[/年.-](\d{1,2})[/月.-](\d{1,2})"),
]


def parse_deadline(text: str) -> str:
    for r in DEADLINE_RES:
        m = r.search(text or "")
        if m:
            try:
                return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()
            except ValueError:
                pass
    return ""


def clean_title(t: str) -> str:
    # 「…　2026年12月31日締切」のような末尾の締切表記は別欄に出すので落とす
    return re.sub(r"[\s　]*\d{4}年\d{1,2}月\d{1,2}日\s*締切\s*$", "", t).strip()


def local(tag: str) -> str:
    return tag.split("}")[-1]


def parse_feed(xml: bytes, source: str) -> list[dict]:
    root = ET.fromstring(xml)
    items = []
    for it in root.iter():
        if local(it.tag) not in ("item", "entry"):
            continue
        d = {"title": "", "url": "", "summary": "", "date": ""}
        for ch in it:
            t = local(ch.tag)
            txt = (ch.text or "").strip()
            if t == "title":
                d["title"] = txt
            elif t == "link":
                d["url"] = txt or ch.get("href", "")
            elif t in ("description", "summary", "content") and not d["summary"]:
                d["summary"] = re.sub(r"<[^>]+>", "", txt)
            elif t in ("date", "pubDate", "published", "updated") and not d["date"]:
                d["date"] = txt
        if not d["url"].startswith("http"):
            continue
        d["deadline"] = parse_deadline(d["title"]) or parse_deadline(d["summary"])
        d["title"] = clean_title(d["title"])
        d["summary"] = d["summary"][:160]
        d["source"] = source
        items.append(d)
    return items


def norm_date(s: str) -> str:
    """ISO8601 / RFC822 を ISO8601 にそろえる（並べ替え用）"""
    if not s:
        return ""
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).isoformat()
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(s).isoformat()
    except (TypeError, ValueError):
        return ""


def main() -> int:
    now = dt.datetime.now(JST)
    today = now.date().isoformat()
    old = {}
    if OUT.exists():
        for x in json.loads(OUT.read_text(encoding="utf-8")).get("items", []):
            old[x["url"]] = x
    ok = 0
    for f in FEEDS:
        try:
            req = urllib.request.Request(f["url"], headers={"User-Agent": "kensho-assistant (personal RSS reader)"})
            data = urllib.request.urlopen(req, timeout=30).read()
            new = parse_feed(data, f["name"])
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"取得失敗: {f['url']} ({e})", file=sys.stderr)
            continue
        for x in new:
            x["date"] = norm_date(x["date"]) or old.get(x["url"], {}).get("date") or now.isoformat()
            old[x["url"]] = x
        print(f"{f['name']}: {len(new)} 件")
    if not ok:
        print("すべてのフィードの取得に失敗しました", file=sys.stderr)
        return 1
    items = [x for x in old.values() if not x.get("deadline") or x["deadline"] >= today]
    items.sort(key=lambda x: x.get("date", ""), reverse=True)
    items = items[:MAX_ITEMS]
    if OUT.exists() and json.loads(OUT.read_text(encoding="utf-8")).get("items") == items:
        print("新しい懸賞はありません")
        return 0
    OUT.write_text(json.dumps({"updated": now.isoformat(timespec="minutes"), "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"docs/feed.json: {len(items)} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
