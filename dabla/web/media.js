/* دَبْلَة · وضع «من صوت أو فيديو»: رفع ← تفريغ وتصحيح ← مراجعة البطاقات ← أنميشن على الصوت الأصلي */
(() => {
  const $ = id => document.getElementById(id);
  const KEYM = 'dabla_media_v1';
  let M = { id: null, end: 0, theme: 'dabla', title: '', credit: '', outro: '', outroSub: '', caption: '', cards: [], job: null };
  let pollA = null, pollR = null;
  const fmt = s => { s = Math.max(0, s || 0); return Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0'); };
  const say = (id, m, warn) => { const e = $(id); e.textContent = m; e.style.color = warn ? 'var(--gold)' : 'var(--mint)'; };
  const save = () => localStorage.setItem(KEYM, JSON.stringify(M));
  try { Object.assign(M, JSON.parse(localStorage.getItem(KEYM) || '{}')); } catch (e) { }

  function project() {
    return { cards: M.cards, end: M.end, theme: M.theme, title: M.title, credit: M.credit, outro: M.outro, outroSub: M.outroSub, words: M.words || [], visuals: M.visuals !== false };
  }
  function preview(t) {
    const f = $('mPreview'); if (!f.contentWindow) return;
    f.contentWindow.postMessage({ project: project(), t }, '*');
  }
  function playAt(t) {
    const a = $('mAudio'); if (!a.src) return;
    a.currentTime = Math.max(0, t - .2); a.play().catch(() => { });
  }
  $('mAudio').ontimeupdate = () => { if (!$('mAudio').paused) preview($('mAudio').currentTime); };

  function readMeta() {
    M.title = $('mTitle').value.trim(); M.credit = $('mCredit').value.trim(); M.outro = $('mOutro').value.trim(); M.outroSub = $('mOutroSub').value.trim();
    save();
  }
  ['mTitle', 'mCredit', 'mOutro', 'mOutroSub'].forEach(id => $(id).oninput = () => { readMeta(); preview(M.cards[0] ? M.cards[0].lines[0].s + 1 : 1); });
  function themeChips() {
    document.querySelectorAll('#mTheme .choice').forEach(b => {
      b.classList.toggle('active', b.dataset.value === M.theme);
      b.onclick = () => { M.theme = b.dataset.value; save(); themeChips(); const c = M.cards.find(c => c.kind === 'quote') || M.cards[0]; preview(c ? c.lines[c.lines.length - 1].s + .8 : 1); };
    });
  }

  function cardEl(c, i) {
    const box = document.createElement('div'); box.className = 'scene'; box.style.display = 'block';
    if (c.review) box.style.borderColor = 'var(--gold)';
    const head = document.createElement('div'); head.className = 'row'; head.style.marginBottom = '8px';
    const num = document.createElement('span'); num.className = 'num'; num.textContent = i + 1; num.style.flex = '0 0 30px';
    const tm = document.createElement('small'); tm.textContent = fmt(c.lines[0].s) + (c.review ? ' · ⚠ راجع النص' : ''); tm.style.flex = '0 0 auto'; tm.style.color = c.review ? 'var(--gold)' : 'var(--muted)';
    const lab = document.createElement('input'); lab.value = c.label || ''; lab.placeholder = 'عنوان البطاقة'; lab.maxLength = 40;
    lab.className = 'fieldlike'; Object.assign(lab.style, { background: '#0c1119', border: '1px solid #384353', borderRadius: '10px', color: 'var(--txt)', padding: '8px' });
    lab.oninput = () => { c.label = lab.value; save(); };
    head.append(num, tm, lab);
    const ta = document.createElement('textarea'); ta.value = c.lines.map(l => l.text).join('\n'); ta.rows = Math.max(2, c.lines.length);
    Object.assign(ta.style, { width: '100%', background: '#0c1119', border: '1px solid #384353', borderRadius: '10px', color: 'var(--txt)', padding: '10px', lineHeight: '1.9', fontSize: '15px' });
    ta.oninput = () => {
      const ls = ta.value.split('\n').map(x => x.trim()).filter(Boolean);
      const nextS = M.cards[i + 1] ? M.cards[i + 1].lines[0].s : M.end;
      c.lines = ls.map((t, k) => ({ text: t.slice(0, 160), s: c.lines[k] ? c.lines[k].s : Math.min(nextS - .4, (c.lines[k - 1] ? c.lines[k - 1].s : c.lines[0].s) + 1.2) }));
      if (!c.lines.length) c.lines = [{ text: '', s: tmS }];
      delete c.review; save();
    };
    const tmS = c.lines[0].s;
    const row = document.createElement('div'); row.className = 'row'; row.style.marginTop = '8px';
    const kind = document.createElement('select'); [['talk', 'كلام'], ['quote', 'نص بإطار (آية/ذكر)'], ['list', 'قائمة']].forEach(([v, t]) => { const o = document.createElement('option'); o.value = v; o.textContent = t; kind.append(o); }); kind.value = c.kind;
    const cnt = document.createElement('input'); cnt.value = c.count || ''; cnt.placeholder = 'عدد التكرار'; cnt.maxLength = 20;
    [kind, cnt].forEach(x => Object.assign(x.style, { background: '#0c1119', border: '1px solid #384353', borderRadius: '10px', color: 'var(--txt)', padding: '8px' }));
    kind.onchange = () => { c.kind = kind.value; save(); prev.click(); };
    cnt.oninput = () => { c.count = cnt.value; save(); };
    const prev = document.createElement('button'); prev.className = 'secondary'; prev.textContent = '▶ معاينة';
    prev.onclick = () => { const end = M.cards[i + 1] ? M.cards[i + 1].lines[0].s : M.end; preview(Math.min(end - .4, c.lines[c.lines.length - 1].s + 1.2)); playAt(c.lines[0].s); };
    const del = document.createElement('button'); del.className = 'danger'; del.textContent = 'حذف';
    del.onclick = () => { if (!confirm('تحذف هذه البطاقة؟ صوتها يبقى بدون كتابة.')) return; M.cards.splice(i, 1); save(); renderCards(); };
    row.append(kind, cnt, prev, del);
    box.append(head, ta, row);
    return box;
  }
  function renderCards() {
    const root = $('mCards'); root.innerHTML = '';
    M.cards.forEach((c, i) => root.append(cardEl(c, i)));
  }
  function showEditor() {
    if (!M.id || !M.cards.length) return;
    $('mEdit').style.display = '';
    $('mTitle').value = M.title || ''; $('mCredit').value = M.credit || ''; $('mOutro').value = M.outro || ''; $('mOutroSub').value = M.outroSub || '';
    $('mCap').value = M.caption || '';
    const a = $('mAudio'); a.src = 'api/media/' + M.id + '/audio?k=' + encodeURIComponent((localStorage.getItem('dabla_key') || localStorage.getItem('mk') || '')); a.style.display = '';
    $('mVis').checked = M.visuals !== false; themeChips(); renderCards(); setTimeout(() => preview(M.cards[0].lines[M.cards[0].lines.length - 1].s + 1), 400);
  }

  async function api(path, opt = {}) {
    opt.headers = Object.assign({ 'X-Key': (localStorage.getItem('dabla_key') || localStorage.getItem('mk') || '') }, opt.headers || {});
    const r = await fetch('api' + path, opt);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || j.error || ('خطأ ' + r.status));
    return j;
  }

  $('mFile').onchange = e => {
    const f = e.target.files[0]; if (!f) return;
    if (f.size > 300 * 1048576) { say('mStatus', 'الملف أكبر من 300 ميگا.', 1); return; }
    const fd = new FormData(); fd.append('file', f);
    const x = new XMLHttpRequest(); x.open('POST', 'api/media'); x.setRequestHeader('X-Key', (localStorage.getItem('dabla_key') || localStorage.getItem('mk') || ''));
    x.upload.onprogress = ev => { if (ev.lengthComputable) { const p = Math.round(ev.loaded / ev.total * 100); $('mProg').style.width = (p * .3) + '%'; say('mStatus', 'أرفع الملف… ' + p + '٪'); } };
    x.onload = () => {
      let j = {}; try { j = JSON.parse(x.responseText); } catch (er) { }
      if (x.status !== 200) { say('mStatus', 'فشل الرفع: ' + (j.detail || j.error || x.status), 1); return; }
      M = { id: j.id, end: 0, theme: 'dabla', title: '', credit: '', outro: '', outroSub: '', caption: '', cards: [], job: null }; save();
      $('mEdit').style.display = 'none'; pollAnalyze();
    };
    x.onerror = () => say('mStatus', 'انقطع الاتصال أثناء الرفع.', 1);
    x.send(fd); e.target.value = '';
  };
  const STG = { queued: 32, audio: 38, asr: 50, plan: 70, ready: 100 };
  function pollAnalyze() {
    clearTimeout(pollA);
    api('/media/' + M.id).then(s => {
      $('mProg').style.width = (STG[s.stage] || 40) + '%';
      say('mStatus', (s.msg || '') + (s.duration ? ' · المدة ' + fmt(s.duration) : ''), s.stage === 'error');
      if (s.stage === 'ready') {
        const p = s.plan || {};
        Object.assign(M, { end: s.end, theme: p.theme || 'dabla', title: p.title || '', caption: p.caption || '', cards: p.cards || [], words: s.words || [], visuals: true }); save();
        say('mStatus', '✓ جاهز للمراجعة · ' + M.cards.length + ' بطاقة' + (p.source === 'llm' ? '' : ' · ⚠ بدون تصحيح آلي، راجع النص'), p.source !== 'llm');
        showEditor(); return;
      }
      if (s.stage === 'error') return;
      pollA = setTimeout(pollAnalyze, 2500);
    }).catch(err => { say('mStatus', err.message, 1); pollA = setTimeout(pollAnalyze, 5000); });
  }

  $('mRender').onclick = async () => {
    readMeta();
    const cards = M.cards.map(c => ({ label: c.label, kind: c.kind, count: c.count, lines: c.lines.filter(l => l.text.trim()) })).filter(c => c.lines.length);
    if (!cards.length) { say('mRStatus', 'ما أكو بطاقات.', 1); return; }
    $('mRender').disabled = true; $('mResult').style.display = 'none';
    try {
      const j = await api('/render-media', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ media: M.id, cards, end: M.end, theme: M.theme, title: M.title, credit: M.credit, outro: M.outro, outroSub: M.outroSub, caption: $('mCap').value, visuals: M.visuals !== false }) });
      M.job = j.id; save(); pollRender();
    } catch (e) { say('mRStatus', 'ما بدأ الإنتاج: ' + e.message, 1); $('mRender').disabled = false; }
  };
  function pollRender() {
    clearTimeout(pollR);
    api('/jobs/' + M.job).then(j => {
      $('mRProg').style.width = (j.pct || 0) + '%';
      say('mRStatus', (j.msg || '') + (j.stage !== 'done' && j.stage !== 'error' ? ' · ' + (j.pct || 0) + '٪' : ''), j.stage === 'error');
      if (j.stage === 'done') {
        const u = 'api/jobs/' + j.id + '/final.mp4?k=' + encodeURIComponent((localStorage.getItem('dabla_key') || localStorage.getItem('mk') || ''));
        $('mVideo').src = u; $('mDl').href = u; $('mResult').style.display = ''; $('mRender').disabled = false;
        say('mRStatus', '✓ جاهز · ' + j.duration + ' ثانية · 1080×1920'); return;
      }
      if (j.stage === 'error') { $('mRender').disabled = false; return; }
      pollR = setTimeout(pollRender, 2500);
    }).catch(() => { pollR = setTimeout(pollRender, 5000); });
  }
  $('mVis').onchange = () => { M.visuals = $('mVis').checked; save(); const c = M.cards[1] || M.cards[0]; if (c) preview(c.lines[c.lines.length - 1].s + 1); };
  $('mCopy').onclick = () => navigator.clipboard.writeText($('mCap').value).then(() => say('mRStatus', '✓ نُسخ الكابشن'));
  $('mCap').oninput = () => { M.caption = $('mCap').value; save(); };

  // استرجاع آخر حالة
  $('mPreview').onload = () => { if (M.cards.length) showEditor(); };
  if (M.id && !M.cards.length) pollAnalyze();
  if (M.job) api('/jobs/' + M.job).then(j => { if (j.stage !== 'error') pollRender(); }).catch(() => { });
})();
