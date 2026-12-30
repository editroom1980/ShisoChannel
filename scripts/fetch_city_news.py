#!/usr/bin/env python3
# 宍粟市の「お知らせ・イベント」を集めて city_news.json を作る。
# GitHub Actions (.github/workflows/city-news.yml) が30分ごとに実行し、変化があればコミットする。
#
# 出典（2026-08-16 ユーザー承認。市内で行われる催しを多めに、行政の募集は少なめに）:
#   1. 宍粟市公式サイト 新着JSON      https://www.city.shiso.lg.jp/index.update.json
#   2. 宍粟市公式サイト カレンダー    https://www.city.shiso.lg.jp/calendar.json（開催日と会場つき）
#   3. 山崎文化会館                   https://yamabun.org/（投稿の日付＝開催日）
#   4. （外した）しそう森林王国観光協会の「宍粟市のイベント情報！！」の表
#      2026-12-05：ページが無くなり（404）、代わりのページも無いので外した（依頼者承認・点検 D-08）。
#      関数 観光協会() は、ページが戻った時のために残してある（呼んでいない）
#   5. 市内の小中学校（edumap）       各校の「主な年間行事」。誰でも見に行ける行事だけ
#
# 並び順は、市の「重要」を先頭に（最大3件）、次に「開催日が近い催し」、市のくらしは2件分の枠を取っておく。
# 募集は残りの枠に最大2件まで（2026-12-05 点検 D-06：催しだけで12件が埋まり、重要・くらしが8月16日から一度も出ていなかった）。
#
# 2026-12-30 総点検 D2-04・07〜11・13 の直し
#   ・題の中の日が過ぎた知らせは出さない。日の無い「重要」は、載ってから30日で先頭から外す（下の 終わった・先頭に置くか）
#   ・市と会館が同じ催しを違う題で載せたら1件に。同じ題でも日が違えば別の催し（下の 同じ催しか）
#   ・開催中の催しは「【1/31まで】…」の形で出す（最大2件）。会館の休館は「くらし」で、終わる日まで
#   ・1件だけ形が崩れていたら、その件だけ飛ばす。出典が丸ごと取れない回は、その出典の前回の物を残す
#   ・中身が同じなら書かない（1日1回だけは、動いている印として書く）＝ updated は「最後に書いた時刻」で、最後に見に行った時刻ではない
#
# 書かずに失敗で終わる時（点検 D-07）：集めた件数が0件、または前回6件以上あったのに3件未満に減った時。
#   空や痩せたお知らせで上書きしない（新しく開いた端末にサンプルが出てしまうため）。終了コード 1。
# 書いたうえで知らせる時（点検 D-08）：ある出典が3日以上続けて0件（取れない・空）の時。終了コード 2。
#   出典ごとの件数と「0件が始まった日」は city_news.json の sources に残す（アプリは読まない）。
import json
import os
import re
import sys
import unicodedata
import urllib.request
from datetime import date, datetime, timezone, timedelta

CITY = 'https://www.city.shiso.lg.jp'
HALL = 'https://yamabun.org'
KANKO = ('https://shiso.or.jp/recommended_spots/'
         '%E5%AE%8D%E7%B2%9F%E5%B8%82%E3%81%AE%E3%82%A4%E3%83%99%E3%83%B3%E3%83%88%E6%83%85%E5%A0%B1%EF%BC%81%EF%BC%81-2')
HEADERS = {'User-Agent': 'ShisoChanNET-newsbot/1.0 (+https://shisochan.net)'}
JST = timezone(timedelta(hours=9))
MAX_ITEMS = 12
MAX_BOSHU = 2          # 行政の募集はここまで（多すぎると催しが埋もれる）
MAX_JUYO = 3           # 市の「重要」は先頭に。ただし催しが全部押し出されないようにここまで
MAX_KAISAICHU = 2      # 開催中（何日も続く催し）はここまで（長い展示が先頭をふさがないように）
KIKAN_MAX = 120        # これより長い期間の物は、催しではなく通年の案内とみなして出さない（日）
JIKOKU_DAYS = 3        # 「1月19日午前9時から」のように時刻から始まる「重要」を、その日の後も先頭に置く日数（その日で終わる物も、続く物もあるため）
JUYO_DAYS = 30         # 日の書いていない「重要」を先頭に置いておく日数
MAX_KURASHI = 2        # 市のくらしのために取っておく枠（催しが多くても、ここまでは必ず出す）
ALARM_DAYS = 3         # 出典がこの日数続けて0件なら知らせる
NO_ALARM = ('学校',)   # 学校の行事は冬などに本当に0件の時期があるので、0件でも知らせない

# 市の新着から拾う区分
SECTIONS = {'/kurashi/': 'くらし', '/event/': 'イベント',
            '/boshujoho/': '募集', '/important/': '重要'}
EXCLUDE_KEYWORDS = ['指定管理者']      # 事業者向けの調達は市民向けでないので出さない

# 市内の小中学校（2026-08-16 に実在を確認した14校）
SCHOOLS = ['yamasaki-es', 'yamasakinishi-es', 'yamasakiminami-es', 'harimaichinomiya-es',
           'ichinomiyakita-es', 'haga-es', 'chikusa-es',
           'yamasakinishi-jhs', 'yamasakiminami-jhs', 'yamasakihigashi-jhs',
           'ichinomiyakita-jhs', 'ichinomiyaminami-jhs', 'haga-jhs', 'chikusa-jhs']
# 学校の行事のうち、外の人が見に行ける・地域の話題になるものだけ
SCHOOL_OK = ['運動会', '体育大会', '体育祭', '文化祭', '学習発表会', '発表会',
             '音楽会', '合唱', '大会', 'オープンスクール']
SCHOOL_NG = ['テスト', '面談', '懇談', '家庭訪問', '健康診断', '身体測定', '集金',
             '引き渡し', '避難訓練', '始業式', '終業式', '入学式', '卒業式', '修了式',
             '参観', '進路説明', '内科検診', '歯科検診']
