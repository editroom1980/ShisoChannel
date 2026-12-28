#!/usr/bin/env python3
# 資料の週1回の更新（.github/workflows/shiso-kb.yml）で、取り込めなかった段を全部拾って知らせる（2026-12-05 点検 D-03）。
#   前は知らせの段に9つの段の名前を手で並べていたため、あとから足した17の段が失敗しても緑のままだった。
#   今は、その仕事で動いた段の結果（toJSON(steps)）を全部見て、失敗・取り消しの段を、ワークフローに書いた日本語の名前で出す。
#   名前の表はワークフローの「- name: … / id: …」から読む＝名前を2か所に書かない。
# 使い方（ワークフローの中）: env STEPS='${{ toJSON(steps) }}' python3 scripts/kb_failures.py
#   取り込めなかった段があれば ::error:: を出して終了コード 1。全部取れていれば 0。
#   python3 scripts/kb_failures.py --self ：自己検査
import json
import os
import re
import sys

WF = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.github', 'workflows', 'shiso-kb.yml')


def 名前の表(text):
    表 = {}
    for m in re.finditer(r'-\s+name:\s*(.+?)\s*\n\s+id:\s*([A-Za-z0-9_-]+)', text):
        表[m.group(2)] = m.group(1)
    return 表


def 落ちた段(steps, 表):
    出 = []
    for sid, r in (steps or {}).items():
        if (r or {}).get('outcome') in ('failure', 'cancelled'):
            出.append(表.get(sid, sid))
    return 出


def 知らせの文(steps, 表):
    # ★保存の段（id: hozon）が落ちたら「ほかの資料は保存済み」と言わない（2026-12-24。8月末から保存が届いていないのに、そう出ていた）
    落ち = 落ちた段({k: v for k, v in (steps or {}).items() if k != 'hozon'}, 表)
    段 = (steps or {}).get('hozon') or {}
    保存 = not 落ちた段({'hozon': 段}, 表)
    # くわしい理由は、保存の道具（hozon.py）が書き残した文を使う。無ければ、伏せる段などで先に落ちた時
    出 = [] if 保存 else ['★' + ((段.get('outputs') or {}).get('bun') or '保存できませんでした。取り直した資料は1つも公開に届いていません')]
    # 受け取りの段が書き残した、断った資料の名前
    出 += [(段['outputs'] or {}).get('bun') for k, 段 in (steps or {}).items()
          if k != 'hozon' and (段 or {}).get('outcome') == 'failure' and (段.get('outputs') or {}).get('bun')]
    if 落ち:
        出.append('取り込めなかった資料: ' + '・'.join(落ち) + ('（ほかの資料は保存済み）' if 保存 else ''))
    return '／'.join(出)


途中 = 'atsume_shigoto'


def 合わせる(保存側, 集める側, 結果):
    steps = {**json.loads(集める側 or '{}'), **json.loads(保存側 or '{}')}
    if 結果 and 結果 != 'success':
        steps[途中] = {'outcome': 'failure'}
    return steps


def main():
    if '--self' in sys.argv:
        return 自己検査()
    # ★集める仕事と保存する仕事を分けた（2026-12-28）。集める側の段の結果は ATSUME、その仕事全体の結果は ATSUME_KEKKA で届く
    steps = 合わせる(os.environ.get('STEPS'), os.environ.get('ATSUME'), os.environ.get('ATSUME_KEKKA'))
    表 = {**名前の表(open(WF, encoding='utf-8').read()), 途中: '集める仕事が途中で止まった'}
    文 = 知らせの文(steps, 表)
    if 文:
        print('::error::' + 文)
        return 1
    print('この仕事の資料は、すべて取り込めました（%d 段）' % len(steps or {}))
    return 0


