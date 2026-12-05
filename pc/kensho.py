#!/usr/bin/env python3
"""懸賞応募アシスタント（半自動）

懸賞の応募ページを一覧で管理し、応募フォームに氏名・住所などを自動入力します。
最終的な「送信」ボタンはご自身で内容を確認してから押してください。
（自動送信・CAPTCHA回避・複数アカウント運用は行いません）

使い方:
  python kensho.py add URL [--title 名前] [--deadline 2026-12-31]
  python kensho.py list [--all]
  python kensho.py fill [ID]        # ID省略時は締切が近い未応募から順に
  python kensho.py done ID / skip ID
  python kensho.py collect          # config.yaml の RSS から取り込み
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parent
DATA = BASE / "data" / "campaigns.json"
PROFILE = BASE / "profile.yaml"
CONFIG = BASE / "config.yaml"
FILLER_JS = (BASE.parent / "docs" / "filler.js").read_text(encoding="utf-8")

STATUS_JA = {"pending": "未応募", "done": "応募済", "skipped": "スキップ"}


# ---------- データ ----------
def load() -> list[dict]:
    if DATA.exists():
        return json.loads(DATA.read_text(encoding="utf-8"))
    return []


def save(items: list[dict]) -> None:
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def load_yaml(path: Path, required: bool = False) -> dict:
    if not path.exists():
        if required:
            sys.exit(f"{path.name} がありません。{path.stem}.example.yaml をコピーして作成してください。")
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def find(items: list[dict], cid: int) -> dict:
    for c in items:
        if c["id"] == cid:
            return c
    sys.exit(f"ID {cid} が見つかりません")


def add_item(items: list[dict], url: str, title: str = "", deadline: str = "") -> dict | None:
    if any(c["url"] == url for c in items):
        return None
    c = {
        "id": max((c["id"] for c in items), default=0) + 1,
        "url": url,
        "title": title,
        "deadline": deadline,
        "status": "pending",
        "added": dt.date.today().isoformat(),
        "applied": "",
    }
    items.append(c)
    return c


def pending_sorted(items: list[dict]) -> list[dict]:
    today = dt.date.today().isoformat()
    ps = [c for c in items if c["status"] == "pending" and (not c["deadline"] or c["deadline"] >= today)]
    return sorted(ps, key=lambda c: (c["deadline"] or "9999", c["id"]))


# ---------- コマンド ----------
def cmd_add(a):
    items = load()
    c = add_item(items, a.url, a.title or "", a.deadline or "")
    if not c:
        print("このURLは登録済みです")
        return
    save(items)
    print(f"[{c['id']}] 追加しました: {c['title'] or c['url']}")


def cmd_list(a):
    items = load()
    today = dt.date.today().isoformat()
    shown = items if a.all else pending_sorted(items)
    if not shown:
        print("未応募の懸賞はありません（--all で全件表示）")
        return
    for c in shown:
        dl = c["deadline"] or "----------"
        expired = " (締切済)" if c["deadline"] and c["deadline"] < today else ""
        print(f"[{c['id']:>3}] {STATUS_JA[c['status']]:<4} 締切 {dl}{expired}  {c['title'] or ''}\n      {c['url']}")


def cmd_mark(a, status):
    items = load()
    c = find(items, a.id)
    c["status"] = status
    if status == "done":
        c["applied"] = dt.date.today().isoformat()
    save(items)
    print(f"[{c['id']}] {STATUS_JA[status]} にしました")


def cmd_collect(a):
    cfg = load_yaml(CONFIG)
    feeds = cfg.get("feeds") or []
    if not feeds:
        print("config.yaml の feeds に RSS の URL を書いてください")
        return
    items = load()
    n = 0
    for feed in feeds:
        try:
            req = urllib.request.Request(feed, headers={"User-Agent": "kensho-assistant/1.0"})
            root = ET.fromstring(urllib.request.urlopen(req, timeout=20).read())
        except Exception as e:  # noqa: BLE001
            print(f"取得失敗: {feed} ({e})")
            continue
        # RSS 2.0 と Atom の両方に対応
        for it in root.iter():
            tag = it.tag.split("}")[-1]
            if tag not in ("item", "entry"):
                continue
            title = link = ""
            for ch in it:
                t = ch.tag.split("}")[-1]
                if t == "title":
                    title = (ch.text or "").strip()
                elif t == "link":
                    link = (ch.text or ch.get("href") or "").strip()
            if link and add_item(items, link, title):
                n += 1
    save(items)
    print(f"{n} 件追加しました")


def cmd_fill(a):
    from playwright.sync_api import sync_playwright

    profile = load_yaml(PROFILE, required=True)
    cfg = load_yaml(CONFIG)
    items = load()
    queue = [find(items, a.id)] if a.id else pending_sorted(items)
    if not queue:
        print("未応募の懸賞はありません")
        return

    channel = cfg.get("browser_channel", "chrome")
    with sync_playwright() as p:
        kw = {"headless": False, "viewport": None, "locale": "ja-JP"}
        if channel and channel != "chromium":
            kw["channel"] = channel
        # ログイン状態を保つため専用プロフィールを使う（browser-profile/ は .gitignore 済み）
        ctx = p.chromium.launch_persistent_context(str(BASE / "browser-profile"), **kw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        def run_fill():
            target = ctx.pages[-1]  # 応募ボタンで新しいタブが開いた場合も最新タブに入力
            total = {"filled": [], "unknown": [], "needsAttention": []}
            for fr in target.frames:
                try:
                    r = fr.evaluate(FILLER_JS, profile)
                except Exception:  # noqa: BLE001  (クロスオリジン等)
                    continue
                for k in total:
                    total[k] += r.get(k, [])
            print(f"  入力: {len(total['filled'])} 項目")
            for x in total["filled"]:
                print(f"    ✓ {x}")
            for x in total["needsAttention"]:
                print(f"    ! {x}")
            for x in total["unknown"]:
                print(f"    ✗ 未入力の必須欄: {x}")

        for c in queue:
            print(f"\n=== [{c['id']}] {c['title'] or c['url']}  (締切 {c['deadline'] or '不明'})")
            page.goto(c["url"], wait_until="domcontentloaded")
            page.wait_for_timeout(1500)
            run_fill()
            while True:
                ans = input(
                    "  内容を確認して、ブラウザで送信してください。\n"
                    "  [Enter]=再入力（ページ移動後など） d=応募済みにして次へ k=スキップ n=保留して次へ q=終了 > "
                ).strip().lower()
                if ans == "":
                    run_fill()
                    continue
                if ans in ("d", "k"):
                    c["status"] = "done" if ans == "d" else "skipped"
                    if ans == "d":
                        c["applied"] = dt.date.today().isoformat()
                    save(items)
                if ans in ("d", "k", "n"):
                    break
                if ans == "q":
                    ctx.close()
                    return
        print("\nキューを最後まで処理しました")
        ctx.close()


def main():
    ap = argparse.ArgumentParser(description="懸賞応募アシスタント（半自動）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add", help="懸賞URLを追加")
    s.add_argument("url")
    s.add_argument("--title")
    s.add_argument("--deadline", help="YYYY-MM-DD")
    s.set_defaults(func=cmd_add)
    s = sub.add_parser("list", help="未応募の一覧")
    s.add_argument("--all", action="store_true")
    s.set_defaults(func=cmd_list)
    s = sub.add_parser("fill", help="フォームを自動入力（送信は手動）")
    s.add_argument("id", nargs="?", type=int)
    s.set_defaults(func=cmd_fill)
    s = sub.add_parser("done", help="応募済みにする")
    s.add_argument("id", type=int)
    s.set_defaults(func=lambda a: cmd_mark(a, "done"))
    s = sub.add_parser("skip", help="スキップにする")
    s.add_argument("id", type=int)
    s.set_defaults(func=lambda a: cmd_mark(a, "skipped"))
    s = sub.add_parser("collect", help="RSSから懸賞を取り込む")
    s.set_defaults(func=cmd_collect)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
