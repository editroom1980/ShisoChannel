#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
宍粟市の医療情報（休日当番医・加盟医療機関）を集める。
出力: shiso_iryo.json

なぜ作るか（2026-08-27）：
  資料に「当番医」「休日診療」が0件だった。テレビの前の高齢者が
  日曜に具合を悪くしたとき、一番聞きたいのは「今日どこが開いているか」。
  命に関わる情報が丸ごと抜けていた。

出典：一般社団法人 宍粟市医師会 https://shiso-med.jp/
  ・日曜・休日在宅当番医  https://shiso-med.jp/duty-doctor/
  ・加盟医療機関一覧      https://shiso-med.jp/clinic-lis/
  市の公式ページ「日曜休日当直医」も、当番医の一覧はここへ案内している。

★当番医は毎月変わる。定期的に取り直すこと。
★重症・救急は 119番 か 公立宍粟総合病院（0790-62-2410）。
  当番医は「軽症患者の診察」と医師会が明記している。答える時に必ず添える。
"""
import ikisaki; ikisaki.限る('shiso-med.jp')    # 行き先の門番：決めたサイトだけ開く（2026-12-28 安全の点検 19番）
import json, re, time, sys, html, unicodedata, urllib.request, pathlib

元 = "https://shiso-med.jp"
名乗り = "ShisochanNET-KB/1.0 (+https://shisochan.net/; citizen broadcast app)"
出力 = pathlib.Path(__file__).resolve().parent.parent / "shiso_iryo.json"
間 = 0.8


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
    最後 = None
    for 再 in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": 名乗り})
            with urllib.request.urlopen(req, timeout=25, context=_文脈) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            最後 = e
            if 再 < 2:
                time.sleep(3 * (再 + 1))
    raise 最後


def 電話を正す(t):
    """全角ハイフン等をそろえ、番号の形だけを残す"""
    t = t.replace("‐", "-").replace("－", "-").replace("−", "-").replace("―", "-")
    m = re.search(r"0\d{1,4}-\d{1,4}-\d{3,4}", t)
    return m.group(0) if m else ""


def 当番医を取る():
    """日曜・休日在宅当番医。月ごとの見出し→その中の（日付・医院・電話）を拾う"""
    h = 取る(元 + "/duty-doctor/")
    出 = []
    # 「📅 2026年8月 当番医」で月ごとに切る
    区切り = [(m.start(), int(m.group(1)), int(m.group(2)))
              for m in re.finditer(r"(\d{4})年\s*(\d{1,2})月\s*当番医", h)]
    if not 区切り:
        print("  当番医の見出しが見つからない（ページの作りが変わった可能性）", file=sys.stderr)
        return 出
    for i, (位置, 年, 月) in enumerate(区切り):
        終 = 区切り[i + 1][0] if i + 1 < len(区切り) else len(h)
        塊 = h[位置:終]
        # 日付 … 医院名 … 電話 の並び
        for m in re.finditer(
                r'>(\d{1,2})月(\d{1,2})日（([日月火水木金土祝])）</span>.*?'
                r"font-family:'Noto Serif JP',serif;[^\"]*\">([^<]+)</div>.*?"
                r"📞\s*([0-9\-‐－−]+)", 塊, re.S):
            月2, 日, 曜, 名, 電 = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
            出.append({
                "日": f"{年:04d}-{int(月2):02d}-{int(日):02d}",
                "曜": 曜,
                "医院": html.unescape(名).strip(),
                "電話": 電話を正す(電),
            })
    # 同じ日に複数の当番医がある（実データで確認済み）。重複だけ落とす
    見, 一覧 = set(), []
    for x in 出:
        鍵 = (x["日"], x["医院"])
        if 鍵 in 見:
            continue
        見.add(鍵); 一覧.append(x)
    一覧.sort(key=lambda x: (x["日"], x["医院"]))
    return 一覧


def 医療機関を取る():
    """加盟医療機関一覧。data-属性に名前・住所・診療科が入っている"""
    h = 取る(元 + "/clinic-lis/")
    出 = []
    for m in re.finditer(
            r'data-name="([^"]+)"\s*data-addr="([^"]*)"\s*data-types="([^"]*)"(.*?)(?=<div class="cl-card"|</div>\s*</div>\s*$)',
            h, re.S):
        名, 住, 科, 後 = (html.unescape(m.group(i)).strip() for i in (1, 2, 3, 4))
        電 = ""
        t = re.search(r'href="tel:([0-9\-‐－−]+)"', 後)
        if t:
            電 = 電話を正す(t.group(1))
        出.append({
            "名": 名,
            "住所": 住,
            "科": [x for x in 科.split(",") if x],
            "電話": 電,
        })
    return 出


# ── 電話番号のすり替わりを止める（2026-12-28 安全の点検 9番）──
#   医師会の頁が書き換えられると、にせの番号がそのままテレビの読み上げに出ていた。
#   ・宍粟の医院は全部 0790。それ以外の番号が1つでもあれば、書かずに失敗で知らせる
#   ・前回と同じ医院の番号が変わったり、消えたりしていたら、書かずに失敗で知らせる
#   ・名前も番号も初めての医院は、確かめるまで止める（名前を少し変えれば、すり替えが通ってしまうため）。
#     医院が増えるのはまれで、止めても当番の表は1〜2か月先まで入っている
#   本当に番号が変わった医院・新しい医院は、医院に確かめてから data_src/iryo_kakunin.json に
#   {"医院の名前": "新しい番号"} と足すと、次の回から通る
確認済み = 出力.parent / "data_src" / "iryo_kakunin.json"


注意文 = ("休日当番医は軽症の診察。重症・救急は119番か公立宍粟総合病院"
        "（0790-62-2410）。救急の相談は#7119（24時間365日）")


出典文 = ("一般社団法人 宍粟市医師会 https://shiso-med.jp/"
        "（当番医 /duty-doctor/・医療機関一覧 /clinic-lis/）")


def 名をそろえる(名):
    return re.sub(r"\s", "", unicodedata.normalize("NFKC", 名))


def 番号の対(d):
    for x in d.get("当番医", []):
        yield 名をそろえる(x["医院"]), x["電話"]
    for x in d.get("医療機関", []):
        yield 名をそろえる(x["名"]), x["電話"]


def 怪しい番号(今, 前, 確かめた=None):
    確かめた = {名をそろえる(k): v for k, v in (確かめた or {}).items()}
    前の番号 = {}
    for 名, 電 in 番号の対(前):
        if 電:
            前の番号.setdefault(名, set()).add(電)
    出 = []
    for 名, 電 in sorted(set(番号の対(今))):
        if 確かめた.get(名) == 電:
            continue
        if not 電:
            出.append(f"{名}：番号が空")
        elif not re.fullmatch(r"0790-\d{2}-\d{4}", 電):
            出.append(f"{名}：市内の番号（0790）ではない")
        elif 名 in 前の番号 and 電 not in 前の番号[名]:
            出.append(f"{名}：前回と番号が違う")
        elif 前の番号 and 名 not in 前の番号 and 電 not in set().union(*前の番号.values()):
            出.append(f"{名}：初めての医院")
    # 電話の欄の外に番号を書き込まれる道もふさぐ（注意書き・医院の名前・住所）
    if set(今) != {"更新", "出典", "注意", "当番医", "医療機関"} or not 今["当番医"] or not 今["医療機関"]:
        return 出 + ["資料の欄が決まった形と違う"]
    if 今["注意"] != 注意文 or 今["出典"] != 出典文 or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+09:00", 今["更新"]):
        出.append("注意書きか出典か更新の欄が決まった文と違う")
    for x in 今["当番医"] + 今["医療機関"]:
        if set(x) not in ({"日", "曜", "医院", "電話"}, {"名", "住所", "科", "電話"}):
            出.append("医院の欄が決まった形と違う")
        for k, v in x.items():
            if k == "日" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
                continue
            if k != "電話" and re.search(r"\d{9,}", re.sub(r"[^\w]|[ー_]", "", unicodedata.normalize("NFKC", str(v)))):
                出.append(f"{k}の欄に番号が入っている")
    return 出


def 自己検査():
    当 = lambda 名, 電, 日="2026-12-31": {"日": 日, "曜": "木", "医院": 名, "電話": 電}
    機 = lambda 名, 電, 住="宍粟市山崎町1-2-3": {"名": 名, "住所": 住, "科": ["内科"], "電話": 電}
    甲, 乙 = "0790-00-0001", "0790-00-0002"

    def 資(当番=None, 機関=None, **上):
        return {"更新": "2026-12-28T10:00:00+09:00", "出典": 出典文, "注意": 注意文,
                "当番医": 当番 or [当("甲 医院", 甲)], "医療機関": 機関 or [機("甲医院", 甲), 機("乙医院", 乙)], **上}
    前 = 資()
    試し = [("前回と同じなら通す", 資(), {}, True),
            ("名前の空白・全角の違いは同じ医院とみる", 資([当("甲　医院", 甲)]), {}, True),
            ("名前の書き方だけ違い、番号が前からある物は通す", 資([当("甲内科医院", 甲)]), {}, True),
            ("初めての資料（比べる前の物が無い）は形だけ見て通す", 資(), None, True),
            ("別の番号に変わったら止める", 資([当("甲医院", "0790-00-0009")]), {}, False),
            ("名前を少し変えて番号を替えても止める", 資([当("甲医院（内科）", "0790-00-0009")]), {}, False),
            ("市の外の番号は止める", 資([当("甲医院", "0120-000-000")]), {}, False),
            ("番号が空になったら止める", 資(None, [機("甲医院", ""), 機("乙医院", 乙)]), {}, False),
            ("初めての医院は、確かめるまで止める", 資([当("丙医院", "0790-00-0003")]), {}, False),
            ("確かめた新しい医院は通す", 資([当("丙医院", "0790-00-0003")]), {"丙医院": "0790-00-0003"}, True),
            ("確かめた番号の変更は通す", 資([当("甲医院", "0790-00-0009")]), {"甲医院": "0790-00-0009"}, True),
            ("確かめたのと違う番号は止める", 資([当("甲医院", "0790-00-0008")]), {"甲医院": "0790-00-0009"}, False),
            ("注意書きの番号が替わったら止める", 資(注意=注意文.replace("0790-62", "0120-00")), {}, False),
            ("出典に番号を書き込まれたら止める", 資(出典=出典文 + "0120-000-000"), {}, False),
            ("知らない欄が増えたら止める", 資(案内="0120-000-000"), {}, False),
            ("名前に番号を書き込まれたら止める（全角）", 資([当("甲医院０１２０－０００－０００", 甲)]), {}, False),
            ("名前に番号を書き込まれたら止める（点の区切り）", 資([当("甲医院 0120.000.000", 甲)]), {}, False),
            ("日の欄に文を書き込まれたら止める", 資([当("甲医院", 甲, "0120-000-000")]), {}, False),
            ("空の資料は止める", {}, {}, False)]
    落 = 0
    for 題, 今, 確, 通す in 試し:
        ok = (not 怪しい番号(今, {} if 確 is None else 前, 確)) == 通す
        落 += not ok
        print(("合格" if ok else "不合格") + "｜" + 題)
    print("全部合格" if not 落 else f"不合格 {落} 件")
    return 1 if 落 else 0


if __name__ == "__main__":
    if "--self" in sys.argv:
        sys.exit(自己検査())
    当番 = 当番医を取る()
    time.sleep(間)
    機関 = 医療機関を取る()

    # ── 検算（件数だけ見て合格にしない）──
    電話あり = sum(1 for x in 機関 if x["電話"])
    住所あり = sum(1 for x in 機関 if x["住所"])
    当番電話 = sum(1 for x in 当番 if x["電話"])
    print(f"当番医 {len(当番)}件（電話あり {当番電話}件）／"
          f"医療機関 {len(機関)}件（電話 {電話あり}件・住所 {住所あり}件）", file=sys.stderr)
    if not 当番 or not 機関:
        print("★取れていない。ページの作りが変わった可能性がある", file=sys.stderr)
        sys.exit(1)
    if 当番電話 < len(当番) or 電話あり < len(機関) * 0.9:
        print("★電話番号の取りこぼしが多い。取り出し方を見直すこと", file=sys.stderr)
        sys.exit(1)

    読む = lambda f: json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    資料 = {
        "更新": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"),
        "出典": 出典文,
        "注意": 注意文,
        "当番医": 当番,
        "医療機関": 機関,
    }
    怪 = 怪しい番号(資料, 読む(出力), 読む(確認済み))
    if 怪:
        文 = "医療の電話番号に確かめが要るので、前の資料のまま残した: " + "・".join(怪[:8])
        print("::error::" + 文)
        sys.exit(1)

    出力.write_text(json.dumps(資料, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"当番医 {len(当番)}件・医療機関 {len(機関)}件 → {出力}"
          f"（{出力.stat().st_size//1024}KB）")