def 自己検査():
    wf = ('      - name: 行政案内を集める\n        id: kb\n        continue-on-error: true\n'
          '      - name: 人口の移り変わりを作る\n        id: jinko\n        continue-on-error: true\n')
    表 = 名前の表(wf)
    試し = [
        ('全部取れた', {'kb': {'outcome': 'success'}, 'jinko': {'outcome': 'success'}}, []),
        ('前の表に無かった段（人口）の失敗も拾う', {'kb': {'outcome': 'success'}, 'jinko': {'outcome': 'failure'}}, ['人口の移り変わりを作る']),
        ('時間切れ（取り消し）も拾う', {'kb': {'outcome': 'cancelled'}}, ['行政案内を集める']),
        ('動かなかった段（skipped）は数えない', {'kb': {'outcome': 'skipped'}}, []),
    ]
    落 = 0
    for 名, steps, 期待 in 試し:
        got = 落ちた段(steps, 表)
        ok = got == 期待
        落 += 0 if ok else 1
        print(('合格' if ok else '不合格') + '｜' + 名 + ('' if ok else '｜実際: %s' % got))
    成, 敗 = {'outcome': 'success'}, {'outcome': 'failure'}
    for 名, steps, 有, 無 in [
        ('保存も取り込みも成功なら知らせない', {'kb': 成, 'hozon': 成}, '', '保存'),
        ('取り込みだけの失敗は、ほかは保存済みと知らせる', {'kb': 敗, 'hozon': 成}, '（ほかの資料は保存済み）', '保存できません'),
        ('保存の失敗は、公開に届いていないと知らせる', {'kb': 成, 'hozon': 敗}, '1つも公開に届いていません', '保存済み'),
        ('一部だけ残した時は、保存の道具が書いた理由を知らせる', {'kb': 成, 'hozon': {'outcome': 'failure', 'outputs': {'bun': '前のまま残した資料: a.json'}}}, '前のまま残した資料: a.json', '1つも'),
        ('受け取りを断った時は、断った資料の名前も知らせる', {'uketoru': {'outcome': 'failure', 'outputs': {'bun': '断った物: a.json'}}, 'hozon': 成}, '断った物: a.json', '1つも'),
        ('両方の失敗でも、保存済みと言わない', {'kb': 敗, 'hozon': 敗}, '行政案内を集める', '保存済み'),
    ]:
        文 = 知らせの文(steps, 表)
        ok = 有 in 文 and 無 not in 文 and bool(文) == bool(有)
        落 += 0 if ok else 1
        print(('合格' if ok else '不合格') + '｜' + 名 + ('' if ok else '｜実際: ' + 文))
    for 名, 集, 結, 期待 in [
        ('集める仕事の失敗も、保存する仕事の知らせに出る', '{"jinko":{"outcome":"failure"}}', 'success', ['jinko']),
        ('集める仕事が時間切れで、結果が届かなくても知らせる', '', 'cancelled', [途中]),
        ('集める仕事が成功なら何も足さない', '{"jinko":{"outcome":"success"}}', 'success', []),
    ]:
        got = 落ちた段(合わせる('{"hozon":{"outcome":"success"}}', 集, 結), {})
        落 += 0 if got == 期待 else 1
        print(('合格' if got == 期待 else '不合格') + '｜' + 名)
    # 本物のワークフローで、続けて失敗しても進む段（continue-on-error）全部に名前が引けるか
    text = open(WF, encoding='utf-8').read()
    表 = 名前の表(text)
    ids = re.findall(r'\n\s+id:\s*([A-Za-z0-9_-]+)\s*\n\s+continue-on-error:\s*true', text)
    無名 = [i for i in ids if i not in 表]
    ok = len(ids) >= 26 and not 無名
    落 += 0 if ok else 1
    print(('合格' if ok else '不合格') + '｜本物のワークフローの %d 段すべてに日本語の名前が引ける' % len(ids) + ('' if ok else '｜名前なし: %s' % 無名))
    print('全部合格' if not 落 else '不合格 %d 件' % 落)
    return 1 if 落 else 0


if __name__ == '__main__':
    sys.exit(main())
