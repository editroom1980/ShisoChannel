#!/usr/bin/env python3
# 週1回の更新で、「集める仕事」から「保存する仕事」へ資料を渡す道具（2026-12-28 安全の点検 18番）。
#   前は、外の部品（pip）を入れて外のサイトを読む仕事が、そのまま公開サイトへ書き込む権限も持っていた。
#   部品に悪いものが混じると、公開サイトを丸ごと書き換えられる形だった。
#   今は、集める仕事は読むだけ。保存する仕事は、下の一覧にある資料だけを、中身を確かめてから受け取る。
# 使い方（ワークフローの中）
#   python3 scripts/uketoru.py --ichiran build            一覧の名前を1行で出す（番号を伏せる段・git add に渡す）
#   python3 scripts/uketoru.py --matomeru build okuri     集める仕事：一覧の物だけを okuri/ に写す
#   python3 scripts/uketoru.py --uketoru build okuri      保存する仕事：確かめて、置き場に写す。断った物があれば終了1
#   python3 scripts/uketoru.py --self                     自己検査
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

根 = Path(__file__).resolve().parent.parent
台帳 = 'data_src/kensuu.json'
一覧 = {
    'kb': ['shiso_kb.json', 台帳],
    'build': ['shiso_%s.json' % x for x in (
        'kanko gomi reiki pdf shisetsu bunka iryo jinko koho yosan matsuri faq gikai bunkazai gakko gyousei kihon '
        'bus gikaidayori shinbyoin josei soudan kokyo access tesuryo').split()] + ['shiryo_ichiran.json', 台帳],
}
# 画像の置き場 → (名前の形, その画像を指している資料)
画像 = {'build': {'gomi_cal': (re.compile(r'no\d{1,3}(?:-\d{1,2})?_\d{1,2}\.png'), 'shiso_gomi.json'),
                 'bus_cal': (re.compile(r'bus_\d{1,3}\.png'), 'shiso_bus.json')}}
上限 = 60 * 1024 * 1024    # 1つの資料の大きさ（いま一番大きい物の3倍ほど）


def 名前たち(組, 所):
    """一覧の名前と、所/ にある画像の名前（形が合う物だけ）"""
    出 = list(一覧[組])
    for 夾, (形, _) in 画像.get(組, {}).items():
        if (所 / 夾).is_dir() and not (所 / 夾).is_symlink():
            出 += ['%s/%s' % (夾, x.name) for x in sorted((所 / 夾).iterdir()) if 形.fullmatch(x.name)]
    return 出


def 形の違う画像(組, 所):
    """画像の置き場にあるのに、名前の形が合わず渡されない物（形の決め方が狭すぎた時に気づくため。2026-12-28 検品で枝番の8枚が漏れていた）"""
    return ['%s/%s' % (夾, x.name) for 夾, (形, _) in 画像.get(組, {}).items() if (所 / 夾).is_dir()
            for x in sorted((所 / 夾).iterdir()) if not 形.fullmatch(x.name)]


def 断る訳(名, 元, 先, 届いた=()):
    """受け取ってよければ空の文字"""
    if 元.is_symlink() or not 元.is_file():
        return 'ふつうのファイルではない'
    if 元.stat().st_size > 上限:
        return '大きすぎる'
    中 = 元.read_bytes()
    if 名.endswith('.png'):
        return '' if 中[:8] == b'\x89PNG\r\n\x1a\n' and b'IEND' in 中[-12:] else '画像の形ではない'
    try:
        今 = json.loads(中.decode('utf-8'))
    except ValueError:
        return '資料の形が壊れている'
    前 = json.loads(先.read_text(encoding='utf-8')) if 先.is_file() else None
    if 前 is not None and type(今) is not type(前):
        return '資料の形が前と違う'
    夾 = {資: 夾 for 組の画像 in 画像.values() for 夾, (_, 資) in 組の画像.items()}.get(名)
    if 夾 and not set(re.findall(夾 + r'/[^"]+', 中.decode('utf-8'))) <= set(届いた):
        return '指している画像がそろっていない'    # 資料だけ新しくなると、画像が古いまま気づけない
    if 名 == 'shiso_iryo.json':    # 医療の番号は、集める側だけに任せず、ここでも照らす
        import build_shiso_iryo as 医
        確 = 根 / 'data_src' / 'iryo_kakunin.json'
        怪 = 医.怪しい番号(今, 前 or {}, json.loads(確.read_text(encoding='utf-8')) if 確.exists() else {})
        if 怪:
            return '医療の番号に確かめが要る'
    return ''