# 会館の催しのうち、内輪の会合は出さない（誰でも行けるものだけ）
HALL_NG = ['総会', '講習', '研修', '部会', '協議会', '連絡会', '会議', '説明会']
# 会館の投稿のうち、催しではない物（「休館のお知らせ」「文化祭の様子」など）
HALL_催しでない = ['お知らせ', '様子', '休館']
HALL_知らせの分類 = [2]    # 会館のサイトの分類「お知らせ」。これだけが付いた投稿は催しではない（催しには 3 主催・4 ホール催し物 が付く）


# 題・会場はここまで。行き先は出典ごとに決めたサイトだけ（2026-12-24 安全の点検。取り込み元が書き換えられても、
# 長すぎる題でアプリが固まる・よそのサイトへ飛ばされる、が起きないように。画面側の _newsClean と同じ決まり）
TITLE_MAX = 80
行き先 = {'宍粟市公式サイト': r'www\.city\.shiso\.lg\.jp', '山崎文化会館': r'(?:www\.)?yamabun\.org', '学校': r'city-shiso-[a-z0-9-]+\.edumap\.jp'}


def 短く(s, n=TITLE_MAX):
    s = str(s or '')
    return s if len(s) <= n else s[:n - 1] + '…'


def 行き先を確かめる(url, 出典):
    """決めたサイトの https の住所だけを通す。違えば空（題だけを出す）"""
    url = re.sub(r'^http://', 'https://', str(url or ''))   # 同じサイトの古い書き方（http）は https で開く
    名 = 行き先.get(出典) or 行き先['学校']
    return url if len(url) <= 1000 and re.match(r'https://' + 名 + r'(?:/[^\s\\<>"]*)?\Z', url) else ''


def 取る(url, timeout=30):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'ignore')


def 取るJSON(url):
    return json.loads(取る(url))


def 平文(s):
    """HTMLのタグを外して、全角の数字や記号を半角に揃える"""
    s = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', s)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = (s.replace('&nbsp;', ' ').replace('&amp;', '&')
          .replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"'))
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', s)).strip()


def 題を整える(題, 開催日):
    """題の中の日付は、前に付ける開催日と重なるので落とす（画面が読みやすくなる）"""
    題 = re.sub(r'^\s*\d{1,2}\s*[/月]\s*\d{1,2}日?\s*[:：]?\s*', '', 題)
    題 = re.sub(r'\s*\d{1,2}月\d{1,2}日\s*$', '', 題)
    題 = re.sub(r'\s+', ' ', 題).strip()
    return '%d/%d %s' % (開催日.month, 開催日.day, 題)


日付の形 = re.compile(
    r'(?:(?:令和(?P<令>\d{1,2})|(?P<西>20\d\d))年)?(?P<月>\d{1,2})月(?P<日>\d{1,2})日(?:\([^)]{1,6}\))?')
続きの日 = re.compile(r'(?<![\d第])(\d{1,2})日(?![間目分以])(?:\([^)]{1,6}\))?')       # 「1月19日・20日」「19日から25日」の後ろの日
始まりの言葉 = re.compile(     # 日付のすぐ後ろにこれがあれば、その日から始まる物（過ぎても終わりではない）
    r'\s*(?P<時>(?:午前|午後|正午)?\s*(?:\d{1,2}(?:時(?:半|\d{1,2}分)?|:\d\d))?)\s*'
    r'(?:(?:から|より|[~〜])(?!\s*(?:午前|午後|正午|翌|深夜|(?:約|同|およそ)?\d{1,2}(?:時|:)))|以降|以後|に?(?:変わ|変更し|改定|改正|開始|始ま|スタート|再開|開設|施行|適用|切り?替))')
災害の言葉 = re.compile(r'\s*(?:未明|早朝|朝|昼|夕方|夜|深夜)?(?:の|に|に発生した|発生の)?\s*(?:発生|豪雨|大雨|台風|地震|大雪|暴風|災害|火災|土砂|事故)')     # 「8月10日の大雨の支援」の日付は、いつの災害かを言っているだけ


def 日付たち(文, 出た日):
    """文の中の日付を [(日, 印)] で返す。印は 0＝その日の物、1＝その日の時刻から始まる物、2＝その日から始まる物。年が書いていなければ、載った日に一番近い年とみる"""
    文 = unicodedata.normalize('NFKC', str(文 or ''))
    見 = list(日付の形.finditer(文))
    印 = lambda m: 0 if not m else 1 if m['時'].strip() else 2
    出 = []
    for i, m in enumerate(見):
        if 災害の言葉.match(文, m.end()):
            continue
        月, 日 = int(m['月']), int(m['日'])
        年 = 2018 + int(m['令']) if m['令'] else int(m['西']) if m['西'] else None
        候 = []
        for y in ([年] if 年 else [出た日.year - 1, 出た日.year, 出た日.year + 1]):
            try:
                候.append(date(y, 月, 日))
            except ValueError:
                pass
        if not 候:
            continue
        d = min(候, key=lambda x: abs((x - 出た日).days))
        始 = 始まりの言葉.match(文, m.end())
        区 = 文[m.end():見[i + 1].start() if i + 1 < len(見) else len(文)]      # 次の「◯月◯日」までに出てくる「◯日」は、同じ月の日
        続 = []
        for n in 続きの日.finditer(区):
            try:
                続.append((d.replace(day=int(n[1])), 印(始まりの言葉.match(区, n.end()))))
            except ValueError:
                pass
        続 = [x for x in 続 if x[0] > d]
        if re.search(r'翌(?:日|朝|午前|\d{1,2}(?:時|:))', 区):       # 「19日午後11時から翌5時」
            続.append((d + timedelta(days=1), 0))
        次が日付 = i + 1 < len(見) and len(区) <= 24      # 「1月19日から1月25日」「12月29日(火)から翌年1月3日」
        出.append((d, 0 if 続 or 次が日付 else 印(始)))
        出 += 続
    return 出


def 用件の日(題, 出た日):
    """題の中の一番後の日。載った日とそれより前の日付は、用件の日とは言い切れないのでみない（当日の通行止めなど）。無ければ None"""
    後 = [x for x in 日付たち(題, 出た日) if x[0] > 出た日]
    return max(後) if 後 else None


