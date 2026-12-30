#!/usr/bin/env python3
"""公開するデータの中の携帯番号とメールのうち、個人の物を伏せる。

  python3 scripts/bango_fuseru.py            全部のデータを伏せて保存する（取り込みの後、保存の前に必ず通す）
  python3 scripts/bango_fuseru.py a.json …   名前を挙げた物だけを伏せる（自動更新では、その回に保存する物だけを渡す。
                                             保存しない物まで書き換えると、git pull --rebase が断られて保存が止まる）
  python3 scripts/bango_fuseru.py --check    伏せ残しが無いか見るだけ（あれば終了コード1）
  python3 scripts/bango_fuseru.py --self     見本で「伏せる物・伏せない物」を試す

決まり
- 市の書類には、店や窓口の携帯番号と、催しやサークルの世話役（個人）の携帯番号が混ざっている。
  書類は市が公開した物でも、集めて検索できる形で配ると、終わった催しの世話役の番号まで残り続ける
- 残すのは2つ：①「電話」の欄にある番号（観光協会の施設案内・予約制の交通など）
  ② scripts/bango_nokosu.json に載せた番号（店・会社・施設・公の窓口）
- それ以外は、初めて見る番号もふくめて伏せる。店や窓口の番号が伏せられていたら ② に足す
- 固定電話（0790 など）と 0120 は触らない
- メールは、個人向けの会社（携帯・無料メール・家庭の回線）の物だけを見る（2026-12-30 総点検 S2-02）。
  役所・会社・団体が自分の名前で持つ住所は触らない。店や窓口が使っている物は ② の「残すメール」に足す
- JSON を読み直して書くと全部の行が差分になるので、字のまま置き換える
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

根 = Path(__file__).resolve().parent.parent
残す一覧 = 根 / "scripts" / "bango_nokosu.json"
代わり = "（番号は元の書類を見てください）"
隔て = r"(?:[-‐‑－ー–—−─()（）・. 　]|\\n){0,2}"
番号 = re.compile(r"(?<![\d０-９\-‐－])[0０][789７８９][0０](?:" + 隔て + r"\d{4}" + 隔て + r"\d{4}(?!\d)"
                # 読み取りで桁が崩れた物（090-12-345-6789 など、10〜13桁）
                r"|(?=(?:[-‐‑－ー–—−]?\d){7,10}(?![-‐‑－ー–—−]?\d))(?:[-‐‑－ー–—−]\d{2,6}){2,4}(?!\d))")
代わりのメール = "（メールは元の書類を見てください）"
# 頭の字の前が「\\」の時は、JSON の改行の印（\\n）の n を住所の一部と取り違えない
メール = re.compile(r"(?:(?<=\\n)|(?<=\\t)|(?<![\w.%+\-．－\\]))[A-Za-z0-9Ａ-Ｚａ-ｚ０-９._%+\-．＿－]{1,64}(?:[ 　]|\\n)?[@＠](?:[ 　]|\\n)?"
                 r"(?:[A-Za-z0-9Ａ-Ｚａ-ｚ０-９\-－]+[.．])+[A-Za-zＡ-Ｚａ-ｚ]{2,}")
個人向けの会社 = re.compile(r"(?:^|\.)(?:docomo\.ne\.jp|(?:ezweb|auone|uqmobile|willcom|pdx)\.ne\.jp|au\.com|(?:i\.)?softbank\.(?:ne\.)?jp|vodafone\.ne\.jp|"
                    r"disney\.ne\.jp|ymobile\d?\.(?:ne\.)?jp|y-mobile\.ne\.jp|emnet\.ne\.jp|rakuten\.jp|"
                    r"gma[il]{2}\.com|googlemail\.com|yahoo\.(?:co\.jp|ne\.jp|com)|ybb\.ne\.jp|outlook\.(?:jp|com)|hotmail\.(?:co\.jp|com)|live\.(?:jp|com)|msn\.com|"
                    r"icloud\.com|me\.com|mac\.com|aol\.(?:jp|com)|excite\.co\.jp|proton(?:mail)?\.(?:me|com)|"
                    r"winknet\.ne\.jp|plala\.or\.jp|sannet\.ne\.jp|dion\.ne\.jp|[oc][oc]n\.ne\.jp|mable\.ne\.jp|eonet\.ne\.jp|nifty\.(?:com|ne\.jp)|"
                    r"biglobe\.ne\.jp|so-net\.ne\.jp|odn\.ne\.jp|dti\.ne\.jp|asahi-net\.or\.jp|jcom\.home\.ne\.jp|zaq\.(?:ne\.)?jp|infoweb\.ne\.jp|"
                    r"hi-net\.ne\.jp|bai\.ne\.jp|wakwak\.com|kcn\.jp|megaegg\.ne\.jp|enjoy\.ne\.jp|memenet\.or\.jp)$")
# 住所（url）と指紋の中の数字の並びは番号ではない。「電話」の欄は残す
触らない = re.compile(r'"(?:url|URL|指紋|電話)"\s*:\s*(?:"(?:[^"\\]|\\.)*"|\[[^\]]*\])')
まとめ = re.compile(f"(?P<外>{触らない.pattern})|(?P<番>{番号.pattern})|(?P<郵>{メール.pattern})")
全角 = str.maketrans("０１２３４５６７８９", "0123456789")


def 正す(s):
    return re.sub(r"\D", "", s.replace("\\n", "").translate(全角))


def 正すメール(s):
    return re.sub(r"\s|\\n", "", unicodedata.normalize("NFKC", s)).lower()


def 電話の欄の番号(字):
    出 = set()
    for m in 触らない.finditer(字):
        if m.group().startswith('"電話"'):
            出 |= {正す(x.group()) for x in 番号.finditer(m.group())}
    return 出


def 残す物(字たち=None):
    """残してよい番号とメール（正した形）の集まり"""
    d = json.loads(残す一覧.read_text(encoding="utf-8"))
    残 = {正す(x["番号"]) for x in d["残す"]} | {正すメール(x["メール"]) for x in d["残すメール"]}
    for 字 in 字たち if 字たち is not None else [p.read_text(encoding="utf-8") for p in データ()]:
        残 |= 電話の欄の番号(字)
    return 残


def データ():
    return sorted(根.glob("*.json")) + sorted((根 / "data_src").glob("*.json"))


def 伏せる(字, 残す):
    数 = 0

    def 替(m):
        nonlocal 数
        if m.group("外") is not None:
            return m.group()
        if m.group("郵"):
            郵 = 正すメール(m.group("郵"))
            if 郵 in 残す or not 個人向けの会社.search(郵.split("@")[1]):
                return m.group()
            数 += 1
            return 代わりのメール
        if 正す(m.group("番")) in 残す:
            return m.group()
        数 += 1
        return 代わり
    return まとめ.sub(替, 字), 数


def 自己検査():
    残 = {"09000000001", "mise@example.docomo.ne.jp"}
    見本 = [
        ("一覧の店は残す", '{"文":"タクシー 090-0000-0001"}', 0),
        ("個人は伏せる", '{"文":"会長 090-0000-0002 まで"}', 1),
        ("つづけ書き", '{"文":"☎09000000002"}', 1),
        ("全角", '{"文":"０９０－００００－０００２"}', 1),
        ("かっこ", '{"文":"090(0000)0002"}', 1),
        ("途中で改行", '{"文":"080-0000\\n0002"}', 1),
        ("1つの文に残す物と伏せる物", '{"文":"090-0000-0001／070-0000-0003"}', 1),
        ("桁が崩れた物", '{"文":"090-12-345-6789"}', 1),
        ("桁が多い物", '{"文":"080-1234-56789"}', 1),
        ("固定電話は残す", '{"文":"0790-63-3000 0120-000-000 06-0000-0000"}', 0),
        ("住所の中の数字は触らない", '{"url":"https://a/09000000002.pdf"}', 0),
        ("指紋は触らない", '{"指紋":"ab09000000002cd"}', 0),
        ("電話の欄は残す", '{"電話":"090-0000-0004"}', 0),
        ("電話の欄（並び）は残す", '{"電話":["090-0000-0004"]}', 0),
        ("個人のメール", '{"文":"会長 kojin.a-1@example.ocn.ne.jp まで"}', 1),
        ("改行のすぐ後のメール", '{"文":"申込\\nkojin@docomo.ne.jp\\n主催"}', 1),
        ("全角のメール", '{"文":"ｋｏｊｉｎ＠ｄｏｃｏｍｏ．ｎｅ．ｊｐ"}', 1),
        ("途中で改行したメール", '{"文":"kojin\\n@docomo.ne.jp"}', 1),
        ("間の空いたメール", '{"文":"kojin @ docomo.ne.jp"}', 1),
        ("一覧の店のメールは残す", '{"文":"mise@example.docomo.ne.jp"}', 0),
        ("役所と会社のメールは残す", '{"文":"ka@city.example.lg.jp info@mise.example.co.jp"}', 0),
        ("会社の名前の一部が似ているだけ", '{"文":"info@notdocomo.ne.jp.example.com a@mydocomo.ne.jp"}', 0),
        ("番号とメールの両方", '{"文":"090-0000-0002 kojin@docomo.ne.jp"}', 2),
        ("長い数字の一部は触らない", '{"文":"1090000000021"}', 0),
    ]
    悪 = 0
    for 名, 字, 望 in 見本:
        後, 数 = 伏せる(字, 残)
        可 = 数 == 望 and 伏せる(後, 残)[1] == 0 and (望 > 0 or 後 == 字) and (json.loads(後) is not None)
        悪 += not 可
        print("○" if 可 else "×", 名)
    return 1 if 悪 else 0


def main():
    if "--self" in sys.argv:
        return 自己検査()
    見るだけ = "--check" in sys.argv
    物 = データ()
    名指し = {(根 / a).resolve() for a in sys.argv[1:] if not a.startswith("--")}
    無い = [str(p) for p in 名指し if p.suffix == ".json" and p.exists() and p not in {q.resolve() for q in 物}]
    if 無い:
        sys.exit("データの置き場に無い: " + "、".join(無い))
    字たち = {p: p.read_bytes().decode("utf-8") for p in 物}
    残す = 残す物(字たち.values())
    計 = 0
    for p, 字 in 字たち.items():
        if 名指し and p.resolve() not in 名指し:
            continue
        後, 数 = 伏せる(字, 残す)
        if not 数:
            continue
        計 += 数
        print(f"{'伏せ残し' if 見るだけ else '伏せた'} {数}か所 {p.relative_to(根)}")
        if not 見るだけ:
            json.loads(後)   # 壊れていたら書かずに止まる
            p.write_bytes(後.encode("utf-8"))
    print(f"合計 {計}か所（残す番号とメール {len(残す)}種）")
    return 1 if 見るだけ and 計 else 0


if __name__ == "__main__":
    sys.exit(main())
