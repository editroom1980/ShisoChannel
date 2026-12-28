#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
しそうツーリズムガイド（宍粟市観光協会 shiso.or.jp）から、
名所・旧跡・観光地・飲食店・道の駅などのスポット情報を集める。
出力: shiso_kanko.json

なぜ作るか（2026-08-21）：
  「宍粟市の飲食店・企業・名所・旧跡・観光地を網羅的に答えられるように」との指示。
  観光協会の公式ガイドには約145件のスポットがあり、各ページに
  所在地・電話番号・定休日・営業時間が定義リスト(dt/dd)で載っている。
  出典がはっきりした一次情報なので、AIの作り話を防げる。

行儀よく集めること：1ページごとに間をあけ、名乗る。
"""
import ikisaki; ikisaki.限る('shiso.or.jp')    # 行き先の門番：決めたサイトだけ開く（2026-12-28 安全の点検 19番）
import time
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from kensan import 件数を守る
import json, re, time, sys, html, urllib.request, urllib.parse, pathlib

元 = "https://shiso.or.jp"
名乗り = "ShisochanNET-KB/1.0 (+https://shisochan.net/; citizen broadcast app)"
出力 = pathlib.Path(__file__).resolve().parent.parent / "shiso_kanko.json"
間 = 0.5


def _ssl文脈():
    try:
        import ssl, certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            import ssl
            return ssl.create_default_context()
        except Exception:
            return None

_文脈 = _ssl文脈()


def 取る(url):
    # ★通信は1回で諦めない（2026-08-23）。GitHub Actionsの週1更新が
    #   1回のタイムアウトで丸ごと落ち、79分かけた他の収集まで捨てられた。
    #   相手のサイトに迷惑をかけないよう、間をあけて3回まで試す
    最後 = None
    for 再試行 in range(3):
        try:
            return 取る一回(url)
        except Exception as e:
            最後 = e
            if 再試行 < 2:
                time.sleep(3 * (再試行 + 1))
    raise 最後


def 取る一回(url):
    req = urllib.request.Request(url, headers={"User-Agent": 名乗り})
    with urllib.request.urlopen(req, timeout=20, context=_文脈) as r:
        return r.read().decode("utf-8", "ignore")


def 文字だけ(h):
    h = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()


def スポット(h, url):
    題 = re.search(r"<title>([^<|]+)", h)
    名 = html.unescape(題.group(1)).strip() if 題 else ""
    if not 名:
        return None
    it = {"名": 名, "url": url}

    # 定義リスト（郵便番号・所在地・電話番号・定休日・営業時間・ホームページ…）
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
    組 = re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", body, re.S)
    対応 = {"所在地": "住所", "電話番号": "電話", "定休日": "定休日",
           "営業時間": "営業時間", "ホームページ": "HP", "郵便番号": None,
           "駐車場": "駐車場", "料金": "料金", "アクセス": "アクセス"}
    for k, v in 組:
        k = 文字だけ(k); v = 文字だけ(v)
        if k in 対応 and 対応[k] and v:
            it[対応[k]] = v[:120]

    # ★電話は番号だけに正す（2026-08-23の点検で発覚：全角ハイフンの
    #   「0790‐62‐9580」、時間の混ざった「080-… （8：30～17：00)」、
    #   番号でない「ー」がそのまま入り、読み上げが壊れる）。
    #   添え書き（受付時間等）は捨てずに「電話補足」へ残す
    if "電話" in it:
        生 = it["電話"].replace("‐", "-").replace("－", "-").replace("−", "-")
        m = re.search(r"0\d{1,4}-\d{1,4}-\d{3,4}", 生)
        if m:
            it["電話"] = m.group(0)
            補足 = (生[:m.start()] + 生[m.end():]).strip(" 　・、")
            if 補足:
                it["電話補足"] = 補足[:60]
        else:
            del it["電話"]       # 番号が無い（「ー」等）＝電話欄を出さない

    # 説明文：本文の段落から、それらしい長さのものを1つ
    段落 = re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)
    for p in 段落:
        t = 文字だけ(p)
        if len(t) >= 40 and "Copyright" not in t and "クッキー" not in t:
            it["説明"] = t[:300]
            break
    # ★説明の段落が無いページがある（2026-08-28の実測：ちくさ高原スキー場・
    #   スポニックパーク一宮など32件は<p>に文章が1つも無く、施設の情報だけが
    #   表で載っている）。営業時間・定休日・施設の中身は市民が知りたいことなので、
    #   説明が取れないときは、その表を「案内」として拾う
    if "説明" not in it:
        塊 = [文字だけ(x) for x in re.findall(r"<div[^>]*>(.*?)</div>", body, re.S)]
        for t in 塊:
            if 40 <= len(t) <= 600 and "Copyright" not in t and "メニュー" not in t[:20]:
                if any(k in t for k in ("営業時間", "定休日", "電話番号", "所在地", "料金")):
                    it["案内"] = t[:400]
                    break

    # ※分類はページ側から確実に取れない（サイドメニューを拾って全件同じになった）ので出さない
    return it


def 走る():
    一覧html = 取る(元 + "/highlights")
    リンク = sorted(set(re.findall(r'href="(https://shiso\.or\.jp/highlights/[^"]+)"', 一覧html)))
    リンク = [l for l in リンク if "/highlights_cat/" not in l and "?" not in l]
    print(f"スポット {len(リンク)}件を読みに行く", file=sys.stderr)
    集めた = []
    for i, u in enumerate(リンク):
        try:
            h = 取る(u)
        except Exception:
            time.sleep(3)
            try:
                h = 取る(u)          # 1回だけやり直す（たまたまの502対策）
            except Exception as e:
                print(f"  読めない {u} {e}", file=sys.stderr)
                continue
        time.sleep(間)
        it = スポット(h, u)
        if it:
            集めた.append(it)
        if (i + 1) % 25 == 0:
            print(f"  {i+1}件 … {集めた[-1]['名'][:20] if 集めた else ''}", file=sys.stderr)
    return 集めた


if __name__ == "__main__":
    集めた = 走る()
    件数を守る("観光", len(集めた))
    出力.write_text(json.dumps({
        "更新": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"),
        "出典": "しそうツーリズムガイド（宍粟市観光協会） https://shiso.or.jp/",
        "件数": len(集めた),
        "項目": 集めた,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    電話あり = sum(1 for x in 集めた if x.get("電話"))
    print(f"{len(集めた)}件（うち電話番号あり {電話あり}件）→ {出力}（{出力.stat().st_size//1024}KB）")