def まとめる(組, 所, 場=根):
    余 = 形の違う画像(組, 場)
    if 余:
        print('::warning::名前の形が合わず渡せない画像がある: ' + '・'.join(余[:5]))
    for 名 in 名前たち(組, 場):
        if (場 / 名).is_file():
            (所 / 名).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(場 / 名, 所 / 名)


def 受け取る(組, 所, 場=根):
    断, 数 = [], 0
    届いた = 名前たち(組, 所)
    for 名 in sorted(届いた, key=lambda x: x == 台帳):    # 件数の台帳は最後
        if 名 == 台帳 and 断:    # 断った資料がある時は台帳も前のまま（件数が食い違うと、次の週に正しい資料まで止まる）
            断.append(名)
            continue
        if not os.path.lexists(所 / 名):
            断.append(名 + '（届いていない）')
            continue
        親 = 画像.get(組, {}).get(名.split('/')[0], (None, ''))[1]
        訳 = '資料のほうを断ったので、画像も前のまま' if any(x.startswith(親 + '（') for x in 断 if 親) else 断る訳(名, 所 / 名, 場 / 名, 届いた)
        if 訳:
            断.append('%s（%s）' % (名, 訳))
            continue
        shutil.copyfile(所 / 名, 場 / 名)
        数 += 1
    print('受け取った物 %d' % 数)
    if 断:
        文 = '受け取らず、前のまま残した物: ' + '・'.join(断[:10])
        print('::error::' + 文)
        if os.environ.get('GITHUB_OUTPUT'):    # 最後の知らせの段（kb_failures.py）がこの文を読む
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
                f.write('bun=' + 文 + '\n')
    return 1 if 断 else 0


