// スマホでその場で署名してもらう同意書（EDIT ROOM）
// ・文面は bunmen.js だけに書く。ここは画面と PDF の作り。
// ・署名した同意書は、この端末の中（IndexedDB）に PDF で残し、共有の窓から「ファイル」へ保存する。
// ・外へは何も送らない（サーバーを使わない）。電波の無い所でも動く。
(() => {
'use strict';
const VER = '1.4';
const B = window.BUNMEN;
const app = document.getElementById('app');

// ---------- 小道具 ----------
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const p2 = n => String(n).padStart(2, '0');
const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; };
const jpDate = iso => { if (!iso) return ''; const [y, m, d] = iso.split('-').map(Number); return `${y}年${m}月${d}日`; };
const jpDateTime = d => `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${p2(d.getHours())}:${p2(d.getMinutes())}`;
const stamp = d => `${d.getFullYear()}${p2(d.getMonth() + 1)}${p2(d.getDate())}_${p2(d.getHours())}${p2(d.getMinutes())}`;
const load = (k, def) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? def : v; } catch (e) { return def; } };
const keep = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 保存できなくても続ける */ } };
const safeName = s => String(s || '').replace(/[\\/:*?"<>|\u0000-\u001f]/g, '').replace(/\s+/g, '').slice(0, 24);

const S = {
  kind: 'person',
  job: Object.assign({ title: '', date: todayISO(), place: '' }, load('doui.job', {})),
  contact: Object.assign({ name: 'EDIT ROOM 山内一輝', tel: '', mail: '' }, load('doui.contact', {})),
  last: null, // 直前に署名した同意書 { meta, buf, jpg }
};
// 同意書の「いつでも下の連絡先へ」に応えるため、電話かメールのどちらかが要る
const hasContact = () => !!(S.contact.tel || S.contact.mail);
const NO_CONTACT = '同意書に載せる連絡先（電話かメール）がまだありません。最初の画面の「連絡先の設定」で入れてください。';
// 画面の箱（#app）の中で動かすので、箱と窓の両方を一番上へ戻す
const toTop = () => { app.scrollTop = 0; window.scrollTo(0, 0); };
// メールは長いと割れるので、名前と電話の行とは分けて1行にする
// 語の途中で折らない（「アプ｜リ」「しそ｜チャンNET」を防ぐ）。esc した後の文に使う
const KEEP = ['□ に', 'しそチャンNET', 'EDIT ROOM', 'サイト', 'アプリ', 'ホームページ', 'YouTube', 'Instagram', 'スマホ', 'テレビ'];
const keepWords = h => KEEP.reduce((t, w) => t.split(w).join(`<span class="nw">${w}</span>`), h);
// 一言は「、」「：」の所だけで折る（「付け｜て」のような語の途中の割れを防ぐ）
// 日本語の文は、折ってよい所だけで折る（語の途中の割れ「放｜送」「いつ｜でも」を防ぐ）。
// 折ってよい所：「、」「。」などの後・かっこの前後・ひらがなから漢字やカタカナへ変わる所（「お」「ご」の後は除く）。
// ほかの所は CSS の word-break: keep-all で折らない。1行より長い語だけ overflow-wrap で折れる。KEEP の語は割らない
const OPEN = '「『（(', CLOSE = '、。，．：！？」』）)・…ー';
const AFTER = '、。，．：！？」』）)・';
const isHira = c => c >= 'ぁ' && c <= 'ゖ';
const isCJK = c => /[\u3040-\u30ff\u3400-\u9fff々〆]/.test(c);
// 割らない所：KEEP の語と、12字までのかぎかっこ「…」（名前のように読む所）
const KEEP_RE = new RegExp(KEEP.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + '|「[^「」]{1,10}」', 'g');
function phrase(t) {
  t = String(t);
  const ok = [];   // ok[i]：i 字目の後で折ってよいか
  for (let i = 0; i < t.length - 1; i++) {
    const c = t[i], n = t[i + 1];
    ok[i] = !CLOSE.includes(n) && !OPEN.includes(c) &&
      (AFTER.includes(c) || OPEN.includes(n) || (isHira(c) && !isHira(n) && isCJK(n) && c !== 'お' && c !== 'ご'));
  }
  const keep = [];  // 割らない所の [始め, 終わり)
  for (const m of t.matchAll(KEEP_RE)) keep.push([m.index, m.index + m[0].length]);
  keep.forEach(([a, z]) => { for (let i = a; i < z - 1; i++) ok[i] = false; });
  let out = '', k = 0;
  for (let i = 0; i < t.length; i++) {
    if (keep[k] && keep[k][0] === i) out += '<span class="nw">';
    out += esc(t[i]);
    if (keep[k] && keep[k][1] === i + 1) { out += '</span>'; k++; }
    if (ok[i] && !(keep[k] && keep[k][0] <= i && i < keep[k][1] - 1)) out += '<wbr>';
  }
  return '<span class="jp">' + out + '</span>';
}

const contactLines = () => {
  const c = S.contact;
  return [[c.name, c.tel && `電話 ${c.tel}`].filter(Boolean).join('　'), c.mail && `メール ${c.mail}`, B.取りやめの窓口].filter(Boolean);
};
// お約束：どちらにも載せる2つと、書類の種類ごとの名前の使い道
const yakusoku = K => [...B.約束, K.名前の使い道];

// ---------- 端末の中の保管（IndexedDB） ----------
const DB = (() => {
  let opening = null;
  const open = () => opening || (opening = new Promise((res, rej) => {
    const r = indexedDB.open('doui', 1);
    r.onupgradeneeded = () => { r.result.createObjectStore('meta', { keyPath: 'id' }); r.result.createObjectStore('pdf'); };
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  }));
  const run = async (stores, mode, fn) => {
    const db = await open();
    return new Promise((res, rej) => {
      const t = db.transaction(stores, mode);
      const req = fn(t);
      t.oncomplete = () => res(req ? req.result : undefined);
      t.onerror = () => rej(t.error);
      t.onabort = () => rej(t.error);
    });
  };
  return {
    add: (meta, buf) => run(['meta', 'pdf'], 'readwrite', t => { t.objectStore('pdf').put(buf, meta.id); return t.objectStore('meta').put(meta); }),
    metas: async () => ((await run(['meta'], 'readonly', t => t.objectStore('meta').getAll())) || []).sort((a, b) => b.id.localeCompare(a.id)),
    pdf: id => run(['pdf'], 'readonly', t => t.objectStore('pdf').get(id)),
    del: id => run(['meta', 'pdf'], 'readwrite', t => { t.objectStore('pdf').delete(id); return t.objectStore('meta').delete(id); }),
  };
})();

// ---------- 共有の窓（「ファイル」に保存・LINE・メール） ----------
// 押した操作の中で呼ぶ（間に待ちを挟むと iPhone が窓を出さない）
function shareFile(buf, name) {
  const file = new File([buf], name, { type: 'application/pdf' });
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    return navigator.share({ files: [file] }).then(() => 'shared', e => (e && e.name === 'AbortError' ? 'cancel' : download(file)));
  }
  return Promise.resolve(download(file));
}
function download(file) {
  const url = URL.createObjectURL(file);
  const a = document.createElement('a');
  a.href = url; a.download = file.name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return 'download';
}

// ---------- 画面：最初 ----------
async function home() {
  let n = 0;
  try { n = (await DB.metas()).length; } catch (e) { /* 数えられなくても続ける */ }
  const P = B.種類.person, H = B.種類.shop;
  app.innerHTML = `
  <header class="bar"><h1>同意書</h1><span class="ver">版 ${VER}</span></header>
  <main>
    <p class="lead">${phrase('撮影や制作の了承を、その場で指の署名でいただきます。')}</p>
    ${hasContact() ? '' : '<p class="missing">連絡先（電話かメール）がまだありません。<br>下の「連絡先の設定」で入れてください。</p>'}
    <button class="btn" data-k="person">${esc(P.名)}<small>${esc(P.説明)}</small></button>
    <button class="btn" data-k="shop">${esc(H.名)}<small>${esc(H.説明)}</small></button>
    <button class="btn sub" id="go-list">保存した同意書（${n}件）</button>
    <div class="links"><button class="link" id="go-paper">紙に印刷する版</button><button class="link" id="go-set">連絡先の設定</button></div>
    <p class="note">電波の無い所でも使えます。署名した同意書はこの端末の中に残り、<span class="nw">「ファイル」アプリ</span>にも保存できます。</p>
  </main>`;
  app.querySelectorAll('[data-k]').forEach(b => b.onclick = () => prep(b.dataset.k, true));
  app.querySelector('#go-list').onclick = list;
  app.querySelector('#go-paper').onclick = paper;
  app.querySelector('#go-set').onclick = settings;
  toTop();
}

// ---------- 画面：撮影の内容（撮影者が入れる） ----------
function prep(kind, fresh) {
  S.kind = kind;
  if (fresh) S.job.date = todayISO();
  const K = B.種類[kind];
  app.innerHTML = `
  <header class="bar"><button class="back" id="back">‹ 戻る</button><h1>${esc(K.名)}</h1></header>
  <main>
    <p class="lead">${phrase('撮影の内容を入れてから、相手の方に端末を渡します。')}</p>
    <div class="field"><label for="f-title">${esc(K.作品の欄)}</label><input type="text" id="f-title" value="${esc(S.job.title)}" autocomplete="off" enterkeyhint="next"></div>
    <div class="field"><label for="f-date">撮影日</label><input type="date" id="f-date" value="${esc(S.job.date)}"></div>
    <div class="field"><label for="f-place">撮影場所<span class="opt">なくてもよい</span></label><input type="text" id="f-place" value="${esc(S.job.place)}" autocomplete="off" enterkeyhint="done"></div>
    <p class="missing" id="miss" hidden></p>
    <button class="btn" id="next">相手の方に渡す</button>
  </main>`;
  const $ = s => app.querySelector(s);
  $('#back').onclick = home;
  $('#next').onclick = () => {
    const job = { title: $('#f-title').value.trim(), date: $('#f-date').value || todayISO(), place: $('#f-place').value.trim() };
    if (!hasContact()) { $('#miss').hidden = false; $('#miss').textContent = NO_CONTACT; return; }
    if (!job.title) { $('#miss').hidden = false; $('#miss').textContent = `${K.作品の欄}を入れてください`; $('#f-title').classList.add('need'); $('#f-title').focus(); return; }
    S.job = job; keep('doui.job', job);
    sign();
  };
  toTop();
}

// ---------- 画面：署名（相手の方が読んで書く） ----------
function sign() {
  const kind = S.kind, K = B.種類[kind], J = S.job;
  const isP = kind === 'person';
  const verb = isP ? '同意' : '了承';
  let role = isP ? '本人' : '代表';
  const items = K.項目.map(it => `
    <label class="chk" data-c="${it.id}"><input type="checkbox" data-id="${it.id}"><span class="chk-txt">${it.必須 ? '<span class="must">必ず</span>' : ''}${phrase(it.文)}</span></label>`).join('');
  const field = (id, label, opt, ph) => `<div class="field"><label for="${id}">${label}${opt ? '<span class="opt">なくてもよい</span>' : ''}</label><input type="text" id="${id}" autocomplete="off" ${ph ? `placeholder="${ph}"` : ''}></div>`;
  // 名前の欄は、短い欄を2つ横に並べて高さを詰める
  const names = isP ? `
    <div id="nm-self">${field('n-name', 'お名前')}</div>
    <div id="nm-guard" class="row2 r3" hidden>${field('n-child', '出演する方', false, 'お名前')}${field('n-guard', '保護者', false, 'お名前')}${field('n-rel', '続柄', false, '母')}</div>`
    : `<div class="row2 r3s">${field('n-shop', 'お店・団体の名前')}${field('n-name', 'お名前')}${field('n-pos', '肩書き', false, '任意')}</div>`;
  // 約束・ご確認・連絡先は、押すと開く別の画面に置く（署名した PDF には全文を載せる）
  const moreTitle = (K.確認.length ? 'ご確認・' : '') + 'お約束・連絡先';
  app.innerHTML = `
  <header class="bar" id="sg-bar"><button class="back" id="quit">× やめる</button><h1>${esc(K.名)}</h1></header>
  <main class="sign" id="sg-main">
    <div class="jobm"><b>${esc(J.title)}</b><span class="nw">${esc(jpDate(J.date))}</span></div>
    ${isP ? `<div class="seg" role="group" aria-label="書く方"><button type="button" data-role="本人" aria-pressed="true">ご本人が書く</button><button type="button" data-role="保護者" aria-pressed="false">保護者が書く<small>18歳未満の方</small></button></div>` : ''}
    <p id="pre" class="pre">${phrase(K.一言[role])}</p>
    ${items}
    <button type="button" class="more" id="more">${moreTitle}を読む<span aria-hidden="true">›</span></button>
    ${names}
    <div class="sig" id="sig"><div class="base"></div><div class="ph" id="ph">ここに指で署名してください</div><canvas></canvas><button type="button" class="clr" id="clear">書き直す</button></div>
    <p class="missing" id="miss" hidden></p>
    <button class="btn off" id="do">${verb}して署名する</button>
  </main>
  <div class="sheet" id="sheet" hidden aria-labelledby="sh-t">
    <header class="bar"><h1 id="sh-t">${moreTitle}</h1><button type="button" class="back" id="sh-close">閉じる</button></header>
    <main><div class="card">
      <h3>同意の内容</h3>
      <p class="sh-pre" id="sh-pre">${phrase(K.前文[role])}</p>
      ${K.確認.length ? `<h3>ご確認</h3><ul class="bul">${K.確認.map(t => `<li>${phrase(t)}</li>`).join('')}</ul>` : ''}
      <h3>EDIT ROOM のお約束</h3>
      <ul class="bul">${yakusoku(K).map(t => `<li>${phrase(t)}</li>`).join('')}</ul>
      <div class="contact"><b>連絡先</b>${contactLines().map(t => `<span>${keepWords(esc(t))}</span>`).join('')}</div>
    </div></main>
  </div>`;
  const $ = s => app.querySelector(s);
  const pad = signaturePad($('#sig canvas'), () => { $('#ph').hidden = pad.length() > 0; check(false); });
  const onResize = () => pad.resize();
  window.addEventListener('resize', onResize);
  // 署名の枠は空いた高さに合わせて伸び縮みする（案内が出ると縮む）。大きさが変わったら描き直す
  const ro = 'ResizeObserver' in window ? new ResizeObserver(onResize) : null;
  if (ro) ro.observe($('#sig'));
  const leave = fn => { window.removeEventListener('resize', onResize); if (ro) ro.disconnect(); fn(); };

  if (isP) app.querySelectorAll('[data-role]').forEach(b => b.onclick = () => {
    role = b.dataset.role;
    app.querySelectorAll('[data-role]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    $('#pre').innerHTML = phrase(K.一言[role]);
    $('#sh-pre').innerHTML = phrase(K.前文[role]);
    $('#nm-self').hidden = role !== '本人';
    $('#nm-guard').hidden = role !== '保護者';
    check(false);
  });
  app.querySelectorAll('.chk input').forEach(i => i.onchange = () => { i.closest('.chk').classList.toggle('on', i.checked); check(false); });
  app.querySelectorAll('input[type=text]').forEach(i => i.oninput = () => check(false));
  $('#clear').onclick = () => pad.clear();
  const sheet = $('#sheet');
  // 「読む」は普通のページとして開く（固定の箱は iOS 26 のホーム画面で下が切れる）。署名の画面は隠すだけで、書いた物は残る
  let keepY = 0;
  $('#more').onclick = () => { keepY = window.scrollY; $('#sg-bar').hidden = $('#sg-main').hidden = true; sheet.hidden = false; window.scrollTo(0, 0); };
  $('#sh-close').onclick = () => { sheet.hidden = true; $('#sg-bar').hidden = $('#sg-main').hidden = false; window.scrollTo(0, keepY); };
  $('#quit').onclick = () => { if (confirm('書いている途中の内容は消えます。やめますか？')) leave(home); };

  const val = id => { const e = $('#' + id); return e ? e.value.trim() : ''; };
  function needs() {
    const n = [];
    K.項目.filter(it => it.必須).forEach(it => { if (!$(`input[data-id="${it.id}"]`).checked) n.push({ el: $(`.chk[data-c="${it.id}"]`), t: '「必ず」の項目に印' }); });
    const req = isP ? (role === '本人' ? [['n-name', 'お名前']] : [['n-child', '出演する方のお名前'], ['n-guard', '保護者のお名前'], ['n-rel', '続柄']]) : [['n-shop', 'お店・団体の名前'], ['n-name', 'お名前']];
    req.forEach(([id, t]) => { if (!val(id)) n.push({ el: $('#' + id), t }); });
    if (pad.length() < 40) n.push({ el: $('#sig'), t: '署名' });
    return n;
  }
  function check(show) {
    const n = needs();
    app.querySelectorAll('.need').forEach(e => { if (!n.some(x => x.el === e)) e.classList.remove('need'); });
    $('#do').classList.toggle('off', n.length > 0);
    const m = $('#miss');
    if (show) n.forEach(x => x.el.classList.add('need'));
    if (n.length && (show || !m.hidden)) { m.hidden = false; m.textContent = 'まだのもの：' + n.map(x => x.t).join('・'); }
    else m.hidden = true;
    return n;
  }
  let busy = false;
  $('#do').onclick = async () => {
    if (busy) return;
    const n = check(true);
    if (n.length) { n[0].el.scrollIntoView({ block: 'center', behavior: 'smooth' }); return; }
    busy = true;
    $('#do').textContent = '同意書を作っています…';
    const now = new Date();
    const nm = isP ? (role === '本人' ? { お名前: val('n-name') } : { 出演する方のお名前: val('n-child'), 保護者のお名前: val('n-guard'), 続柄: val('n-rel') })
      : { お店・団体の名前: val('n-shop'), お名前: val('n-name'), 肩書き: val('n-pos') };
    const rec = {
      種類: K.名, kind, 書く方: role, 版: B.版,
      撮影: { [K.作品の欄]: J.title, 撮影日: J.date, 撮影場所: J.place, 制作: B.制作 },
      前文: K.前文[role],
      項目: K.項目.map(it => ({ 文: it.文, 必須: !!it.必須, 印: $(`input[data-id="${it.id}"]`).checked })),
      確認: K.確認, 約束: yakusoku(K),
      名前: nm,
      連絡先: contactLines(),
      署名した時刻: now.toISOString(), 端末の時刻: jpDateTime(now),
    };
    try {
      const sig = pad.exportCanvas();
      rec.確認の番号 = await sha256(JSON.stringify(rec) + '\n' + sig.toDataURL('image/png'));
      const page = drawPage({ rec, sig });
      const jpg = page.toDataURL('image/jpeg', 0.9);
      const who = isP ? (role === '本人' ? nm.お名前 : `${nm.出演する方のお名前}（保護者 ${nm.保護者のお名前}）`) : `${nm.お店・団体の名前} ${nm.お名前}`;
      const fname = `同意書_${stamp(now)}_${safeName(J.title)}_${safeName(isP ? (nm.お名前 || nm.出演する方のお名前) : nm.お店・団体の名前)}.pdf`;
      const buf = makePdf([{ jpg, w: page.width, h: page.height }], { title: `${K.名}　${J.title}　${who}`, hash: rec.確認の番号, when: now, record: rec });
      const meta = { id: `${now.getTime()}`, 種類: K.名, who, title: J.title, when: jpDateTime(now), fname, size: buf.byteLength };
      await DB.add(meta, buf);
      S.last = { meta, buf, jpg };
      leave(done);
    } catch (e) {
      busy = false;
      $('#do').textContent = `${verb}して署名する`;
      throw e;
    }
  };
  toTop();
}

// ---------- 画面：終わり ----------
function done() {
  const L = S.last;
  app.innerHTML = `
  <header class="bar"><h1>署名をいただきました</h1></header>
  <main>
    <div class="thanks"><div class="mark" aria-hidden="true">✓</div><p>ありがとうございました</p><p class="note">${phrase('端末を撮影者にお戻しください。')}</p></div>
    <h3>撮影者の方へ</h3>
    <p class="note"><span class="ok">この端末に保存しました。</span><span class="nw">「ファイル」アプリ</span>にも保存しておくと、端末を替えても残ります。</p>
    <button class="btn" id="share">「ファイル」に保存する</button>
    <button class="btn sub" id="copy">相手の方に控えを送る<small>LINE・メール・AirDrop</small></button>
    <div class="row2"><button class="btn sub" id="again">もう1人<small>同じ撮影で</small></button><button class="btn sub" id="home">最初に戻る</button></div>
    <img class="preview" src="${L.jpg}" alt="署名した同意書">
  </main>`;
  const $ = s => app.querySelector(s);
  $('#share').onclick = () => shareFile(L.buf, L.meta.fname);
  $('#copy').onclick = () => shareFile(L.buf, L.meta.fname);
  $('#again').onclick = sign;
  $('#home').onclick = home;
  toTop();
}

// ---------- 画面：保存した同意書 ----------
async function list() {
  const metas = await DB.metas();
  app.innerHTML = `
  <header class="bar"><button class="back" id="back">‹ 戻る</button><h1>保存した同意書</h1></header>
  <main>
    ${metas.length ? metas.map(m => `
    <div class="rec" data-id="${esc(m.id)}">
      <button type="button" class="open"><span class="t">${esc(m.who)}</span><span class="s">${esc(m.種類)}・${esc(m.title)}・${esc(m.when)}</span></button>
      <div class="act" hidden></div>
    </div>`).join('') : '<p class="empty">まだありません。</p>'}
  </main>`;
  app.querySelector('#back').onclick = home;
  app.querySelectorAll('.rec').forEach(box => {
    const id = box.dataset.id, m = metas.find(x => x.id === id), act = box.querySelector('.act');
    box.querySelector('.open').onclick = async () => {
      if (!act.hidden) { act.hidden = true; return; }
      act.innerHTML = '<p class="note">読み込んでいます…</p>'; act.hidden = false;
      const buf = await DB.pdf(id);
      act.innerHTML = `<button class="btn" data-a="share">保存する・送る</button><button class="btn danger" data-a="del">この端末から消す</button>`;
      act.querySelector('[data-a=share]').onclick = () => shareFile(buf, m.fname);
      act.querySelector('[data-a=del]').onclick = async () => {
        if (!confirm(`${m.who}さんの同意書を、この端末から消します。「ファイル」に保存した物は消えません。消しますか？`)) return;
        await DB.del(id); list();
      };
    };
  });
  toTop();
}

// ---------- 画面：紙に印刷する版 ----------
function paper() {
  const P = B.種類.person, H = B.種類.shop;
  app.innerHTML = `
  <header class="bar"><button class="back" id="back">‹ 戻る</button><h1>紙に印刷する版</h1></header>
  <main>
    <p class="lead">${phrase('電池が切れたときのために、印刷して持っておく空欄の同意書です。文面はスマホの版と同じです。')}</p>
    <button class="btn sub" data-k="person">${esc(P.名)}（空欄）</button>
    <button class="btn sub" data-k="shop">${esc(H.名)}（空欄）</button>
    <p class="note">${phrase('押すと共有の窓が開きます。「プリント」で印刷、「“ファイル”に保存」で保存できます。')}</p>
    <p class="missing" id="miss" hidden></p>
  </main>`;
  app.querySelector('#back').onclick = home;
  app.querySelectorAll('[data-k]').forEach(b => b.onclick = () => {
    if (!hasContact()) { const m = app.querySelector('#miss'); m.hidden = false; m.textContent = NO_CONTACT; return; }
    const K = B.種類[b.dataset.k];
    const page = drawPage({ blank: b.dataset.k });
    const buf = makePdf([{ jpg: page.toDataURL('image/jpeg', 0.92), w: page.width, h: page.height }], { title: `${K.名}（空欄）`, when: new Date() });
    shareFile(buf, `同意書_空欄_${K.名}.pdf`);
  });
  toTop();
}

// ---------- 画面：連絡先の設定 ----------
function settings() {
  const c = S.contact;
  app.innerHTML = `
  <header class="bar"><button class="back" id="back">‹ 戻る</button><h1>連絡先の設定</h1></header>
  <main>
    <p class="lead">${phrase('同意書の「連絡先」に載ります。電話かメールのどちらかは必ず入れてください。この端末の中だけに保存します。')}</p>
    <div class="field"><label for="c-name">名前</label><input type="text" id="c-name" value="${esc(c.name)}" autocomplete="off"></div>
    <div class="field"><label for="c-tel">電話</label><input type="tel" id="c-tel" value="${esc(c.tel)}" autocomplete="off"></div>
    <div class="field"><label for="c-mail">メール</label><input type="email" id="c-mail" value="${esc(c.mail)}" autocomplete="off" autocapitalize="none"></div>
    <p class="note">いつも載る窓口：${keepWords(esc(B.取りやめの窓口))}</p>
    <p class="missing" id="miss" hidden></p>
    <button class="btn" id="save">保存する</button>
  </main>`;
  const $ = s => app.querySelector(s);
  $('#back').onclick = home;
  $('#save').onclick = () => {
    const c2 = { name: $('#c-name').value.trim() || 'EDIT ROOM 山内一輝', tel: $('#c-tel').value.trim(), mail: $('#c-mail').value.trim() };
    if (!c2.tel && !c2.mail) { $('#miss').hidden = false; $('#miss').textContent = '電話かメールのどちらかを入れてください'; $('#c-tel').classList.add('need'); $('#c-mail').classList.add('need'); return; }
    S.contact = c2;
    keep('doui.contact', S.contact);
    home();
  };
  toTop();
}

// ---------- 署名の欄 ----------
function signaturePad(canvas, onChange) {
  const g = canvas.getContext('2d');
  let dpr = 1, strokes = [], cur = null;
  const LW = 3;
  function resize() {
    const r = canvas.getBoundingClientRect();
    if (!r.width || !r.height) return; // 隠れている間は描き直さない（「読む」の画面を開いている間）
    dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
    canvas.width = Math.max(1, Math.round(r.width * dpr));
    canvas.height = Math.max(1, Math.round(r.height * dpr));
    redraw();
  }
  function stroke(ctx, pts) {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    if (pts.length === 1) ctx.lineTo(pts[0].x + 0.01, pts[0].y);
    for (let i = 1; i < pts.length - 1; i++) {
      ctx.quadraticCurveTo(pts[i].x, pts[i].y, (pts[i].x + pts[i + 1].x) / 2, (pts[i].y + pts[i + 1].y) / 2);
    }
    if (pts.length > 1) { const l = pts[pts.length - 1]; ctx.lineTo(l.x, l.y); }
    ctx.stroke();
  }
  function pen(ctx, w) { ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#141414'; ctx.lineWidth = w; }
  function redraw() {
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, canvas.width, canvas.height);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    pen(g, LW);
    strokes.forEach(s => stroke(g, s));
  }
  const pos = e => { const r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  canvas.addEventListener('pointerdown', e => {
    e.preventDefault();
    try { canvas.setPointerCapture(e.pointerId); } catch (_) { /* なくてもよい */ }
    cur = [pos(e)]; strokes.push(cur); redraw();
  });
  canvas.addEventListener('pointermove', e => {
    if (!cur) return;
    e.preventDefault();
    const evs = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
    (evs.length ? evs : [e]).forEach(ev => cur.push(pos(ev)));
    redraw();
  });
  const end = () => { if (!cur) return; cur = null; onChange(); };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  resize();
  return {
    resize,
    clear() { strokes = []; redraw(); onChange(); },
    // 線の長さの合計（点を1つ打っただけの物を署名と数えない）
    length() {
      let L = 0;
      strokes.forEach(s => { for (let i = 1; i < s.length; i++) L += Math.hypot(s[i].x - s[i - 1].x, s[i].y - s[i - 1].y); });
      return L;
    },
    // 署名の所だけを切り出し、2倍の細かさで描き直す
    exportCanvas() {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      strokes.forEach(s => s.forEach(p => { x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y); }));
      const m = 8, k = 2;
      const c = document.createElement('canvas');
      c.width = Math.ceil((x1 - x0 + m * 2) * k); c.height = Math.ceil((y1 - y0 + m * 2) * k);
      const x = c.getContext('2d');
      x.setTransform(k, 0, 0, k, (m - x0) * k, (m - y0) * k);
      pen(x, LW);
      strokes.forEach(s => stroke(x, s));
      return c;
    },
  };
}

// ---------- A4 の1枚を描く（200dpi） ----------
const PW = 1654, PH = 2339, MG = 150;
const FONT = '"Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif';
const NO_HEAD = '、。，．・：；？！ー…‥）」』】〕〉》’”ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ,.:;?!)]}%';
const NO_TAIL = '（「『【〔〈《‘“([{';

function tokens(s) {
  const out = [];
  // 全角の空き（　）は字として扱う。日付の欄の「　　年」の空きを消さないため
  // 「EDIT ROOM」「しそチャンNET」は1つの語として、途中で折らない
  (String(s).match(/EDIT ROOM|しそチャンNET|[A-Za-z0-9@._\-]+|\n|[ \t]+|./gu) || []).forEach(t => { if (t.length > 16) out.push(...t); else out.push(t); });
  return out;
}
function wrapRaw(g, s, w) {
  const out = []; let line = '';
  for (const t of tokens(s)) {
    if (t === '\n') { out.push(line); line = ''; continue; }
    const cand = line + t;
    if (line && g.measureText(cand).width > w) {
      if (/^[ \t]+$/.test(t)) { out.push(line); line = ''; continue; }
      const chars = [...line];
      if ((NO_HEAD.includes(t[0]) || NO_TAIL.includes(chars[chars.length - 1])) && chars.length > 1) {
        const carry = chars.pop(); out.push(chars.join('')); line = carry + t;
      } else { out.push(line); line = t; }
    } else line = /^[ \t]+$/.test(t) && !line ? '' : cand;
  }
  if (line) out.push(line);
  return out.map(l => l.replace(/[ \t]+$/, ''));
}
// 最後の行が5字以下になるときは、幅を狭めて字を下の行へ送る（行末の余りを作らない）。
// 同じ行数のまま読点・句点の後で折れる幅があれば、そこで折る（「了/承します」のように語の途中で割らない）
function wrap(g, s, w) {
  const a = wrapRaw(g, s, w);
  const short = L => L.length > 1 && [...L[L.length - 1]].length <= 5;
  if (!short(a)) return a;
  let first = null;
  for (let k = 1; k <= 30; k++) {
    const b = wrapRaw(g, s, w * (1 - k * 0.015));
    if (b.length > a.length) break;
    if (short(b)) continue;
    if (!first) first = b;
    if (/[、。）」]$/.test(b[b.length - 2])) return b;
  }
  return first || a;
}

// 1字を小さな紙に描いて、墨の左端が描き始めから何 px 右かを測る（measureText の値は WebKit で返らないため）
const INK_LEFT = {};
function inkLeft(ch, font) {
  const k = font + '|' + ch;
  if (k in INK_LEFT) return INK_LEFT[k];
  const c = document.createElement('canvas'); c.width = 200; c.height = 200;
  const g = c.getContext('2d'); g.font = font; g.fillStyle = '#000'; g.textBaseline = 'alphabetic'; g.fillText(ch, 20, 150);
  const d = g.getImageData(0, 0, 200, 200).data; let m = 200;
  for (let y = 0; y < 200; y++) for (let x = 0; x < m; x++) if (d[(y * 200 + x) * 4 + 3] > 100) { m = x; break; }
  return (INK_LEFT[k] = m === 200 ? 0 : m - 20);
}

function drawPage(o) {
  // 字はなるべく大きく。下の記録の行に届かない一番大きい倍率で描く
  // 0.05 刻みで当たりを付け、そこから 0.01 刻みで大きい方へ詰める（下に空きを残さない）
  for (let sc = 1.3; sc > 0.69; sc -= 0.05) {
    const r = layout(o, sc); if (!r.fit) continue;
    for (let up = 0.04; up > 0.005; up -= 0.01) { if (sc + up > 1.3) continue; const r2 = layout(o, sc + up); if (r2.fit) return r2.canvas; }
    return r.canvas;
  }
  return layout(o, 0.7).canvas;
}
function layout(o, sc) {
  const cv = document.createElement('canvas');
  cv.width = PW; cv.height = PH;
  const g = cv.getContext('2d');
  g.fillStyle = '#fff'; g.fillRect(0, 0, PW, PH);
  const R = o.rec, blank = !R;
  const kind = R ? R.kind : o.blank, K = B.種類[kind], isP = kind === 'person';
  const f = n => Math.round(n * sc);
  const font = (size, w) => { g.font = `${w || 400} ${f(size)}px ${FONT}`; };
  const W = PW - MG * 2;
  const INK = '#1c1c1c', GRAY = '#555', LINE = '#444';
  let y = MG;

  // 題
  g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'alphabetic';
  font(60, 700); y += f(60); g.fillText(K.名, PW / 2, y);
  g.textAlign = 'left'; y += f(46);

  // 表（左に見出し・右に中身）
  function table(rows, opt) {
    const lw = f(opt && opt.lw || 340), pad = f(18), fsz = 30, lh = f(30 * 1.5);
    const top = y, cuts = [];
    rows.forEach(([label, value, minH]) => {
      font(26, 600); const ll = wrap(g, label, lw - pad * 2);
      font(fsz, 400); const vl = typeof value === 'string' && value ? wrap(g, value, W - lw - pad * 2) : [];
      const h = Math.max(f(minH || 74), pad * 2 + Math.max(ll.length * f(26 * 1.45), vl.length * lh));
      g.fillStyle = '#f2efe9'; g.fillRect(MG, y, lw, h);
      g.fillStyle = GRAY; font(26, 600);
      const lt = y + (h - ll.length * f(26 * 1.45)) / 2;
      ll.forEach((t, i) => g.fillText(t, MG + pad, lt + f(26) + i * f(26 * 1.45) - f(4)));
      g.fillStyle = INK; font(fsz, 400);
      const vt = y + (h - vl.length * lh) / 2;
      vl.forEach((t, i) => g.fillText(t, MG + lw + pad, vt + f(fsz) + i * lh - f(4)));
      if (typeof value === 'object' && value && value.draw) value.draw(MG + lw, y, W - lw, h);
      y += h; cuts.push(y);
    });
    g.lineWidth = 2; g.strokeStyle = LINE;
    cuts.slice(0, -1).forEach(cy => { g.beginPath(); g.moveTo(MG, cy); g.lineTo(MG + W, cy); g.stroke(); });
    g.strokeRect(MG, top, W, y - top);
    g.beginPath(); g.moveTo(MG + lw, top); g.lineTo(MG + lw, y); g.stroke();
  }
  // 段落
  function para(text, size, opt) {
    font(size, (opt && opt.w) || 400); g.fillStyle = (opt && opt.color) || INK;
    const x = MG + ((opt && opt.indent) || 0), lh = f(size * 1.6);
    const lines = wrap(g, text, W - ((opt && opt.indent) || 0));
    lines.forEach(t => { y += lh; g.fillText(t, x, y - f(size * 0.42)); });
    return lines.length;
  }

  const J = R ? R.撮影 : {};
  table([
    [K.作品の欄, R ? J[K.作品の欄] : '', blank ? 90 : 74],
    ['撮影日', R ? jpDate(J.撮影日) : '　　　　年　　月　　日', 74],
    ['撮影場所', R ? (J.撮影場所 || '') : '', blank ? 90 : 74],
    ['制作', B.制作, 74],
  ]);
  y += f(24);

  para(R ? R.前文 : (isP ? K.前文.紙 : K.前文.代表), 31);
  y += f(12);

  // 印を付ける項目
  const marks = (R ? R.項目 : K.項目.map(it => ({ 文: it.文, 必須: !!it.必須, 印: false }))).map(it => ({ ...it, 文: (it.必須 ? '［必ず］' : '') + it.文 }));
  marks.forEach(it => {
    font(30, 400);
    const ind = f(60), box = f(34);
    const lines = wrap(g, it.文, W - ind);
    const lh = f(30 * 1.5);
    const top = y + f(10);
    g.lineWidth = 2.5; g.strokeStyle = INK;
    g.strokeRect(MG + f(4), top + f(6), box, box);
    if (it.印) {
      g.lineWidth = f(6); g.lineCap = 'round'; g.lineJoin = 'round';
      g.beginPath();
      g.moveTo(MG + f(4) + box * 0.2, top + f(6) + box * 0.52);
      g.lineTo(MG + f(4) + box * 0.42, top + f(6) + box * 0.76);
      g.lineTo(MG + f(4) + box * 0.84, top + f(6) + box * 0.22);
      g.stroke(); g.lineCap = 'butt';
    }
    g.fillStyle = INK;
    // 行の頭の字の左の空き（「［」は大きい）を、ほかの行の頭の字とそろえる
    lines.forEach((t, i) => g.fillText(t, MG + ind - (inkLeft(t[0], g.font) - inkLeft('番', g.font)), top + f(30) + f(4) + i * lh));
    y = top + Math.max(box + f(6), lines.length * lh) + f(6);
  });
  y += f(14);

  // ご確認・お約束
  function bullets(head, arr) {
    if (!arr.length) return;
    font(28, 700); g.fillStyle = INK; y += f(28 * 1.6); g.fillText(head, MG, y - f(10));
    arr.forEach(t => {
      font(27, 400);
      const lines = wrap(g, t, W - f(36)); const lh = f(27 * 1.55);
      lines.forEach((s, i) => { y += lh; if (i === 0) g.fillText('・', MG, y - f(11)); g.fillText(s, MG + f(36), y - f(11)); });
    });
    y += f(8);
  }
  bullets('ご確認', K.確認);
  bullets('EDIT ROOM のお約束', R ? R.約束 : yakusoku(K));
  y += f(10);

  // 名前・署名・日時
  const N = R ? R.名前 : null;
  let rows;
  if (isP) {
    if (blank) rows = [['お名前（書く方）', '', 90], ['保護者が書くとき\n出演する方のお名前', '', 90], ['保護者が書くとき\n続柄', '', 74]];
    else if (R.書く方 === '本人') rows = [['お名前', N.お名前]];
    else rows = [['出演する方のお名前', N.出演する方のお名前], ['保護者のお名前', N.保護者のお名前], ['続柄', N.続柄]];
  } else {
    rows = blank ? [['お店・団体の名前', '', 90], ['お名前', '', 90], ['肩書き', '', 74]]
      : [['お店・団体の名前', N.お店・団体の名前], ['お名前', N.お名前], ['肩書き', N.肩書き || '']];
  }
  const sigCell = {
    draw(x, y0, w, h) {
      const s = o.sig; if (!s) return;
      const p = f(14), bw = w - p * 2, bh = h - p * 2;
      const k = Math.min(bw / s.width, bh / s.height, 1.6);
      const dw = s.width * k, dh = s.height * k;
      g.drawImage(s, x + p + (bw - dw) / 2, y0 + p + (bh - dh) / 2, dw, dh);
    },
  };
  rows.push(['署名', sigCell, 230]);
  rows.push([blank ? '日付' : '署名した日時', blank ? '　　　　年　　月　　日' : `${R.端末の時刻}（端末の時刻）`, 74]);
  table(rows);
  y += f(20);

  // 連絡先
  const CL = R ? R.連絡先 : contactLines();
  font(25, 400); const ci = Math.ceil(g.measureText('連絡先：').width);
  CL.forEach((t, i) => para(i ? t : `連絡先：${t}`, 25, { color: GRAY, indent: i ? ci : 0 }));

  // 下の記録の行
  const foot = R
    ? [`記録　文面の版 ${R.版}　／　確認の番号 ${R.確認の番号.slice(0, 16).replace(/(.{4})(?=.)/g, '$1 ')}`,
       'この同意書は、スマホの画面への手書きの署名で作りました。確認の番号は、書いた内容と署名から計算した値です。']
    : [`文面の版 ${B.版}　／　EDIT ROOM`];
  font(21, 400);
  const footLines = foot.flatMap(t => wrap(g, t, W));
  const fy = PH - MG + f(40) - footLines.length * f(21 * 1.5);
  const fit = y + f(50) <= fy;
  g.fillStyle = '#777';
  footLines.forEach((t, i) => g.fillText(t, MG, fy + f(21) + i * f(21 * 1.5)));
  return { canvas: cv, fit };
}

// ---------- PDF を組む（JPEG を1枚ずつ貼るだけの小さな PDF） ----------
function utf16hex(s) {
  let h = 'FEFF';
  for (let i = 0; i < s.length; i++) h += s.charCodeAt(i).toString(16).toUpperCase().padStart(4, '0');
  return `<${h}>`;
}
function pdfDate(d) {
  const off = -d.getTimezoneOffset(), sg = off >= 0 ? '+' : '-', a = Math.abs(off);
  return `D:${d.getFullYear()}${p2(d.getMonth() + 1)}${p2(d.getDate())}${p2(d.getHours())}${p2(d.getMinutes())}${p2(d.getSeconds())}${sg}${p2(Math.floor(a / 60))}'${p2(a % 60)}'`;
}
function makePdf(pages, meta) {
  const enc = new TextEncoder();
  const chunks = []; let len = 0; const offs = [];
  const put = x => { const b = typeof x === 'string' ? enc.encode(x) : x; chunks.push(b); len += b.length; };
  const obj = (n, body) => { offs[n] = len; put(`${n} 0 obj\n`); body(); put('\nendobj\n'); };
  put('%PDF-1.4\n'); put(new Uint8Array([0x25, 0xE2, 0xE3, 0xCF, 0xD3, 0x0A]));
  const n = pages.length;
  // 1 目録・2 ページの束・3 情報・その後に 1ページあたり 3つ（ページ・画像・描く命令）
  const pageNo = i => 4 + i * 3;
  obj(1, () => put('<< /Type /Catalog /Pages 2 0 R >>'));
  obj(2, () => put(`<< /Type /Pages /Count ${n} /Kids [${pages.map((_, i) => `${pageNo(i)} 0 R`).join(' ')}] >>`));
  const info = [`/Title ${utf16hex(meta.title || '')}`, `/Author ${utf16hex(B.制作)}`, `/Creator (EDIT ROOM doui ${VER})`, `/CreationDate (${pdfDate(meta.when || new Date())})`];
  if (meta.hash) info.push(`/Keywords (sha256:${meta.hash})`);
  if (meta.record) info.push(`/Subject ${utf16hex(JSON.stringify(meta.record))}`);
  obj(3, () => put(`<< ${info.join(' ')} >>`));
  const A4W = 595.28, A4H = 841.89;
  pages.forEach((pg, i) => {
    const bin = atob(pg.jpg.split(',')[1]);
    const bytes = new Uint8Array(bin.length);
    for (let j = 0; j < bin.length; j++) bytes[j] = bin.charCodeAt(j);
    const P = pageNo(i), IM = P + 1, CT = P + 2;
    obj(P, () => put(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${A4W} ${A4H}] /Resources << /XObject << /Im0 ${IM} 0 R >> >> /Contents ${CT} 0 R >>`));
    obj(IM, () => { put(`<< /Type /XObject /Subtype /Image /Width ${pg.w} /Height ${pg.h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${bytes.length} >>\nstream\n`); put(bytes); put('\nendstream'); });
    const cmd = `q ${A4W} 0 0 ${A4H} 0 0 cm /Im0 Do Q`;
    obj(CT, () => put(`<< /Length ${cmd.length} >>\nstream\n${cmd}\nendstream`));
  });
  const total = 4 + n * 3;
  const xref = len;
  put(`xref\n0 ${total}\n0000000000 65535 f \n`);
  for (let k = 1; k < total; k++) put(`${String(offs[k]).padStart(10, '0')} 00000 n \n`);
  const id = (meta.hash || 'D0' + Date.now().toString(16)).slice(0, 32).padEnd(32, '0');
  put(`trailer\n<< /Size ${total} /Root 1 0 R /Info 3 0 R /ID [<${id}> <${id}>] >>\nstartxref\n${xref}\n%%EOF\n`);
  const out = new Uint8Array(len); let p = 0;
  chunks.forEach(c => { out.set(c, p); p += c.length; });
  return out.buffer;
}

// ---------- SHA-256（端末の機能が使えないときは自前で計算） ----------
async function sha256(text) {
  const data = new TextEncoder().encode(text);
  if (window.crypto && crypto.subtle) {
    const d = await crypto.subtle.digest('SHA-256', data);
    return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join('');
  }
  return sha256js(data);
}
function sha256js(bytes) {
  const K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];
  const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const l = bytes.length, nb = ((l + 9 + 63) >> 6) << 6;
  const m = new Uint8Array(nb); m.set(bytes); m[l] = 0x80;
  const dv = new DataView(m.buffer);
  dv.setUint32(nb - 8, Math.floor(l / 0x20000000)); dv.setUint32(nb - 4, (l * 8) >>> 0);
  const w = new Uint32Array(64);
  const r = (x, n) => (x >>> n) | (x << (32 - n));
  for (let o = 0; o < nb; o += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(o + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = r(w[i - 15], 7) ^ r(w[i - 15], 18) ^ (w[i - 15] >>> 3), s1 = r(w[i - 2], 17) ^ r(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let i = 0; i < 64; i++) {
      const t1 = (h + (r(e, 6) ^ r(e, 11) ^ r(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) >>> 0;
      const t2 = ((r(a, 2) ^ r(a, 13) ^ r(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    H[0] = (H[0] + a) >>> 0; H[1] = (H[1] + b) >>> 0; H[2] = (H[2] + c) >>> 0; H[3] = (H[3] + d) >>> 0;
    H[4] = (H[4] + e) >>> 0; H[5] = (H[5] + f) >>> 0; H[6] = (H[6] + g) >>> 0; H[7] = (H[7] + h) >>> 0;
  }
  return H.map(x => x.toString(16).padStart(8, '0')).join('');
}

// ---------- 起動 ----------
window.DOUI = { drawPage, makePdf, sha256, sha256js, wrap, DB, S, VER }; // 検査用
if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
  navigator.serviceWorker.register('sw.js').catch(() => { /* 使えなくても動く */ });
}
if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
home();
})();
