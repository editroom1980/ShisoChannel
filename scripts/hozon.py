#!/usr/bin/env python3
# 資料の週1回の更新（.github/workflows/shiso-kb.yml）で、git add した物を保存して GitHub へ届ける（2026-12-24）。
#   前は保存の段に直接 `for i in 1 2 3; do git pull --rebase && git push && break; sleep 10; done` と書いていた。
#   ・件数の台帳（data_src/kensuu.json）が git add に無く、変更が残っていたため git pull --rebase が毎回断られた
#   ・3回とも断られても最後の sleep が成功で終わるので、段は「成功」になり、誰も気づけなかった
#   そのため 2026-08-30 から1回も公開に届いていなかった。
#   今は、①一覧に無い変更が残っていても取り込める ②届いたかを GitHub の側と突き合わせる ③届かなければ失敗で終わる
#   ④公開中の物より大きく痩せた資料は、上書きせずに前のまま残し、失敗で知らせる。
# 使い方（ワークフローの中）: git add -A <保存する物> のあとに python3 scripts/hozon.py '<記録の言葉>'
#   python3 scripts/hozon.py --self ：自己検査（一時の置き場で試す。本物には触らない）
import json
import os
import subprocess
import sys
import tempfile
import time

待ち = [10, 30, 60]    # 断られたあと、次に試すまでの秒


痩せの割合 = 0.10    # 公開中の物からこれより減ったら、取りこぼしとみて保存しない
台帳 = 'data_src/kensuu.json'
資料の画像 = {'shiso_gomi.json': 'gomi_cal', 'shiso_bus.json': 'bus_cal'}
日で入れ替わる = {('shiso_iryo.json', '当番医')}    # 毎月入れ替わり、件数も増減する物は比べない


def 大きさ(名, d):
    """いちばん外の欄ごとに (数, 字数)。並びだけの資料は1つの欄とみる"""
    欄 = d if isinstance(d, dict) else {'全体': d}
    return {k: (len(v), len(json.dumps(v, ensure_ascii=False))) for k, v in 欄.items()
            if isinstance(v, (list, dict)) and v and (os.path.basename(名), k) not in 日で入れ替わる}


def 痩せた所(名, 前の文, 今の文):
    try:
        前 = 大きさ(名, json.loads(前の文))
    except ValueError:
        return []            # 前の物が無いか読めない＝比べようがない
    try:
        今 = 大きさ(名, json.loads(今の文))
    except ValueError:
        return ['読めない形になった']
    出 = []
    for k, (数, 字) in 前.items():
        今数, 今字 = 今.get(k, (0, 0))
        if 数 >= 20 and 今数 < 数 * (1 - 痩せの割合):
            出.append('%s %d→%d件' % (k, 数, 今数))
        elif 字 >= 1000 and 今字 < 字 * (1 - 痩せの割合):
            出.append('%s %d→%d字' % (k, 字, 今字))
        elif not 今数:
            出.append('%s が消えた' % k)
    return 出


