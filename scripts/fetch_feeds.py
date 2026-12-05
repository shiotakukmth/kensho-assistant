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
import time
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


SKIP_HOSTS = ("ken-kaku.com", "kentoukaku", "facebook.com", "google.com", "amazon.co.jp/gp/help")
SNS_HOSTS = {"x.com": "X", "twitter.com": "X", "instagram.com": "Instagram", "line.me": "LINE", "tiktok.com": "TikTok"}
A_RE = re.compile(r'<a\b[^>]*href=["\'](https?://[^"\']+)["\'][^>]*>(.*?)</a>', re.S | re.I)


def decode_html(raw: bytes, content_type: str) -> str:
    m = re.search(r"charset=([\w-]+)", content_type or "") or re.search(rb'charset=["\']?([\w-]+)', raw[:3000])
    encs = []
    if m:
        encs.append(m[1].decode() if isinstance(m[1], bytes) else m[1])
    for enc in encs + ["utf-8", "cp932", "euc_jp"]:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


def page_field(text: str, label: str) -> str:
    """「応募の難易度」などのラベルの直後の値を取り出す"""
    for m in re.finditer(re.escape(label) + r"[\s:：]*\n*\s*([^\n]{1,40})", text):
        v = m[1].strip()
        if v and "主催者" not in v and len(v) <= 25:
            return v
    return ""


def fetch_detail(detail_url: str) -> dict:
    """紹介ページから企業の応募ページURLと応募条件を取り出す"""
    req = urllib.request.Request(detail_url, headers={"User-Agent": "kensho-assistant (personal RSS reader)"})
    res = urllib.request.urlopen(req, timeout=30)
    html = decode_html(res.read(), res.headers.get("Content-Type", ""))
    apply_url = best = ""
    for href, inner in A_RE.findall(html):
        text = re.sub(r"<[^>]+>", "", inner)
        if any(h in href for h in SKIP_HOSTS):
            continue
        if "に応募する" in text:
            apply_url = href
            break
        if not best and "応募" in text and not any(h in href for h in SNS_HOSTS):
            best = href
    body = re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.S | re.I)
    body = re.sub(r"<br\s*/?>|</(p|div|li|tr|td|th|dt|dd|h\d)>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"[ \t\u3000]+", " ", body)
    return {
        "apply_url": apply_url or best,
        "method": page_field(body, "応募方法"),
        "difficulty": page_field(body, "応募の難易度"),
        "member": page_field(body, "会員登録の有無"),
        # 懸賞当確の「SNS」欄（X / Instagram など）。応募先がSNSならそのURLのドメインからも判定
        "sns": page_field(body, "SNS") or next((v for h, v in SNS_HOSTS.items() if h in (apply_url or "")), ""),
    }


TAG_RULES = [
    ("要購入", r"レシート|購入|お買い上げ|お買上げ|対象商品|バーコード|応募券|シール"),
    ("SNS", r"フォロー|リポスト|リツイート|Instagram|インスタ|X\(旧Twitter\)|Xで|LINE友だち|LINE公式|TikTok"),
    ("アンケート", r"アンケート"),
    ("クイズ", r"クイズ|キーワード|合言葉|問題"),
    ("はがき", r"はがき|ハガキ|郵送"),
    ("店頭", r"来店|店頭|ご来場"),
]


def make_tags(x: dict) -> None:
    if "主催者" in x.get("method", ""):
        x["method"] = ""  # 以前の取得で紛れ込んだ説明文を捨てる
    diff = x.get("difficulty", "")
    text = x["title"] + " " + x["summary"] + " " + x.get("method", "") + " " + diff
    tags = [name for name, pat in TAG_RULES if re.search(pat, text)]
    if "会員登録あり" in x.get("member", "") or re.search(r"会員登録|ログイン", x["summary"]):
        tags.append("会員登録")
    if "全員" in x.get("method", "") or "全員" in x["summary"]:
        tags.append("全員もらえる")
    hard = any(t in tags for t in ("要購入", "SNS", "会員登録", "はがき", "店頭", "クイズ"))
    sns = x.get("sns", "")
    if sns and len(sns) <= 15:
        if "SNS" not in tags:
            tags.append("SNS")
        for name in ("Instagram", "X", "LINE", "TikTok"):
            if name in sns and name not in tags:
                tags.append(name)
    for h, name in SNS_HOSTS.items():
        if h in (x.get("apply_url") or "") and name not in tags:
            tags.append(name)
    hard = hard or "SNS" in tags
    x["tags"] = tags
    # かんたん: 名前・住所などの入力だけで済みそうなもの
    x["easy"] = not hard and "アンケート" not in tags and ("難しい" not in diff)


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
    fetched = 0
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
            prev = old.get(x["url"], {})
            x["date"] = norm_date(x["date"]) or prev.get("date") or now.isoformat()
            if "sns" in prev:
                for k in ("apply_url", "method", "difficulty", "member", "sns"):
                    x[k] = prev.get(k, "")
            elif "ken-kaku.com" in x["url"]:
                # 新しい懸賞だけ紹介ページを1回読む（相手サイトに負担をかけないよう1秒あける）
                try:
                    x.update(fetch_detail(x["url"]))
                    fetched += 1
                except Exception as e:  # noqa: BLE001
                    print(f"応募先の取得失敗: {x['url']} ({e})", file=sys.stderr)
                time.sleep(1)
            make_tags(x)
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
    with_apply = sum(1 for x in items if x.get("apply_url"))
    easy = sum(1 for x in items if x.get("easy"))
    print(f"docs/feed.json: {len(items)} 件（応募先URLあり {with_apply} 件、かんたん {easy} 件、今回読んだ紹介ページ {fetched} 件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
