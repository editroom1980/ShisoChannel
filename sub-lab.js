/* ══════════════════════════════════════════════════════════════
   付属のページ（詳しい説明とヘルプ・ご利用にあたって・プライバシーポリシー）の共通の動き（2026-12-07 lab）
   ・行末の余りを作らない（CLAUDE.md 絶対ルール10）：
     段落（と <br> の区切り）の最後の6文字を、途中で折れない塊にする。
     次の行へ落ちる時は塊ごと落ちる＝最後の行は必ず6文字以上になる。どの画面の幅でも効く
     （文を1つずつ直すと、別の幅で別の所が余る：help.html の 2026-08-15 の記録）。
   ・数と単位（10秒・12色・6時 など）を別の行に分けない。
   ・「もどる」と、長押しのメニューを出さない扱い（今までの help.html と同じ）。
   ══════════════════════════════════════════════════════════════ */
(function(){
  var TAIL = 6;
  var SEL = '.card h2, .box li, .card p, .note, .t>span, .t>b, figcaption, .lead, .foot, .card ul.dots li, .card td, .card dd';
  var UNIT = /[0-9０-９]+(?:[.,][0-9]+)?[秒分時日件本色つ回年月人円％%]/g;

  function wrapRange(node, start, end){
    var mid = node.splitText(start); mid.splitText(end - start);
    var s = document.createElement('span'); s.className = 'nw'; s.style.whiteSpace = 'nowrap';
    mid.parentNode.insertBefore(s, mid); s.appendChild(mid);
    return s;
  }
  function textNodes(el){
    var out = [], tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT), n;
    while ((n = tw.nextNode())) out.push(n);
    return out;
  }
  function inNowrap(n, root){
    for (var p = n.parentNode; p && p !== root; p = p.parentNode){
      if (p.nodeType === 1 && (p.classList.contains('nw') || getComputedStyle(p).whiteSpace === 'nowrap')) return true;
    }
    return false;
  }
  function fix(el){
    if (el.querySelector(SEL)) return;                 // 中に同じ種類の箱があれば、その箱の方で直す
    // ① 数と単位
    textNodes(el).forEach(function(n){
      if (n.nodeType !== 3 || inNowrap(n, el)) return;
      var m, hits = [];
      UNIT.lastIndex = 0;
      while ((m = UNIT.exec(n.data))) hits.push([m.index, m.index + m[0].length]);
      for (var i = hits.length - 1; i >= 0; i--) wrapRange(n, hits[i][0], hits[i][1]);
    });
    // ② 区切りごとの最後の6文字（<br> の前と、箱の終わり）
    var list = textNodes(el), segEnds = [];
    var lastText = null;
    list.forEach(function(n){
      if (n.nodeType === 1){ if (n.tagName === 'BR'){ if (lastText) segEnds.push(lastText); lastText = null; } return; }
      if (n.data.replace(/\s/g,'').length) lastText = n;
    });
    if (lastText) segEnds.push(lastText);
    segEnds.forEach(function(n){
      if (inNowrap(n, el)) return;
      var d = n.data.replace(/\s+$/,''); var len = d.length;
      if (len < 2) return;
      var start = Math.max(0, len - TAIL);
      wrapRange(n, start, len);
    });
  }
  // ファイルの中の改行は、日本語どうしの間では空きとして描かれる（「…ます。 宍粟市」）。字は変えず、描く時だけ詰める
  function joinLines(root){
    // 囲み（太字など）の境目をまたぐ改行もあるので、字の並びの前後で判断する
    var tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), n, list = [];
    while ((n = tw.nextNode())){ if (!/^(SCRIPT|STYLE)$/.test(n.parentNode.nodeName)) list.push(n); }
    var JA = /[^\x00-\x7F]/;
    function lastCh(k){ for (var i = k; i >= 0; i--){ var d = list[i].data.replace(/\s+$/,''); if (d) return d.slice(-1); } return ''; }
    function firstCh(k){ for (var i = k; i < list.length; i++){ var d = list[i].data.replace(/^\s+/,''); if (d) return d[0]; } return ''; }
    list.forEach(function(t, k){
      var d = t.data;
      if (d.indexOf('\n') < 0) return;
      // 同じ字の並びの中
      d = d.replace(/([^\x00-\x7F])[ \t]*\n\s*(?=[^\x00-\x7F])/g, '$1');
      // 頭の改行（前の囲みの終わりが日本語、ここの頭も日本語）
      if (/^\s*\n\s*/.test(d)){ var rest = d.replace(/^\s+/,''); if (rest && JA.test(rest[0]) && JA.test(lastCh(k-1))) d = rest; }
      // 終わりの改行（ここの終わりが日本語、次の囲みの頭も日本語）
      if (/\s*\n\s*$/.test(d)){ var body = d.replace(/\s+$/,''); if (body && JA.test(body.slice(-1)) && JA.test(firstCh(k+1))) d = body; }
      t.data = d;
    });
  }
  function run(){ joinLines(document.body); document.querySelectorAll(SEL).forEach(fix); }
  // あとから足した文（投稿のページの中で開く規約など）にも、同じ直しをかける
  window.subFix = function(root){ joinLines(root); root.querySelectorAll(SEL).forEach(fix); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();

  // 長押し・右クリックのメニューは出さない（アプリ本体と同じ扱い）。ピンチ拡大は止めない
  document.addEventListener('contextmenu', function(e){ e.preventDefault(); });
})();

// 「もどる」：直前のページがあれば戻る。直接開かれた時は検証版のアプリへ（本番へ移す時は './' にする）
function goBack(){
  // 戻るのは、しそチャンNETの中から来た時だけ（検索やLINEから直接開いた人を、よそのページへ戻さない。2026-12-30 総点検 P2-04）
  try{ if(document.referrer && new URL(document.referrer).origin===location.origin && history.length>1){ history.back(); return; } }catch(_){}
  location.href='lab.html';
}