def 終わった(題, 出た日, 今日):
    """「1月19日 放送停止」は1月20日から終わり。「1月19日から」は始まりの日なので、終わったとはみない。迷う物は消さない"""
    x = 用件の日(題, 出た日)
    return bool(x and not x[1] and x[0] < 今日)


def 先頭に置くか(題, 出た日, 今日):
    """「重要」を先頭に置いてよいか。用件の日がまだなら置く。日が無ければ、載ってから JUYO_DAYS 日まで"""
    x = 用件の日(題, 出た日)
    return (今日 - (x[0] if x else 出た日)).days <= (JUYO_DAYS if not x else (0, JIKOKU_DAYS, JUYO_DAYS)[x[1]])


def 芯(題):
    """同じ催しかを比べるための、題の骨。日付・年・記号と、学校ごとに割れる書き方を外す"""
    題 = 日付の形.sub('', unicodedata.normalize('NFKC', str(題 or '')))
    題 = 続きの日.sub('', 題)
    題 = re.sub(r'(?:令和\d{1,2}|(?<!\d)20\d\d(?!\d))年?度?', '', 題)
    題 = re.sub(r'中学校|中学|小学校|競走|[^\w]|_', '', 題)
    return 題.lower()


def 場所が合う(甲, 乙):
    甲, 乙 = (re.sub(r'\s', '', unicodedata.normalize('NFKC', x or '')) for x in (甲, 乙))
    return bool(甲 and 乙) and (甲 in 乙 or 乙 in 甲)


def 同じ催しか(甲, 乙):
    """甲・乙は集めた1件。同じ題でも日が違えば別の催し（ピアノ発表会 3/21 と 3/27）。
    違う出典どうしは、日と会場が同じで題の頭がそろっていれば同じとみる（市と会館で題の書き方が少し違うため）"""
    a, b = 芯(甲['title']), 芯(乙['title'])
    if not a or not b:
        return False
    if any(bool(re.search(k, 甲['title'])) != bool(re.search(k, 乙['title'])) for k in ('中止', '延期', '順延', '変更', '見合わせ', '取りやめ|取り止め', '休止')):
        return False                                     # 「祝典は中止します」を、祝典の案内に吸い込ませない
    頭 = os.path.commonprefix([a, b])
    似 = a == b or len(頭) >= min(8, len(a), len(b)) >= 4
    if 甲.get('when') and 乙.get('when'):
        if 甲['when'] == 乙['when']:
            所 = 場所が合う(甲.get('place'), 乙.get('place'))
            return (a == b and (所 or not (甲.get('place') and 乙.get('place')))) or (似 and 所 and 甲['src'] != 乙['src'])
        # 市や地区の大会は、学校ごとに1日目・2日目と書き方が割れる。近い日なら1つにする
        日差 = abs((date.fromisoformat(甲['when']) - date.fromisoformat(乙['when'])).days)
        return a == b and 甲['tag'] == 乙['tag'] == '学校' and not 甲.get('place') and not 乙.get('place') and 日差 <= 7
    if not 甲.get('when') and not 乙.get('when'):
        素 = lambda x: re.sub(r'[^\w]|_', '', unicodedata.normalize('NFKC', x['title']))
        return 素(甲) == 素(乙)          # 日付や学校の名も含めて同じ物だけ（「断水 1月19日」と「断水 1月26日」、小学校と中学校の休校は別）
    日, 無 = (甲, 乙) if 甲.get('when') else (乙, 甲)      # 市の新着（日が無い）と、暦の催し
    if a != b or 無['tag'] != 'イベント':                 # 「重要」「くらし」は、催しと題が似ていても別の知らせ（交通規制など）
        return False
    書 = [x[0].isoformat() for x in 日付たち(無['title'], date.fromisoformat(日['when']))]
    return not 書 or 日['when'] in 書


def 一件ずつ(行たち, 関数, 名):
    """形の崩れた件だけを飛ばす。半分以上が崩れていたら、形そのものが変わったとみて取れなかった扱いにする"""
    if not isinstance(行たち, list):
        raise ValueError('一覧の形が変わった')
    出, 壊 = [], 0
    for x in 行たち:
        try:
            r = 関数(x)
        except Exception as e:
            壊 += 1
            print('  ! %s：形の崩れた1件を飛ばした（%s: %s）' % (名, type(e).__name__, e))
            continue
        if r:
            出.append(r)
    if 壊 * 2 >= len(行たち) and 壊:
        raise ValueError('%d件のうち%d件の形が崩れている' % (len(行たち), 壊))
    return 出


def 字(x):
    if not isinstance(x, str) or not x.strip():
        raise ValueError('題か住所が無い')
    return x


def 年度の年(月, 今日):
    """4月始まりの年度で、その月が何年になるかを決める"""
    年度 = 今日.year if 今日.month >= 4 else 今日.year - 1
    return 年度 if 月 >= 4 else 年度 + 1


# ── 1. 市の新着 ────────────────────────────────────────────────
def 市の新着():
    def 一件(it):
        url, 題 = 字(it['url']), 字(it['page_name'])
        区分 = next((v for k, v in SECTIONS.items() if k in url), None)
        if not 区分 or any(k in 題 for k in EXCLUDE_KEYWORDS):
            return None
        datetime.fromisoformat(it['publish_datetime'])
        return {'tag': 区分, 'title': 題, 'url': url, 'src': '宍粟市公式サイト',
                'ts': it['publish_datetime'], 'when': None, 'no': it['page_no']}
    return 一件ずつ(取るJSON(CITY + '/index.update.json'), 一件, '市の新着')