def 自己検査():
    落 = 0

    def 判(題, ok):
        nonlocal 落
        落 += 0 if ok else 1
        print(('合格' if ok else '不合格') + '｜' + 題)

    png = b'\x89PNG\r\n\x1a\n' + b'x' * 20 + b'IEND\xaeB`\x82'
    import build_shiso_iryo as 医道具
    医 = lambda 電: json.dumps({'更新': '2026-12-28T10:00:00+09:00', '出典': 医道具.出典文, '注意': 医道具.注意文,
                               '当番医': [{'日': '2026-12-31', '曜': '木', '医院': '甲医院', '電話': 電}],
                               '医療機関': [{'名': '甲医院', '住所': '宍粟市', '科': [], '電話': '0790-00-0001'}]}, ensure_ascii=False)
    with tempfile.TemporaryDirectory() as 台:
        def 用意(n):
            手, 場, 送 = (Path(台) / (n + x) for x in ('_te', '_ba', '_okuri'))
            for 所 in (手, 場):
                (所 / 'data_src').mkdir(parents=True), (所 / 'gomi_cal').mkdir(), (所 / 'bus_cal').mkdir()
                for 名 in 一覧['build']:
                    (所 / 名).write_text('{"a":1}')
                (所 / 'shiso_iryo.json').write_text(医('0790-00-0001'))
                (所 / 'gomi_cal/no1_1.png').write_bytes(png), (所 / 'bus_cal/bus_1.png').write_bytes(png)
                (所 / 'index.html').write_text('元')
            送.mkdir()
            return 手, 場, 送

        手, 場, 送 = 用意('A')
        (手 / 'shiso_koho.json').write_text('{"a":2}'), (手 / 'index.html').write_text('悪'), (手 / 'gomi_cal/no2_1.png').write_bytes(png), (手 / 'gomi_cal/no2-1_1.png').write_bytes(png)
        まとめる('build', 送, 手)
        判('変わった資料と新しい画像を受け取る', 受け取る('build', 送, 場) == 0 and (場 / 'shiso_koho.json').read_text() == '{"a":2}' and (場 / 'gomi_cal/no2_1.png').exists() and (場 / 'gomi_cal/no2-1_1.png').exists())
        (送 / 'index.html').write_text('悪'), (送 / '.github').mkdir(), (送 / '.github/x.yml').write_text('悪')
        (送 / 'gomi_cal/a.html').write_text('悪')
        受け取る('build', 送, 場)
        判('一覧に無い物（画面・設定）は、届いても写さない', (場 / 'index.html').read_text() == '元' and not (場 / '.github').exists() and not (場 / 'gomi_cal/a.html').exists())

        for 題, 名, 作 in [
            ('壊れた資料', 'shiso_koho.json', lambda p: p.write_text('{"a":')),
            ('形の違う資料', 'shiso_koho.json', lambda p: p.write_text('[1]')),
            ('ほかの所を指す近道', 'shiso_koho.json', lambda p: (p.unlink(), p.symlink_to('/etc/hosts'))),
            ('届いていない資料', 'shiso_koho.json', lambda p: p.unlink()),
            ('画像の足りないごみの資料', 'shiso_gomi.json', lambda p: p.write_text('{"画像":["gomi_cal/no9_1.png"]}')),
            ('画像でない画像', 'gomi_cal/no1_1.png', lambda p: p.write_text('<script>')),
            ('番号が変わった当番医', 'shiso_iryo.json', lambda p: p.write_text(医('0790-00-0009'))),
            ('市の外の番号の当番医', 'shiso_iryo.json', lambda p: p.write_text(医('0120-000-000'))),
        ]:
            手, 場, 送 = 用意(題)
            まとめる('build', 送, 手)
            前 = (場 / 名).read_bytes()
            作(送 / 名)
            (送 / 'shiso_faq.json').write_text('{"a":5}')
            判(題 + 'は断って前のまま残し、ほかは受け取る', 受け取る('build', 送, 場) == 1 and (場 / 名).read_bytes() == 前 and (場 / 'shiso_faq.json').read_text() == '{"a":5}')
        手, 場, 送 = 用意('バス')
        まとめる('build', 送, 手)
        (送 / 'shiso_bus.json').write_text('[1]'), (送 / 'bus_cal/bus_1.png').write_bytes(png + png)
        判('断ったバスの資料の画像も、前のまま残す', 受け取る('build', 送, 場) == 1 and (場 / 'bus_cal/bus_1.png').read_bytes() == png)
    for 夾, 資, 下限 in (('gomi_cal', 'shiso_gomi.json', 50), ('bus_cal', 'shiso_bus.json', 20)):
        指す = set(re.findall(夾 + r'/[^"]+', (根 / 資).read_text(encoding='utf-8')))
        判('本物の %s が指す画像 %d 枚が、全部渡る' % (資, len(指す)), len(指す) > 下限 and 指す <= set(名前たち('build', 根)) and not 形の違う画像('build', 根))
    # ワークフローの中の受け渡しの組の名前が、この一覧と合っているか
    文 = (根 / '.github/workflows/shiso-kb.yml').read_text(encoding='utf-8')
    判('一覧の組がどちらもワークフローで使われている', all('--%s %s' % (x, 組) in 文 for 組 in 一覧 for x in ('ichiran', 'matomeru', 'uketoru')))
    print('全部合格' if not 落 else '不合格 %d 件' % 落)
    return 1 if 落 else 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['--self']:
        sys.exit(自己検査())
    if len(a) == 2 and a[0] == '--ichiran':
        print(' '.join(一覧[a[1]]))
    elif len(a) == 3 and a[0] == '--matomeru':
        まとめる(a[1], Path(a[2]))
    elif len(a) == 3 and a[0] == '--uketoru':
        sys.exit(受け取る(a[1], Path(a[2])))
    else:
        sys.exit('使い方は、このファイルの頭を見る')