def git(*a, 場所=None):
    r = subprocess.run(['git', '-c', 'core.quotepath=false', *a], cwd=場所, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def 知らせ(文):
    print('::error::' + 文)
    先 = os.environ.get('GITHUB_OUTPUT')    # 最後の知らせの段（kb_failures.py）がこの文を読む
    if 先:
        with open(先, 'a', encoding='utf-8') as f:
            f.write('bun=' + 文 + '\n')
    return 1


def 保存する(言葉, 場所=None, 待ち=待ち):
    g = lambda *a: git(*a, 場所=場所)
    痩せ = []
    for 名 in g('diff', '--cached', '--name-only', '--diff-filter=M')[1].splitlines():
        if 名.endswith('.json'):
            所 = 痩せた所(名, g('show', 'HEAD:' + 名)[1], g('show', ':' + 名)[1])
            if 所:
                g('reset', '-q', 'HEAD', '--', 名)
                痩せ.append('%s（%s）' % (名, '、'.join(所[:3])))
                if 名 in 資料の画像:    # 資料を前のまま残すなら、画像も前のまま（食い違うと、別の頁の時刻表が出る）
                    g('reset', '-q', 'HEAD', '--', 資料の画像[名])
    if 痩せ:    # 件数の台帳も前のまま（公開中の資料と台帳の件数が食い違うと、次の週に正しい資料まで止まる）
        g('reset', '-q', 'HEAD', '--', 台帳)
    結 = 届ける(言葉, g, 待ち)
    if 痩せ and not 結:
        return 知らせ('公開中の物より大きく減ったので、前のまま残した資料: ' + '・'.join(痩せ))
    return 結


def 届ける(言葉, g, 待ち):
    if g('diff', '--cached', '--quiet')[0] == 0:
        print('変化なし')
        return 0
    g('config', 'user.name', 'github-actions[bot]')
    g('config', 'user.email', 'github-actions[bot]@users.noreply.github.com')
    番, 文 = g('commit', '-m', 言葉)
    if 番:
        return 知らせ('保存の記録を作れませんでした: ' + 文[-300:].replace('\n', ' / '))
    残り = g('diff', '--name-only')[1].splitlines()
    if 残り:
        print('::warning::保存の一覧に無いので保存しなかった変更: ' + '・'.join(残り[:10]))
    for i in range(len(待ち) + 1):
        # --autostash：一覧に無い変更をいったんよけて取り込む（残っていても断られない）
        番, 文 = g('pull', '--rebase', '--autostash', 'origin', 'main')
        if 番:
            g('rebase', '--abort')
        else:
            番, 文 = g('push', 'origin', 'HEAD:main')
        if not 番:
            # 「送れた」を信じず、GitHub の側にこの記録があるかを見る
            g('fetch', 'origin', 'main')
            if g('merge-base', '--is-ancestor', 'HEAD', 'FETCH_HEAD')[0] == 0:
                print('保存して GitHub に届きました: ' + g('log', '-1', '--format=%h %s')[1])
                return 0
            文 = '送ったのに、GitHub の側に記録がない'
        print('%d回目は届きませんでした: %s' % (i + 1, 文[-300:].replace('\n', ' / ')))
        if i < len(待ち):
            time.sleep(待ち[i])
    return 知らせ('保存できませんでした。取り直した資料は1つも公開に届いていません')


def 自己検査():
    落 = 0
    並 = lambda n: json.dumps({'項目': [{'題': 'あ' * 20, 'n': i} for i in range(n)]}, ensure_ascii=False)
    with tempfile.TemporaryDirectory() as 台:
        def 書く(所, 名, 中):
            with open(os.path.join(所, 名), 'w', encoding='utf-8') as f:
                f.write(中)

        def 用意(名):
            元, 手, 他 = (os.path.join(台, 名 + x) for x in ('_moto.git', '_te', '_hoka'))
            git('init', '-q', '--bare', '-b', 'main', 元)
            git('clone', '-q', 元, 他)
            git('config', 'user.name', 't', 場所=他), git('config', 'user.email', 't@example.com', 場所=他)
            git('checkout', '-q', '-b', 'main', 場所=他)
            for f in ('a.json', 'daicho.json', 'news.json'):
                書く(他, f, '1\n')
            git('add', '-A', 場所=他), git('commit', '-qm', '初め', 場所=他), git('push', '-q', 'origin', 'main', 場所=他)
            git('clone', '-q', '--depth', '1', 'file://' + 元, 手)    # 本番の自動更新と同じ、浅い写し
            return 元, 手, 他

        def ほかが送る(他, 名, 中):
            書く(他, 名, 中)
            git('commit', '-qam', 'お知らせ', 場所=他), git('push', '-q', 'origin', 'main', 場所=他)

        def 判(題, ok):
            nonlocal 落
            落 += 0 if ok else 1
            print(('合格' if ok else '不合格') + '｜' + 題)

        中身 = lambda 元, 名: git('show', 'main:' + 名, 場所=元)[1]

        元, 手, 他 = 用意('A')
        判('変わっていなければ何もしないで成功', 保存する('x', 手, []) == 0 and git('rev-list', '--count', 'main', 場所=元)[1] == '1')

        元, 手, 他 = 用意('B')
        書く(手, 'a.json', '2\n'), 書く(手, 'daicho.json', '2\n'), git('add', 'a.json', 場所=手)
        ほかが送る(他, 'news.json', '2\n')
        番 = 保存する('x', 手, [])
        判('一覧に無い変更が残り、途中でお知らせの更新が入っても届く', 番 == 0 and 中身(元, 'a.json') == '2' and 中身(元, 'news.json') == '2')
        判('一覧に無い変更は、保存せず手元に残す', 中身(元, 'daicho.json') == '1' and git('diff', '--name-only', 場所=手)[1] == 'daicho.json')

        元, 手, 他 = 用意('C')
        書く(手, 'a.json', '2\n'), git('add', 'a.json', 場所=手)
        ほかが送る(他, 'a.json', '3\n')
        番 = 保存する('x', 手, [0])
        判('同じ所を別の人が直していたら、上書きせず失敗で終わる', 番 == 1 and 中身(元, 'a.json') == '3')

        元, 手, 他 = 用意('G')
        git('checkout', '-q', '--detach', 場所=手)
        書く(手, 'a.json', '2\n'), git('add', 'a.json', 場所=手)
        ほかが送る(他, 'news.json', '2\n')
        判('枝でなく版の番号から始めた時（保存する仕事）も届く', 保存する('x', 手, []) == 0 and 中身(元, 'a.json') == '2' and 中身(元, 'news.json') == '2')

        元, 手, 他 = 用意('D')
        書く(手, 'a.json', '2\n'), git('add', 'a.json', 場所=手)
        関 = os.path.join(元, 'hooks', 'pre-receive')
        書く(os.path.dirname(関), 'pre-receive', '#!/bin/sh\nexit 1\n'), os.chmod(関, 0o755)
        判('GitHub が受け取らなければ、失敗で終わる', 保存する('x', 手, [0]) == 1 and 中身(元, 'a.json') == '1')
        元, 手, 他 = 用意('F')
        for 所 in (他, 手):
            os.makedirs(os.path.join(所, 'data_src'), exist_ok=True)
        書く(他, 台帳, '1\n'), git('add', 台帳, 場所=他), ほかが送る(他, 'a.json', 並(100)), git('pull', '-q', 'origin', 'main', 場所=手)
        書く(手, 台帳, '2\n'), 書く(手, 'a.json', 並(95)), git('add', 'a.json', 台帳, 場所=手)
        判('資料が通れば、件数の台帳も一緒に届く', 保存する('x', 手, []) == 0 and 中身(元, 台帳) == '2')
        書く(手, 台帳, '3\n'), 書く(手, 'a.json', 並(50)), 書く(手, 'news.json', '3\n'), git('add', 'a.json', 'news.json', 台帳, 場所=手)
        判('資料を前のまま残した時は、台帳も前のまま残す', 保存する('x', 手, []) == 1 and 中身(元, 台帳) == '2' and 中身(元, 'news.json') == '3')

        元, 手, 他 = 用意('E')
        大, 小 = {'頁': [{'n': i} for i in range(74)], '便数': {'a': 1}}, {'頁': [{'n': i} for i in range(32)]}
        ほかが送る(他, 'a.json', json.dumps(大)), git('pull', '-q', 'origin', 'main', 場所=手)
        書く(手, 'a.json', json.dumps(小)), 書く(手, 'news.json', '2\n'), git('add', 'a.json', 'news.json', 場所=手)
        番 = 保存する('x', 手, [])
        判('大きく痩せた資料は前のまま残し、ほかは保存して、失敗で知らせる',
          番 == 1 and json.loads(中身(元, 'a.json')) == 大 and 中身(元, 'news.json') == '2')

    番医 = lambda n: json.dumps({'当番医': [{'日': str(i)} for i in range(n)], '医療機関': [1, 2]}, ensure_ascii=False)
    判('少しの減り（100→95件）は通す', not 痩せた所('b.json', 並(100), 並(95)))
    判('1割を超える減り（100→85件）は止める', 痩せた所('b.json', 並(100), 並(85)))
    判('当番医は月で件数が変わるので、減っても通す（27→12件）', not 痩せた所('shiso_iryo.json', 番医(27), 番医(12)))
    判('医療機関が空になったら止める', 痩せた所('shiso_iryo.json', 番医(27), '{"当番医":[1],"医療機関":[]}'))
    判('壊れた形は止める', 痩せた所('b.json', 並(100), '{"項目":['))
    print('全部合格' if not 落 else '不合格 %d 件' % 落)
    return 1 if 落 else 0


if __name__ == '__main__':
    if '--self' in sys.argv:
        sys.exit(自己検査())
    sys.exit(保存する(sys.argv[1]))