# ── 2. 市のカレンダー（開催日と会場つき）──────────────────────
def 市のカレンダー(今日):
    def 一件(it):
        次 = 終 = None
        for 期間 in it['date_list'] or []:
            try:
                始, 末 = (datetime.strptime(x, '%Y-%m-%d').date() for x in (期間[0], 期間[-1]))
            except Exception:
                continue
            if 始 <= 今日 <= 末 and 0 < (末 - 始).days <= KIKAN_MAX:    # 開催中（今日の分として出す）
                次, 終 = 今日, 末
                break
            if 始 >= 今日 and (次 is None or 始 < 次):
                次 = 始
        if not 次:
            return None
        所 = (it.get('event') or {}).get('event_place')
        出 = {'tag': 'イベント', 'title': 字(it['page_name']), 'url': 字(it['url']),
             'ts': None, 'when': 次.isoformat(), 'place': 所 if isinstance(所, str) else '', 'src': '宍粟市公式サイト',
             'no': 'cal%s' % it['page_no']}
        if 終:
            出['until'] = 終.isoformat()
        return 出
    return 一件ずつ(取るJSON(CITY + '/calendar.json'), 一件, '市のカレンダー')


# ── 3. 山崎文化会館（投稿の日付＝開催日）──────────────────────
def 文化会館(今日):
    def 一件(p):
        題 = 字(平文(p['title']['rendered']))
        if '(終了)' in 題 or any(k in 題 for k in HALL_NG):
            return None
        d = datetime.fromisoformat(p['date']).date()
        if any(k in 題 for k in HALL_催しでない) or p.get('categories') == HALL_知らせの分類:
            return 休館の知らせ(p, 題, 今日) if '休館' in 題 else None
        if d < 今日:
            return None
        return {'tag': '催し', 'title': 題, 'url': 字(p['link']),
                'ts': None, 'when': d.isoformat(), 'place': '山崎文化会館', 'src': '山崎文化会館', 'no': 'hall%s' % p['id']}
    return 一件ずつ(取るJSON(HALL + '/wp-json/wp/v2/posts?per_page=30&_fields=id,date,modified,title,link,categories'), 一件, '山崎文化会館')


def 休館の知らせ(p, 題, 今日):
    """投稿の日付は休館の日ではないので、本文から休みの終わりの日を読む。始まる14日前から、終わる日まで「くらし」で出す。読めなければ出さない"""
    出た日 = datetime.fromisoformat(p['modified']).date()
    if (今日 - 出た日).days > 90:
        return None
    文 = 平文(取るJSON(HALL + '/wp-json/wp/v2/posts/%d?_fields=content' % int(p['id']))['content']['rendered'])
    文 = unicodedata.normalize('NFKC', 文.split('※')[0])
    日の字 = r'(?:\d{1,2}月)?\d{1,2}日(?:\([^)]{1,6}\))?'
    文 = re.sub(日の字 + r'[^\d。月日休]{0,8}(?:\d{1,2}(?:時(?:半|\d{1,2}分)?|:\d\d))?[^\d。月日休]{0,10}(?:開館|平常|通常)', '', 文)     # 「1月5日午前9時に開館します」は休みの日ではない
    日 = 日付たち(文, 出た日)
    終 = [d for d, から in 日 if not から and d >= 出た日]
    if not 終:
        print('  ! 会館の休館の日が本文から読めないので出さない: %s' % 短く(題))
        return None
    始, 末 = min(d for d, _ in 日), max(終)
    if not (始 - timedelta(days=14) <= 今日 <= 末):
        return None
    休 = {d for d, _ in 日}      # 「1月4日、12日、18日」のような飛び飛びの休館日に「まで」を付けると、ずっと休みに見える
    続く = (末 - 始).days < len(休) or re.search(r'から|まで|[~〜]', 文)
    return {'tag': 'くらし', 'title': '山崎文化会館 %s%s' % (題, '(%d/%dまで)' % (末.month, 末.day) if 続く else ''), 'url': 字(p['link']), 'src': '山崎文化会館',
            'ts': p['modified'] + '+09:00', 'when': None, 'no': 'hall%s' % p['id']}


# ── 4. 観光協会の月ごとのイベント表（祭り・花火・味覚）────────
def 観光協会(今日):
    """「宍粟市のイベント情報！！」の表から 行事名・日時・場所 を取り出す"""
    html = 取る(KANKO)
    出 = []
    for 行 in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>', html):
        欄 = [平文(c) for c in re.findall(r'(?is)<t[dh][^>]*>(.*?)</t[dh]>', 行)]
        if len(欄) < 3 or 欄[0] in ('行事等名称', ''):
            continue
        名, 日時, 場所 = 欄[0], 欄[1], 欄[2]
        m = re.search(r'(\d{1,2})月\s*(\d{1,2})日', 日時)
        if not m:
            continue                      # 「7月中旬～」のように日が決まらないものは出さない
        月, 日 = int(m.group(1)), int(m.group(2))
        try:
            d = datetime(年度の年(月, 今日), 月, 日).date()
        except ValueError:
            continue
        if d < 今日:
            continue
        名 = re.sub(r'^【[^】]*】\s*', '', 名)          # 先頭の【波賀】などは外す
        出.append({'tag': 'イベント', 'title': 名, 'url': KANKO, 'src': 'しそう森林王国観光協会',
                   'ts': None, 'when': d.isoformat(),
                   'place': 場所.split('(')[0].strip(), 'no': 'k%s%s' % (月, 日) + 名[:6]})
    return 出


# ── 5. 市内の小中学校の年間行事 ────────────────────────────────
def 学校の控え(path=None):
    return path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', 'school_events.json')


def 学校(今日):
    """年間行事は年に数回しか変わらないので、12時間に1回だけ取りに行き、
    ふだんは控え(school_events.json)を使う。30分ごとに14校を叩かないための配慮"""
    控え = 学校の控え()
    try:
        前 = json.load(open(控え, encoding='utf-8'))
        経過 = datetime.now(JST) - datetime.fromisoformat(前['updated'])
        if 経過 < timedelta(hours=12):
            return [x for x in 前['items'] if x['when'] >= 今日.isoformat()]
    except Exception:
        pass
    出 = 学校を取りに行く(今日)
    try:
        with open(控え, 'w', encoding='utf-8') as f:
            json.dump({'updated': datetime.now(JST).isoformat(timespec='seconds'),
                       'items': 出}, f, ensure_ascii=False, indent=1)
            f.write('\n')
    except Exception as e:
        print('  ! 学校の控えを書けず: %s' % e)
    return 出


