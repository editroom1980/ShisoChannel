#!/usr/bin/env python3
"""公開するデータの中の携帯番号のうち、個人の物を伏せる。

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
- JSON を読み直して書くと全部の行が差分になるので、字のまま置き換える
"""
import json
import re
import sys
from pathlib import Path

根 = Path(__file__).resolve().parent.parent
残す一覧 = 根 / "scripts" / "bango_nokosu.json"
代わり = "（番号は元の書類を見てください）"
隔て = r"(?:[-‐‑－ー–—−─()（）・. 　]|\\n){0,2}"
番号 = re.compile(r"(?<![\d０-９\-‐－])[0０][789７８９][0０](?:" + 隔て + r"\d{4}" + 隔て + r"\d{4}(?!\d)"
                # 読み取りで桁が崩れた物（090-12-345-6789 など、10〜13桁）
                r"|(?=(?:[-‐‑－ー–—−]?\d){7,10}(?![-‐‑－ー–—−]?\d))(?:[-‐‑－ー–—−]\d{2,6}){2,4}(?!\d))")
# 住所（url）と指紋の中の数字の並びは番号ではない。「電話」の欄は残す
触らない = re.compile(r'"(?:url|URL|指紋|電話)"\s*:\s*(?:"(?:[^"\\]|\\.)*"|\[[^\]]*\])')
まとめ = re.compile(f"(?P<外>{触らない.pattern})|(?P<番>{番号.pattern})")
全角 = str.maketrans("０１２３４５６７８９", "0123456789")


def 正す(s):
    return re.sub(r"\D", "", s.replace("\\n", "").translate(全角))


def 電話の欄の番号(字):
    出 = set()
    for m in 触らない.finditer(字):
        if m.group().startswith('"電話"'):
            出 |= {正す(x.group()) for x in 番号.finditer(m.group())}
    return 出


def 伏せる(字, 残す):
    数 = 0

    def 替(m):
        nonlocal 数
        if m.group("外") is not None or 正す(m.group("番")) in 残す:
            return m.group()
        数 += 1
        return 代わり
    return まとめ.sub(替, 字), 数


def 自己検査():
    残 = {"09000000001"}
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
    物 = sorted(根.glob("*.json")) + sorted((根 / "data_src").glob("*.json"))
    名指し = {(根 / a).resolve() for a in sys.argv[1:] if not a.startswith("--")}
    無い = [str(p) for p in 名指し if p.suffix == ".json" and p.exists() and p not in {q.resolve() for q in 物}]
    if 無い:
        sys.exit("データの置き場に無い: " + "、".join(無い))
    字たち = {p: p.read_bytes().decode("utf-8") for p in 物}
    残す = {正す(x["番号"]) for x in json.loads(残す一覧.read_text(encoding="utf-8"))["残す"]}
    for 字 in 字たち.values():
        残す |= 電話の欄の番号(字)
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
    print(f"合計 {計}か所（残す番号 {len(残す)}種）")
    return 1 if 見るだけ and 計 else 0


if __name__ == "__main__":
    sys.exit(main())
