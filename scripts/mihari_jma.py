#!/usr/bin/env python3
# 気象庁の警報の読み先が、止まっていないか・形が変わっていないかを見る（2026-12-30 総点検 D2-03）。
#   前の読み先は 2026-05-26 で黙って更新が止まり、12月まで気づけなかった。止まると「警報なし」のままか、古い警報が出たままになる。
#   city-news の仕事が1日1回だけ動かす（その日はじめて city_news.json を書いた回）。おかしければ終了1＝失敗の知らせが届く。
#   読み先の住所は index.html から取る＝アプリが読み先を替えたら、見張りも一緒に替わる。
#   画面の側は変えない（古い報を消すと、本物の警報を隠すおそれがあるため）。
# 使い方: python3 scripts/mihari_jma.py ／ --self（自己検査）
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

根 = Path(__file__).resolve().parent.parent
宍粟市 = '2822700'
止まりの日数 = 3    # 全国のどこかでは毎日報が出る。3日なければ、置き場ごと止まったと見る


def 報の時刻(報たち):
    出 = []
    for r in 報たち if isinstance(報たち, list) else []:
        try:
            t = datetime.fromisoformat(r['reportDatetime'])
            出.append(t if t.tzinfo else t.replace(tzinfo=timezone(timedelta(hours=9))))
        except (KeyError, TypeError, ValueError):
            pass
    return 出


def 困りごと(兵庫, 全国, 今):
    """問題の文の一覧。無ければ空。兵庫・全国は読んだ JSON（読めなければ None）"""
    出 = []
    if 兵庫 is None:
        出.append('兵庫県の警報が読めない')
    else:
        市 = [a for r in (兵庫 if isinstance(兵庫, list) else []) if isinstance(r, dict)
              for a in ((r.get('warning') or {}).get('class20Items') or []) if isinstance(a, dict) and a.get('areaCode') == 宍粟市]
        # 警報が無い時も、宍粟市の欄は「発表警報・注意報はなし」で入っている
        if not any(isinstance(k, dict) and (k.get('code') or k.get('status')) for a in 市 for k in (a.get('kinds') or [])):
            出.append('兵庫県の警報の形が変わり、宍粟市の欄が見つからない')
    時 = 報の時刻(全国) + 報の時刻(兵庫)
    if not 時:
        出.append('報の発表時刻が読めない')
    elif 今 - max(時) > timedelta(days=止まりの日数):
        出.append('全国の一番新しい報が %s のまま。置き場の更新が止まった疑い' % max(時).isoformat(timespec='minutes'))
    return 出


def 読む(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'ShisoChanNET-newsbot/1.0 (+https://shisochan.net)'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            print('  ! 読めない（%d回目）%s: %s' % (i + 1, url, e))
            if i < 2:
                time.sleep(15)
    return None


def 読み先():
    m = re.search(r"fetch\('(https://www\.jma\.go\.jp/bosai/warning/data/[A-Za-z0-9/_-]*280000\.json)'", (根 / 'index.html').read_text(encoding='utf-8'))
    return m.group(1) if m else ''


def main():
    url = 読み先()
    if not url:
        print('::error::index.html の中に、気象庁の警報の読み先が見つからない（見張りの scripts/mihari_jma.py を直す）')
        return 1
    兵庫, 全国 = 読む(url), 読む(url.replace('280000.json', 'map.json'))
    困 = 困りごと(兵庫, 全国, datetime.now(timezone.utc))
    if 困:
        print('::error::気象庁の警報の読み先に問題がある: %s（%s）。アプリの警報の欄が、出ないまま・古いままになっているおそれ' % ('・'.join(困), url))
        return 1
    print('警報の読み先は動いている（全国の一番新しい報 %s）' % max(報の時刻(全国) + 報の時刻(兵庫)).isoformat(timespec='minutes'))
    return 0


def 自己検査():
    今 = datetime.fromisoformat('2026-12-30T10:00:00+09:00')

    def 報(日, 市=宍粟市, 欄=({'status': '発表警報・注意報はなし'},)):
        return {'reportDatetime': 日, 'warning': {'class20Items': [{'areaCode': 市, 'kinds': list(欄)}]}}
    新, 古 = '2026-12-29T23:45:00+09:00', '2026-05-26T21:10:00+09:00'
    見本 = [
        ('動いている', [報(新)], [報(新)], 0),
        ('兵庫は静かでも、全国が動いていれば知らせない', [報('2026-12-01T00:00:00+09:00')], [報(新)], 0),
        ('警報が出ている時', [報(新, 欄=[{'code': '03', 'status': '発表'}])], [報(新)], 0),
        ('全国の一覧だけ読めない時は、兵庫の新しい報で足りる', [報(新)], None, 0),
        ('全国が止まった', [報(古)], [報(古)], 1),
        ('3日と1時間止まった', [報('2026-12-27T09:00:00+09:00')], [報('2026-12-27T09:00:00+09:00')], 1),
        ('兵庫が読めない（404）', None, [報(新)], 1),
        ('形が変わった（配列でない）', {'reportDatetime': 新}, [報(新)], 1),
        ('宍粟市の番号が変わった', [報(新, 市='9999999')], [報(新)], 1),
        ('欄の中身が空', [報(新, 欄=())], [報(新)], 1),
        ('時刻の書き方が変わった', [報('きのう')], [報('きのう')], 1),
        ('どちらも読めない', None, None, 2),
    ]
    落 = 0
    for 題, 兵, 全, 望 in 見本:
        可 = len(困りごと(兵, 全, 今)) == 望
        落 += not 可
        print('合格' if 可 else '不合格', 題)
    可 = bool(読み先())
    print('合格' if 可 else '不合格', '読み先が index.html から取れる')
    return 1 if 落 or not 可 else 0


if __name__ == '__main__':
    sys.exit(自己検査() if '--self' in sys.argv else main())