def 学校を取りに行く(今日):
    出 = []
    for 校 in SCHOOLS:
        基 = 'https://city-shiso-%s.edumap.jp' % 校
        try:
            html = 取る(基 + '/event', timeout=15)
        except Exception:
            continue
        m = re.search(r'<title>([^<]*)', html)
        校名 = re.sub(r'^[^宍]*', '', (m.group(1) if m else '')).split(' - ')[0].strip()
        校名 = 校名.replace('宍粟市立', '').replace('　', '').strip() or 校
        本文 = 平文(html)
        # 書き方は学校ごとに違う。「行事名(5/23)」と「4/18(土)行事名」の両方を拾う
        候補 = [(m.group(2), m.group(3), m.group(1)) for m in
                re.finditer(r'([^|・\s][^|・]{1,22}?)\s*[(（](\d{1,2})[/／](\d{1,2})[)）]', 本文)]
        候補 += [(m.group(1), m.group(2), m.group(4)) for m in
                 re.finditer(r'(\d{1,2})\s*[/／]\s*(\d{1,2})\s*[(（][日月火水木金土][)）]\s*([~〜～\d\s(（）)日月火水木金土/／]*)([^|\d]{2,24})', 本文)]
        for 月, 日, 名 in 候補:
            名 = re.sub(r'[(（][^)）]*$', '', 名)        # 閉じていない括弧の切れ端を落とす
            名 = 名.strip(' 、・,()（）~〜～-')
            if not any(k in 名 for k in SCHOOL_OK):
                continue
            if any(k in 名 for k in SCHOOL_NG):
                continue
            try:
                d = datetime(年度の年(int(月), 今日), int(月), int(日)).date()
            except ValueError:
                continue
            if d < 今日:
                continue
            # 市や地区の大会は複数の学校が同じ予定を書くので、1件にまとめて校名を付けない
            共通 = 名.startswith(('宍粟市', '西播', '兵庫県', '県'))
            出.append({'tag': '学校', 'title': 名 if 共通 else '%s %s' % (校名, 名),
                       'url': 基 + '/event', 'src': 校名, 'ts': None, 'when': d.isoformat(),
                       'place': '' if 共通 else 校名,
                       'no': ('t%s%s%s' % (月, 日, 名) if 共通 else 's%s%s%s' % (校, 月, 日))})
    return 出


出典の名 = {'山崎文化会館': '山崎文化会館', '市のカレンダー': '宍粟市公式サイト', '市の新着': '宍粟市公式サイト'}


def 前回の物(前, 名, 今日):
    """出典が丸ごと取れなかった回に使う、前回その出典から出した物。過ぎた催しと終わった知らせは main の側で落ちる
    （学校は school_events.json の控えがあるので、ここでは扱わない）"""
    出 = []
    for i, x in enumerate(前.get('items') or []):
        if x.get('src') != 出典の名.get(名) or (名 != '山崎文化会館' and bool(x.get('when')) != (名 == '市のカレンダー')):
            continue
        y = dict(x, no='mae%s%d' % (名, i), title=re.sub(r'^(?:【\d{1,2}/\d{1,2}まで】|\d{1,2}/\d{1,2} )', '', x['title']) if x.get('when') else x['title'])
        if y.get('until', '') >= 今日.isoformat():
            y['when'] = 今日.isoformat()
        if not y.get('when') or y['when'] >= 今日.isoformat():
            出.append(y)
    return 出


def 並べる(集め, 今日):
    """集めた物を、画面に出す順に並べて MAX_ITEMS 件にする"""
    残 = [x for x in 集め if x.get('when') or not 終わった(x['title'], datetime.fromisoformat(x['ts']).date(), 今日)]
    催し = sorted((x for x in 残 if x.get('when')), key=lambda x: (x['when'], x.get('until') or ''))    # 開催が近い順。同じ日なら1日だけの催しが先
    開催中 = [x for x in 催し if x.get('until')]
    催し = [x for x in 催し if x not in 開催中[MAX_KAISAICHU:]]
    その他 = sorted((x for x in 残 if not x.get('when')), key=lambda x: x['ts'], reverse=True)            # 新しい順
    全重要 = [x for x in その他 if x['tag'] == '重要']
    重要 = [x for x in 全重要 if 先頭に置くか(x['title'], datetime.fromisoformat(x['ts']).date(), 今日)][:MAX_JUYO]
    くらし = [x for x in その他 if x['tag'] == 'くらし']
    新着の催し = [x for x in その他 if x['tag'] == 'イベント']   # 日付の無い催しの知らせ。カレンダーの催しと重なりやすいので取り置きには入れない
    募集 = [x for x in その他 if x['tag'] == '募集'][:MAX_BOSHU]

    取り置き = くらし[:MAX_KURASHI]
    枠 = max(0, MAX_ITEMS - len(重要) - len(取り置き))
    並び = 重要 + 催し[:枠] + 取り置き
    # 催しが少ない日は、残りの枠を埋める（先頭から外した古い「重要」は最後）
    return (並び + くらし[MAX_KURASHI:] + 新着の催し + 募集 + [x for x in 全重要 if x not in 重要])[:MAX_ITEMS]


def 書く形(it):
    if it.get('when'):
        d = datetime.fromisoformat(it['when'])
        ts = it['when'] + 'T00:00:00+09:00'
        題 = 題を整える(it['title'], d)      # 「8/30 桂吉弥独演会」の形にする
        if it.get('until'):
            末 = date.fromisoformat(it['until'])
            題 = '【%d/%dまで】%s' % (末.month, 末.day, 題.split(' ', 1)[1])
    else:
        d = datetime.fromisoformat(it['ts'])
        ts = it['ts']
        題 = it['title']
    題 = 短く(題)
    url = 行き先を確かめる(it.get('url'), it.get('src', '宍粟市公式サイト'))
    if it.get('url') and not url:
        print('  ! 決めたサイトの外なので行き先を外した: %s' % 短く(it['url']))
    欄 = {'tag': it['tag'], 'title': 題, 'url': url,
          'date': '%d月%d日' % (d.month, d.day), 'ts': ts, 'src': it.get('src', '宍粟市公式サイト')}
    if it.get('when'):
        欄['when'] = it['when']                 # 開催日（アプリで「開催」と出せる）。開催中の催しは今日の日付
    if it.get('until'):
        欄['until'] = it['until']               # 開催中の催しの終わりの日
    if it.get('place'):
        欄['place'] = 短く(it['place'])
    return 欄


