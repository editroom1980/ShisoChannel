#!/usr/bin/env python3
# 資料を集める台本の「行き先の門番」（2026-12-28 安全の点検 19番）。
#   市の頁の一覧に細工されると、よそのサイトの頁や、GitHub の機械の中のファイル（file://）まで開き、
#   市の資料として公開に載せていた（手元の写しで再現）。
#   これを読み込むと、urllib で開く所すべてで、開く前と、転送された先の両方を確かめる。
# 使い方：台本の頭で  import ikisaki; ikisaki.限る('www.city.shiso.lg.jp')
#   ・決めたサイトの https だけを開く。http で書いてある決めたサイトは https に直して開く
#   ・それ以外は 行き先が違う（URLError の仲間）で断る＝台本からは「取れなかった頁」に見える
#   python3 scripts/ikisaki.py --self ：自己検査（外にはつながない）
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

_許す = set()


class 行き先が違う(urllib.error.URLError):
    pass


def 限る(*名):
    """この台本が開いてよいサイト。何度呼んでも足されていく"""
    _許す.update(x.lower() for x in 名)


def 正す(url, 許す=None):
    """開いてよい住所なら、https にそろえて返す。だめなら断る"""
    許す = _許す if 許す is None else 許す
    if any(ord(c) <= 32 or c == '\\' for c in url):
        raise 行き先が違う('住所に使えない字がある: ' + repr(url[:80]))
    p = urllib.parse.urlsplit(url)
    try:
        口 = p.port
    except ValueError:
        口 = -1
    if p.scheme not in ('https', 'http') or '@' in p.netloc or (p.hostname or '') not in 許す \
            or 口 not in (None, 443 if p.scheme == 'https' else 80):
        raise 行き先が違う('決めたサイトではないので開かない: ' + url[:120])
    return urllib.parse.urlunsplit(('https', p.hostname) + tuple(p[2:]))


def 同じサイト(url, 名):
    try:
        正す(url, {名})
        return True
    except (行き先が違う, ValueError):
        return False


class _転送の番(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, 正す(newurl))


def 開く(url, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, *, context=None):
    if isinstance(url, urllib.request.Request):
        url.full_url = 正す(url.full_url)
    else:
        url = 正す(url)
    口 = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context), _転送の番())
    return 口.open(url, data, timeout)


urllib.request.urlopen = 開く


def 自己検査():
    市 = 'www.city.shiso.lg.jp'
    落 = 0

    def 判(題, ok):
        nonlocal 落
        落 += 0 if ok else 1
        print(('合格' if ok else '不合格') + '｜' + 題)

    for u in ['https://%s/a/b.html' % 市, 'https://%s:443/' % 市, 'https://WWW.City.Shiso.lg.jp/x']:
        判('開く: ' + u, 同じサイト(u, 市))
    判('http は https に直して開く', 正す('http://%s/a.pdf?x=1' % 市, {市}) == 'https://%s/a.pdf?x=1' % 市)
    for u in ['https://%s.example/' % 市, 'https://example.com/%s/' % 市, 'file:///etc/hosts#.html', 'ftp://%s/a' % 市,
              'https://%s@example.com/' % 市, 'https://example.com\\@%s/' % 市, 'https://%s:8080/' % 市, 'https:///a.html',
              'https://%s:abc/' % 市, 'https://city.shiso.lg.jp.example.com/a.html', '/etc/hosts', '', 'https://%s/a\nb' % 市]:
        判('断る: ' + repr(u), not 同じサイト(u, 市))
    限る(市)
    for u in ['https://example.com/', 'file:///etc/hosts']:
        try:
            urllib.request.urlopen(urllib.request.Request('https://%s/' % 市) if 0 else u, timeout=1)
            判('urlopen も断る: ' + u, False)
        except 行き先が違う:
            判('urlopen も断る: ' + u, True)
    番 = _転送の番()
    元 = urllib.request.Request('https://%s/' % 市)
    try:
        番.redirect_request(元, None, 302, '', {}, 'https://example.com/')
        判('転送された先がよそなら断る', False)
    except 行き先が違う:
        判('転送された先がよそなら断る', True)
    判('決めたサイトの中の転送は通す', 番.redirect_request(元, None, 302, '', {}, 'https://%s/b.html' % 市).full_url.endswith('/b.html'))
    print('全部合格' if not 落 else '不合格 %d 件' % 落)
    return 1 if 落 else 0


if __name__ == '__main__':
    sys.exit(自己検査())