def 伏せて文に(data):
    """書く時の文。保存の段と同じ道具で番号を伏せてから比べる（伏せる前と比べると、毎回「変わった」になる）"""
    文 = json.dumps(data, ensure_ascii=False, indent=1) + '\n'
    import bango_fuseru as 伏
    return 伏.伏せる(文, 伏.残す物())[0] if 伏.伏せる(文, set())[1] else 文


def main():
    今 = datetime.now(JST)
    今日 = 今.date()
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'city_news.json')
    try:
        前 = json.load(open(path, encoding='utf-8'))
    except Exception:
        前 = {}
    集め = []
    件数 = {}          # 出典ごとに取れた件数（取れなかったら -1）

    def 足す(名, 関数, *引数):
        """1つの出典が落ちても、他の出典だけで作り続ける（取得もこの中で行う）"""
        try:
            取得 = 関数(*引数)
            件数[名] = len(取得)
        except Exception as e:
            取得 = 前回の物(前, 名, 今日)
            件数[名] = -1
            print('  ! %s は取得できず: %s（前回の %d 件を残す）' % (名, e, len(取得)))
        for it in 取得:
            同 = next((i for i, x in enumerate(集め) if 同じ催しか(x, it)), None)
            if 同 is None:
                集め.append(it)
            elif it.get('when') and 集め[同].get('when') and it['when'] < 集め[同]['when']:
                集め[同] = it          # 何日か続く大会は、近い方の日を残す

    # 開催日が分かる出典を先に。市の新着は日付が無いので最後（同じ催しなら日付つきを残す）
    足す('山崎文化会館', 文化会館, 今日)
    足す('市のカレンダー', 市のカレンダー, 今日)
    足す('学校', 学校, 今日)
    足す('市の新着', 市の新着)

    出 = [書く形(x) for x in 並べる(集め, 今日)]
    前の件数 = len(前.get('items') or [])
    if not 出 or (前の件数 >= 6 and len(出) < 3):
        print('::error::お知らせが %d 件しか集まらないので、書き換えずに終える（前回 %d 件・出典ごと %s）'
              % (len(出), 前の件数, json.dumps(件数, ensure_ascii=False)))
        return 1

    # 出典ごとの件数と、0件が始まった日（前回の控えから引き継ぐ）
    前の出典 = 前.get('sources') or {}
    出典 = {}
    止まり = []
    for 名, n in 件数.items():
        欄 = {'n': n}
        if n <= 0:
            始め = (前の出典.get(名) or {}).get('zero_since') or 今.isoformat(timespec='seconds')
            欄['zero_since'] = 始め
            try:
                日数 = (今 - datetime.fromisoformat(始め)).total_seconds() / 86400
            except Exception:
                日数 = 0
            if 名 not in NO_ALARM and 日数 >= ALARM_DAYS:
                止まり.append('%s（%s から%s）' % (名, 始め[:10], '取れない' if n < 0 else '0件'))
        出典[名] = 欄

    data = {
        'updated': 今.isoformat(timespec='seconds'),
        'source': '宍粟市公式サイト／山崎文化会館／市内の小中学校',
        'items': 出,
        'sources': 出典,
    }
    文 = 伏せて文に(data)
    今日はじめて = str(前.get('updated') or '')[:10] != 今日.isoformat()
    同じ = {**json.loads(文), 'updated': 0} == {**前, 'updated': 0}
    if 同じ and not 今日はじめて:
        print('前と同じなので書かない（出典ごと %s）' % json.dumps(件数, ensure_ascii=False))
    else:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(文)
        print('wrote %d items -> city_news.json （%s）出典ごと %s'
              % (len(出), '中身は同じ・1日1回の印' if 同じ else '中身が変わった', json.dumps(件数, ensure_ascii=False)))
    if 今日はじめて and os.environ.get('GITHUB_OUTPUT'):    # 1日1回だけの確かめ（気象庁の読み先）を動かす合図
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write('hajimete=1\n')
    if 止まり:
        print('::error::%d日以上続けて取れていない出典: %s（お知らせは残りの出典と前回の物で出している）' % (ALARM_DAYS, '・'.join(止まり)))
        return 2
    return 0


def 自己検査():
    """python3 scripts/fetch_city_news.py --self ：外にはつながない"""
    今日, 落 = date(2026, 12, 30), []

    def 確(名, 可):
        print('合格' if 可 else '不合格', 名)
        if not 可:
            落.append(名)

    def 知(題, 載, 札='重要', src='宍粟市公式サイト'):
        return {'tag': 札, 'title': 題, 'url': CITY + '/a.html', 'src': src, 'ts': 載 + 'T10:00:00+09:00', 'when': None, 'no': 1}

    def 催(題, 日, 所='', src='宍粟市公式サイト', 札='イベント', **k):
        return dict({'tag': 札, 'title': 題, 'url': CITY + '/a.html', 'src': src, 'ts': None, 'when': 日, 'place': 所, 'no': 1}, **k)

    def 出る(物, 日):
        return [x['title'] for x in 並べる(物, 日)]
    停 = 知('ケーブルテレビ放送停止 1月19日午前2時から4時', '2026-12-11')
    祭 = 催('冬の市', '2027-02-20')
    確('停止の知らせは、当日まで先頭', 出る([停, 祭], date(2027, 1, 19))[0] == 停['title'])
    確('停止の知らせは、次の日に消える', 出る([停, 祭], date(2027, 1, 20)) == ['冬の市'])
    確('「1月19日から」は、始まっても消えない', 出る([知('断水 1月19日から', '2026-12-11'), 祭], date(2027, 2, 1))[0] == '断水 1月19日から')
    確('「1月19日から25日」は、26日に消える', 出る([知('断水 1月19日から25日', '2026-12-11')], date(2027, 1, 25)) and not 出る([知('断水 1月19日から25日', '2026-12-11')], date(2027, 1, 26)))
    確('日の無い重要は、30日で先頭から外れるが残る', 出る([知('クマに注意', '2026-11-29'), 祭], 今日) == ['冬の市', 'クマに注意'] and 出る([知('クマに注意', '2026-12-01'), 祭], 今日)[0] == 'クマに注意')
    確('載る前の日付（災害の日）では消さない', bool(出る([知('8月10日の大雨の支援', '2026-12-01')], 今日)))
    確('年またぎと、年の書いてある日', 用件の日('1月5日まで', date(2026, 12, 20))[0] == date(2027, 1, 5) and 用件の日('令和9年2月1日', date(2026, 12, 20))[0] == date(2027, 2, 1))
    確('ありえない日付で落ちない', 日付たち('2月30日 13月1日', 今日) == [])
    確('「午前2時から」を日付と読まない', 用件の日(停['title'], date(2026, 12, 11)) == (date(2027, 1, 19), False))

    D = date.fromisoformat
    for 題, 載, 見る日, 消 in (
            ('1月5日の大雨による通行止め', '2027-01-05', '2027-01-06', False), ('1月5日 県道の通行止め', '2027-01-05', '2027-01-06', False), ('8月10日の大雨の支援', '2027-03-01', '2027-08-11', False),
            ('断水 1月19日・20日', '2026-12-11', '2027-01-20', False), ('断水 1月19日・20日', '2026-12-11', '2027-01-21', True), ('断水 1月19日、20日', '2026-12-11', '2027-01-20', False),
            ('断水 1月19日と20日', '2026-12-11', '2027-01-20', False), ('断水 1月19日(火)・20日(水)', '2026-12-11', '2027-01-20', False), ('断水 1月19日~25日', '2026-12-11', '2027-01-22', False),
            ('断水 1月19日午前9時から25日正午まで', '2026-12-11', '2027-01-25', False), ('断水 1月19日午前9時から25日正午まで', '2026-12-11', '2027-01-26', True), ('断水 1月19日午前9時から1月25日', '2026-12-11', '2027-01-22', False),
            ('休業 12月29日(火)から翌年1月3日(日)', '2026-12-11', '2027-01-03', False), ('休業 12月29日(火)から翌年1月3日(日)', '2026-12-11', '2027-01-04', True), ('水道料金が4月1日に変わります', '2027-03-01', '2027-04-02', False),
            ('窓口の時間変更 1月4日開始', '2026-12-11', '2027-01-05', False), ('申込みは1月19日まで', '2026-12-11', '2027-01-20', True), ('放送停止 1月19日午後11時から翌5時', '2026-12-11', '2027-01-20', False), ('放送停止 1月19日午後11時から翌5時', '2026-12-11', '2027-01-21', True), ('断水 1月19日9:00~17:00', '2026-12-11', '2027-01-20', True),
            ('断水 1月19日午前9時から', '2026-12-11', '2027-01-20', False), ('1月19日の3日間の講座', '2026-12-11', '2027-01-20', True)):
        確('%s を %s に見る→%s' % (題, 見る日, '消える' if 消 else '残る'), 終わった(題, D(載), D(見る日)) == 消)
    for 題 in ('1月19日午前9時から断水', '1月19日13時30分より停電', '1月19日10時~ 交通規制', '1月19日午前10時開始 放送停止'):
        確('%s：3日後まで先頭、その後も一覧には残る' % 題, 先頭に置くか(題, D('2026-12-11'), D('2027-01-22')) and not 先頭に置くか(題, D('2026-12-11'), D('2027-01-23')) and not 終わった(題, D('2026-12-11'), D('2027-01-23')))
    確('同じ日の時刻から時刻は、その日で終わる', all(終わった(題, D('2026-12-11'), D('2027-01-20')) for 題 in ('1月19日午前9時から約3時間 断水', '1月19日午前0時から同5時 放送停止')))
    確('「開催見合わせ」は催しにまとめない', not 同じ催しか(催('しそう二十歳の祝典', '2027-01-10', '山崎文化会館', '山崎文化会館'), 催('しそう二十歳の祝典（開催見合わせ）', '2027-01-10', '山崎文化会館')))
    祝 = 催('しそう二十歳の祝典', '2027-01-10', '山崎文化会館')
    確('催しの中止・交通規制は、催しにまとめない', not any(同じ催しか(祝, 知(t, '2027-01-08', k)) for t, k in (('しそう二十歳の祝典は中止します', '重要'), ('しそう二十歳の祝典', '重要'), ('しそう二十歳の祝典に伴う交通規制', 'くらし'), ('1月10日のしそう二十歳の祝典は延期します', 'イベント'))))
    確('行き先だけ違う題は別・日の違う断水は別', not 同じ催しか(催('移動図書館が千種に', '2027-01-20'), 知('移動図書館が波賀に', '2027-01-08', 'イベント')) and not 同じ催しか(知('断水のお知らせ 1月19日', '2027-01-05'), 知('断水のお知らせ 1月26日', '2027-01-06')) and not 同じ催しか(知('山崎小学校の休校', '2027-01-05'), 知('山崎中学校の休校', '2027-01-05')))
    会 = '山崎文化会館'
    確('市と会館の同じ催し（祝典）', 同じ催しか(催('令和9年しそう二十歳の祝典', '2027-01-10', 会, 会), 催('令和9年「しそう二十歳の祝典」', '2027-01-10', '山崎文化会館 大ホール')))
    確('市と会館の同じ催し（S1）', 同じ催しか(催('S1グランプリ表彰式&HIPPYさんコンサート', '2027-01-16', 会, 会), 催('S1グランプリ2026表彰式＆HIPPYさん講演ライブ', '2027-01-16', 会)))
    確('同じ題でも、日が違えば別', not 同じ催しか(催('ピアノ発表会', '2027-03-21', 会, 会), 催('ピアノ発表会', '2027-03-27', 会, 会)))
    確('同じ日でも、会場が違えば別', not 同じ催しか(催('ふれあいまつり', '2027-03-21', 会, 会), 催('ふれあいまつり', '2027-03-21', '波賀市民局')))
    確('同じ日・同じ会場でも、題が違えば別', not 同じ催しか(催('吉幾三コンサート', '2027-03-21', 会, 会), 催('生活発表会', '2027-03-21', 会)))
    校 = [催('西播中学校新人駅伝競走大会', d, '', s, '学校') for d, s in (('2027-01-16', '甲中学校'), ('2027-01-17', '乙中学校'))]
    確('学校ごとに日が割れた地区の大会は1つ', 同じ催しか(*校))
    確('新着（日なし）と暦の同じ催し', 同じ催しか(催('冬の市', '2027-02-20'), 知('冬の市 2月20日', '2026-12-20', 'イベント')) and not 同じ催しか(催('冬の市', '2027-02-20'), 知('冬の市 2月27日', '2026-12-20', 'イベント')))
    確('題が記号だけでも落ちない', not 同じ催しか(催('★', '2027-02-20'), 催('◆', '2027-02-20')))

    global 取るJSON
    元 = 取るJSON
    try:
        暦 = lambda *r: [{'url': CITY + '/e.html', 'page_name': '企画展', 'page_no': 1, 'date_list': list(r)}]
        取るJSON = lambda u: 暦(['2026-12-01', '2027-01-31'])
        x = 市のカレンダー(今日)
        確('開催中の催しが、終わりの日つきで出る', x and x[0]['when'] == '2026-12-30' and 書く形(x[0])['title'] == '【1/31まで】企画展')
        取るJSON = lambda u: 暦(['2026-04-01', '2027-03-31'])
        確('1年の案内は、開催中の催しにしない', 市のカレンダー(今日) == [])
        取るJSON = lambda u: 暦(['2026-12-01', '2026-12-29'])
        取るJSON = lambda u: [{**y, 'event': {'event_place': ['会館']}} for y in 暦(['2027-01-10', '2027-01-10'])]
        確('会場の形が変わっても落ちない', 市のカレンダー(今日)[0]['place'] == '')
        取るJSON = lambda u: 暦(['2026-12-01', '2026-12-29'])
        確('終わった催しは出ない', 市のカレンダー(今日) == [])
        取るJSON = lambda u: 暦(['2027-01-10', '2027-01-10']) + [{'page_name': None}, *暦(['こわれ'], ['2027-01-11', '2027-01-11'])]
        確('1件だけ壊れていても、ほかは出る', [x['when'] for x in 市のカレンダー(今日)] == ['2027-01-10', '2027-01-11'])
        for 名, 物 in (('一覧の形が変わったら、取れなかった扱い', {'a': 1}), ('半分以上が壊れたら、取れなかった扱い', [{}, {}, *暦(['2027-01-10', '2027-01-10'])])):
            取るJSON = lambda u: 物
            try:
                市のカレンダー(今日)
                確(名, False)
            except ValueError:
                確(名, True)
        文 = ['12月28日（月）〜1月4日（月） ※1月5日から平常']
        投 = lambda 題, 分, 日='2027-01-20T10:00:00': {'id': 7, 'date': 日, 'modified': '2026-12-15T10:00:00', 'title': {'rendered': 題}, 'link': HALL + '/a', 'categories': 分}
        取るJSON = lambda u: {'content': {'rendered': 文[0]}} if '/posts/' in u else [投('冬の音楽会', [4]), 投('年末年始休館のお知らせ', [2]), 投('文化祭の様子', [4]), 投('ロビーの工事', [2]), 投('春の音楽会', [2, 3])]
        x = {y['title']: y for y in 文化会館(今日)}
        確('会館の「お知らせ」「様子」は催しにしない・休館は「くらし」で出る', [(k, y['tag']) for k, y in x.items()] == [('冬の音楽会', '催し'), ('山崎文化会館 年末年始休館のお知らせ(1/4まで)', 'くらし'), ('春の音楽会', '催し')])
        確('休館の知らせは、休みが明けたら消える', not [y for y in 文化会館(date(2027, 1, 5)) if y['tag'] == 'くらし'])
        for 本, 尾 in (('12月28日(月)から1月4日(月)まで休館。1月5日午前9時に開館します', '(1/4まで)'), ('12月30日は臨時休館。12月31日は通常どおり開館', '(12/30まで)'), ('休館日 12月30日、1月4日、12日、18日', ''), ('12月30日・31日は休館', '(12/31まで)')):
            文[0] = 本
            確('会館の休館「%s」→%s' % (本, 尾 or '「まで」なし'), [t for t, y in ((y['title'], y) for y in 文化会館(今日)) if y['tag'] == 'くらし'] == ['山崎文化会館 年末年始休館のお知らせ' + 尾])
        文[0] = '休みます'
        確('休みの日が読めない休館は出さない', not [y for y in 文化会館(今日) if y['tag'] == 'くらし'])
    finally:
        取るJSON = 元

    前 = {'items': [書く形(催('冬の市', '2027-02-20')), 書く形(催('企画展', '2026-12-29', until='2027-01-31')), 書く形(催('済んだ市', '2026-12-29')), 書く形(停)]}
    確('暦が取れない回は、前回の終わっていない物を残す', [(y['title'], y['when']) for y in 前回の物(前, '市のカレンダー', 今日)] == [('冬の市', '2027-02-20'), ('企画展', '2026-12-30')])
    確('残した物を書き直しても、題の頭が重ならない', [書く形(y)['title'] for y in 前回の物(前, '市のカレンダー', 今日)] == ['2/20 冬の市', '【1/31まで】企画展'])
    確('新着が取れない回は、前回の新着だけ残す', [y['title'] for y in 前回の物(前, '市の新着', 今日)] == [停['title']])
    print('自己検査 %s' % ('合格' if not 落 else '不合格 %d件' % len(落)))
    return 1 if 落 else 0


if __name__ == '__main__':
    sys.exit(自己検査() if '--self' in sys.argv else main())
