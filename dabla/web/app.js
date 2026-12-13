/* دَبْلَة · منطق الواجهة — يتكلم ويّا الخادم (/api) ويحفظ المشروع محلياً */
const $ = id => document.getElementById(id);
const LS = { key: 'dabla_key', pj: 'dabla_project_v3', checks: 'dabla_checks', jobs: 'dabla_jobs' };
let KEY = localStorage.getItem(LS.key) || localStorage.getItem('mk') || '';   // نفس كلمة مرور مونتير
let CFG = null, active = 0, previewReady = false, pollT = null;
let PJ = { idea: '', kind: 'شرح مبسط', platform: 'Instagram Reels', duration: 30, style: 'رسوم توضيحية', voice: 'عراقي رجالي', title: '', caption: '', lines: [], bg: null, bgName: '' };
const TYPES = { hook: 'افتتاحية', fact: 'معلومة', icons: 'أيقونات', number: 'رقم', compare: 'مقارنة', list: 'صح/خطأ', steps: 'خطوات', warning: 'تنبيه', cta: 'دعوة للتفاعل' };

/* ── اتصال ── */
async function api(path, opt = {}) {
  opt.headers = Object.assign({ 'X-Key': KEY }, opt.headers || {});
  const r = await fetch('api' + path, opt);
  if (r.status === 401) { showLogin(); throw new Error('كلمة السر'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || j.error || ('خطأ ' + r.status));
  return j;
}
const post = (p, b) => api(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });

/* ── تبويبات ── */
function setTab(id) { document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === id)); document.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('active', b.dataset.tab === id)); const v = $(id); window.scrollTo({ top: Math.max(0, v.getBoundingClientRect().top + scrollY - (innerWidth < 760 ? 140 : 150)), behavior: 'smooth' }); if (id === 'scenes') sendPreview(); if (id === 'export') loadConfig(); }
document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => setTab(b.dataset.tab));
$('startNow').onclick = () => { setTab('studio'); $('idea').focus(); };

/* ── اختيارات بشكل أزرار ── */
function chips(id, key, cb) { const root = $(id); root.querySelectorAll('.choice').forEach(b => { b.classList.toggle('active', String(PJ[key]) === b.dataset.value); b.onclick = () => { PJ[key] = key === 'duration' ? Number(b.dataset.value) : b.dataset.value; root.querySelectorAll('.choice').forEach(x => x.classList.toggle('active', x === b)); save(); cb && cb(); }; }); }

/* ── السيناريو ── */
async function generate() {
  const idea = $('idea').value.trim(); if (!idea) { status('studioStatus', 'اكتب الفكرة أولاً حتى نبدأ.', 1); return; }
  Object.assign(PJ, { idea, kind: $('kind').value, platform: $('platform').value });
  $('generate').disabled = true; status('studioStatus', '✦ أكتب السيناريو وأختار المشاهد… (ثواني)');
  try {
    const j = await post('/script', { idea, kind: PJ.kind, duration: PJ.duration, voice: PJ.voice });
    Object.assign(PJ, { title: j.title || idea, caption: j.caption || '', lines: j.lines });
    status('studioStatus', j.source === 'llm' ? '✓ السيناريو جاهز. راجعه وعدّل المشاهد قبل الإنتاج.' : '⚠ النموذج اللغوي غير متاح، استخدمت قالباً محلياً بسيطاً — عدّل النص يدوياً.' + (j.error ? ' (' + j.error.slice(0, 80) + ')' : ''), j.source !== 'llm');
    active = 0; save(); renderAll(); setTab('scenes');
  } catch (e) { status('studioStatus', 'تعذّر الاتصال بالخادم: ' + e.message, 1); }
  finally { $('generate').disabled = false; }
}
$('generate').onclick = generate;
$('example').onclick = () => { $('idea').value = 'ليش لازم نشرب ماي كافي بالصيف؟'; $('kind').value = 'شرح مبسط'; generate(); };

function scriptText() { return PJ.lines.map(l => l.text).join('\n'); }
$('resplit').onclick = () => {
  const ls = $('script').value.split(/\n+/).map(x => x.trim()).filter(Boolean);
  PJ.lines = ls.map((t, i) => { const old = PJ.lines[i] || { scene: { type: 'fact', emoji: '💡', title: t.split(/\s+/).slice(0, 5).join(' ') }, hot: [] }; return { text: t.slice(0, 199), hot: (old.hot || []).filter(h => t.includes(h)), scene: old.scene }; });
  active = Math.min(active, PJ.lines.length - 1); save(); renderAll(); status('sceneStatus', '✓ تم تحديث المشاهد من النص (جملة لكل سطر).');
};

/* ── قائمة المشاهد + المحرر ── */
function renderScenes() {
  const root = $('sceneList'); root.innerHTML = '';
  if (!PJ.lines.length) { root.innerHTML = '<p class="muted">أنشئ فكرة أولاً لتظهر المشاهد.</p>'; return; }
  PJ.lines.forEach((l, i) => {
    const el = document.createElement('div'); el.className = 'scene' + (i === active ? ' active' : '');
    const n = document.createElement('span'); n.className = 'num'; n.textContent = i + 1;
    const p = document.createElement('p'); p.textContent = l.text; const sm = document.createElement('small'); sm.textContent = ' · ' + (TYPES[l.scene.type] || l.scene.type) + ' ' + (l.scene.emoji || ''); p.append(sm);
    const b = document.createElement('button'); b.className = 'ghost'; b.textContent = 'تعديل'; b.onclick = () => { active = i; renderScenes(); editScene(); sendPreview(); if (innerWidth < 760) $('editor').scrollIntoView({ behavior: 'smooth' }); };
    el.append(n, p, b); root.append(el);
  });
}
function itemsToText(sc) {
  if (sc.type === 'icons') return (sc.items || []).map(o => (o.emoji || '') + ' ' + (o.label || '')).join('\n');
  if (sc.type === 'list') return (sc.items || []).map(o => (o.ok === false ? '✗ ' : '✓ ') + (o.text || '')).join('\n');
  if (sc.type === 'steps') return (sc.items || []).join('\n');
  if (sc.type === 'compare') return [sc.right, sc.left].filter(Boolean).map(o => (o.emoji || '') + ' ' + (o.label || '')).join('\n');
  return '';
}
const EMO_RE = /^(\p{Extended_Pictographic}(️|‍\p{Extended_Pictographic})*)\s*/u;
function parseEmojiLine(s) { const m = s.match(EMO_RE); return m ? { emoji: m[1], label: s.slice(m[0].length).trim() } : { emoji: '✨', label: s.trim() }; }
function editScene() {
  const l = PJ.lines[active]; const on = !!l; $('editor').style.opacity = on ? 1 : .4; if (!on) return;
  const sc = l.scene; $('edText').value = l.text; $('edKicker').textContent = 'المشهد ' + String(active + 1).padStart(2, '0') + ' من ' + PJ.lines.length;
  document.querySelectorAll('#typeChips .choice').forEach(b => b.classList.toggle('active', b.dataset.value === sc.type));
  const t = sc.type, show = (id, v) => $(id).style.display = v ? '' : 'none';
  show('fEmoji', ['hook', 'fact', 'warning', 'cta'].includes(t)); show('fTitle', ['hook', 'fact', 'warning', 'cta'].includes(t)); show('fSub', t === 'cta');
  show('fItems', ['icons', 'list', 'steps', 'compare'].includes(t)); show('fNumber', t === 'number');
  $('edEmoji').value = sc.emoji || ''; $('edTitle').value = sc.title || ''; $('edSub').value = sc.sub || ''; $('edItems').value = itemsToText(sc);
  $('edValue').value = sc.value ?? ''; $('edUnit').value = sc.unit || ''; $('edLabel').value = sc.label || ''; $('edHot').value = (l.hot || []).join('، ');
  $('itemsHint').textContent = { icons: 'سطر لكل عنصر: إيموجي ثم كلمة — مثل: ☕ چاي', list: 'سطر لكل عنصر، ابدأ بـ ✓ للصح أو ✗ للخطأ', steps: 'سطر لكل خطوة', compare: 'سطرين: الأول يمين (الصح)، الثاني يسار' }[t] || '';
  $('prevScene').disabled = active <= 0; $('nextScene').disabled = active >= PJ.lines.length - 1;
}
function readEditor() {
  const l = PJ.lines[active]; if (!l) return; const t = l.scene.type;
  l.text = $('edText').value.replace(/\s+/g, ' ').trim().slice(0, 199);
  l.hot = $('edHot').value.split(/[،,]/).map(x => x.trim()).filter(x => x && l.text.includes(x));
  const sc = { type: t };
  if (['hook', 'fact', 'warning', 'cta'].includes(t)) { sc.emoji = $('edEmoji').value.trim() || '💡'; sc.title = $('edTitle').value.trim(); if (t === 'cta') sc.sub = $('edSub').value.trim(); }
  const ls = $('edItems').value.split(/\n/).map(x => x.trim()).filter(Boolean).slice(0, 4);
  if (t === 'icons') sc.items = ls.map(parseEmojiLine);
  if (t === 'list') sc.items = ls.map(x => ({ ok: !/^[✗✘x×❌]/i.test(x), text: x.replace(/^[✓✔✗✘x×❌✅]\s*/i, '') }));
  if (t === 'steps') sc.items = ls;
  if (t === 'compare') { const a = parseEmojiLine(ls[0] || '✅ صح'), b = parseEmojiLine(ls[1] || '❌ خطأ'); sc.right = a; sc.left = b; }
  if (t === 'number') { sc.value = Number(String($('edValue').value).replace(/[^\d.]/g, '')) || 0; sc.unit = $('edUnit').value.trim(); sc.label = $('edLabel').value.trim(); }
  l.scene = sc;
}
document.querySelectorAll('#typeChips .choice').forEach(b => b.onclick = () => {
  const l = PJ.lines[active]; if (!l) return; readEditor(); const old = l.scene, t = b.dataset.value, title = old.title || l.text.split(/\s+/).slice(0, 5).join(' ');
  const items = old.items && old.items.length ? old.items.map(o => typeof o === 'string' ? o : (o.label || o.text)) : ['أولاً', 'ثانياً', 'ثالثاً'];
  l.scene = { hook: { type: t, emoji: old.emoji || '🤔', title }, fact: { type: t, emoji: old.emoji || '💡', title }, warning: { type: t, emoji: '⚠️', title }, cta: { type: t, emoji: '👇', title: 'تابعنا', sub: 'للمزيد' },
    icons: { type: t, items: items.map(x => ({ emoji: '✨', label: x })) }, list: { type: t, items: items.map(x => ({ text: x, ok: true })) }, steps: { type: t, items },
    compare: { type: t, right: { emoji: '✅', label: items[0] || 'صح' }, left: { emoji: '❌', label: items[1] || 'خطأ' } }, number: { type: t, value: 3, unit: '', label: title } }[t];
  editScene(); save(); renderScenes(); sendPreview();
});
let edT; ['edText', 'edEmoji', 'edTitle', 'edSub', 'edItems', 'edValue', 'edUnit', 'edLabel', 'edHot'].forEach(id => $(id).addEventListener('input', () => { clearTimeout(edT); edT = setTimeout(() => { readEditor(); save(); renderScenes(); sendPreview(); $('script').value = scriptText(); }, 450); }));
$('prevScene').onclick = () => { active = Math.max(0, active - 1); renderScenes(); editScene(); sendPreview(); };
$('nextScene').onclick = () => { active = Math.min(PJ.lines.length - 1, active + 1); renderScenes(); editScene(); sendPreview(); };
$('delScene').onclick = () => { if (PJ.lines.length <= 1) return; PJ.lines.splice(active, 1); active = Math.max(0, active - 1); save(); renderAll(); };
$('addScene').onclick = () => { PJ.lines.splice(active + 1, 0, { text: 'جملة جديدة اكتبها هنا', hot: [], scene: { type: 'fact', emoji: '💡', title: 'عنوان' } }); active++; save(); renderAll(); };

/* ── المعاينة الحيّة (نفس محرك الفيديو) ── */
function previewProject() { return { title: PJ.title, style: PJ.style, lines: PJ.lines, bg: PJ.bgPreview || null }; }
function sendPreview() { if (!PJ.lines.length) return; ['scenePreview', 'exportPreview'].forEach(id => { const f = $(id); if (f && f.contentWindow) f.contentWindow.postMessage({ project: previewProject(), from: id === 'scenePreview' ? active : 0 }, '*'); }); }
window.addEventListener('message', e => { if (e.data && e.data.sceneReady) { previewReady = true; sendPreview(); } });

/* ── الإحصاءات والحفظ ── */
function updateStats() { const words = PJ.lines.reduce((a, l) => a + l.text.split(/\s+/).filter(Boolean).length, 0); const sec = Math.round(words / 2.6 + PJ.lines.length * .35 + 2.6);
  $('statScenes').textContent = PJ.lines.length; $('statWords').textContent = words; $('statDuration').textContent = Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'); }
function save() { const c = Object.assign({}, PJ); delete c.bgPreview; localStorage.setItem(LS.pj, JSON.stringify(c)); updateStats(); }
function load() { try { const d = JSON.parse(localStorage.getItem(LS.pj) || 'null'); if (d) Object.assign(PJ, d); } catch (e) { } $('idea').value = PJ.idea || ''; $('kind').value = PJ.kind; $('platform').value = PJ.platform; }
function renderAll() { $('script').value = scriptText(); chips('durationChoices', 'duration'); chips('styleChoices', 'style', sendPreview); chips('styleChoices2', 'style', sendPreview); chips('voiceChoices', 'voice', syncGender); renderScenes(); editScene(); updateStats(); sendPreview(); $('capText').value = PJ.caption || ''; }
$('newProject').onclick = () => { if (!confirm('تبدأ مشروعاً جديداً؟ سيتم استبدال المشروع الحالي المحفوظ.')) return; Object.assign(PJ, { idea: '', title: '', caption: '', lines: [], bg: null, bgName: '', bgPreview: null }); $('idea').value = ''; active = 0; save(); renderAll(); setTab('studio'); };
function status(id, m, warn) { const e = $(id); e.textContent = m; e.style.color = warn ? 'var(--gold)' : 'var(--mint)'; }

/* ── خطة الإنتاج (من النسخة الأصلية) ── */
const defaults = [
  ['الأسبوع الأول', 'تحديد الفكرة والزاوية', [['اختر فكرة غير مكررة من مجال تخصصك', 'بحث'], ['اكتب 4 عناوين جذابة للفكرة', 'كتابة'], ['حدد الجمهور والرسالة الأساسية', 'تخطيط'], ['جهّز نصاً أولياً لأول فيديو', 'سيناريو']]],
  ['الأسبوع الثاني', 'إنتاج المحتوى الأول', [['اكتب 3 سيناريوهات قصيرة', 'كتابة'], ['سجّل أو ولّد التعليق الصوتي', 'صوت'], ['أنشئ مشاهد بصرية متناسقة', 'تصميم'], ['أنتج أول 3–4 ريلز', 'إنتاج']]],
  ['الأسبوع الثالث', 'اختبار وتحسين', [['انشر المحتوى وفق جدول ثابت', 'نشر'], ['اختبر طول الفيديو والافتتاحية', 'اختبار'], ['راجع المشاهدات ومدة الاحتفاظ', 'تحليل'], ['حسّن النص والصورة بناءً على النتائج', 'تحسين']]],
  ['الأسبوع الرابع', 'تحويل النتائج إلى سلسلة', [['اختر أفضل موضوع أداءً', 'تحليل'], ['حوّل الفكرة الناجحة إلى سلسلة', 'تطوير'], ['أعد إنتاج أفضل مقطعين', 'إنتاج'], ['ضع خطة الشهر القادم', 'تخطيط']]]];
let checks = JSON.parse(localStorage.getItem(LS.checks) || '{}');
function renderPlan() { const root = $('weekGrid'); root.innerHTML = ''; let total = 0, done = 0; defaults.forEach((w, wi) => { const card = document.createElement('div'); card.className = 'plan-card'; const head = document.createElement('div'); head.className = 'plan-head'; const tt = document.createElement('b'); tt.textContent = w[0]; const sp = document.createElement('span'); sp.textContent = w[1]; head.append(tt, sp); card.append(head);
  w[2].forEach((task, ti) => { total++; const key = wi + '-' + ti; const label = document.createElement('label'); label.className = 'task' + (checks[key] ? ' done' : ''); const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!checks[key]; if (cb.checked) done++; const tx = document.createElement('span'); tx.textContent = task[0]; const bd = document.createElement('span'); bd.className = 'badge'; bd.textContent = task[1]; label.append(cb, tx, bd); cb.onchange = () => { checks[key] = cb.checked; localStorage.setItem(LS.checks, JSON.stringify(checks)); renderPlan(); }; card.append(label); }); root.append(card); });
  $('planDone').textContent = done + '/' + total; $('planProgress').style.width = (done / total * 100) + '%'; $('statTasks').textContent = Math.round(done / total * 100) + '%'; }

/* ── الصوت والإنتاج ── */
let ENG = 'elevenlabs', GENDER = 'male';
function syncGender() { GENDER = PJ.voice === 'عراقية نسائية' ? 'female' : 'male'; renderVoices(); }
async function loadConfig() { try { CFG = await api('/config'); renderEngines(); } catch (e) { $('engines').innerHTML = '<p class="muted">تعذّر الاتصال بالخادم.</p>'; } }
function renderEngines() {
  const root = $('engines'); root.innerHTML = ''; const E = CFG.engines;
  if (!E[ENG] || !E[ENG].ok) ENG = ['elevenlabs', 'chatterbox', 'groq', 'silent'].find(k => E[k] && E[k].ok) || 'silent';
  Object.entries(E).forEach(([k, e]) => {
    const b = document.createElement('button'); b.className = 'engine' + (k === ENG ? ' active' : '') + (e.ok ? '' : ' off'); b.disabled = !e.ok && k !== 'chatterbox';
    let why = ''; if (k === 'groq' && !e.ok) why = e.status === 'terms' ? 'يحتاج قبول الشروط مرة وحدة بحساب Groq' : e.status === 'no_key' ? 'ما أكو مفتاح Groq' : 'غير متاح حالياً';
    if (k === 'chatterbox' && !e.ok) why = e.worker === 'down' ? 'خادم الصوت متوقف حالياً' : e.mode ? 'ارفع عينة صوت (رجالي أو نسائي) أدناه' : 'يحتاج خادم صوت منفصل (TTS_URL) — شوف التعليمات';
    if (k === 'elevenlabs') why = e.ok ? (e.left != null ? 'باقي ' + e.left.toLocaleString('ar') + ' حرف هذا الشهر' : '') : e.status === 'no_key' ? 'ضيف المفتاح من مونتير ← الهوية ← صوت ElevenLabs' : e.status === 'quota' ? 'خلص الرصيد الشهري — يتجدد الشهر الجاي' : e.status === 'bad_key' ? 'المفتاح مرفوض — تأكد منه' : 'غير متاح حالياً';
    if (k === 'chatterbox' && e.ok) why = (e.worker === 'loading' ? 'الخادم يحمّل النموذج (دقيقة أو دقيقتين) · ' : '') + 'العينات: ' + (e.samples.male ? 'رجالي ✓ ' : '') + (e.samples.female ? 'نسائي ✓' : '') + ' · ≈ دقيقة لكل جملة';
    b.innerHTML = `<b>${e.label}</b><small>${e.cost}${why ? ' · ' + why : ''}</small>`;
    b.onclick = () => { if (!e.ok && k !== 'chatterbox') return; ENG = k; renderEngines(); };
    root.append(b);
  });
  $('sampleBox').style.display = ENG === 'chatterbox' ? '' : 'none';
  if (E.chatterbox) $('sampleState').textContent = 'العينات المرفوعة: رجالي ' + (E.chatterbox.samples.male ? '✓' : '✗') + ' · نسائي ' + (E.chatterbox.samples.female ? '✓' : '✗');
  renderVoices();
}
function renderVoices() {
  const sel = $('voiceName'); if (!CFG) return; sel.innerHTML = '';
  const g = ENG === 'elevenlabs' ? ((CFG.engines.elevenlabs || {}).voices || {})[GENDER] || [] : CFG.engines.groq.voices[GENDER] || [];
  $('voiceNameBox').style.display = ENG === 'groq' || ENG === 'elevenlabs' ? '' : 'none';
  g.forEach(v => { const o = document.createElement('option'); o.value = v.id || v; o.textContent = v.name || (v + (GENDER === 'male' ? ' · رجالي' : ' · نسائي')); sel.append(o); });
  document.querySelectorAll('#genderChips .choice').forEach(b => b.classList.toggle('active', b.dataset.value === GENDER));
}
document.querySelectorAll('#genderChips .choice').forEach(b => b.onclick = () => { GENDER = b.dataset.value; renderVoices(); });

$('bgFile').onchange = async e => {
  const f = e.target.files[0]; if (!f) return; status('exportStatus', 'أرفع الخلفية…');
  const fd = new FormData(); fd.append('file', f);
  try { const j = await api('/upload', { method: 'POST', body: fd }); PJ.bg = j.id; PJ.bgName = f.name; PJ.bgPreview = URL.createObjectURL(f); save(); sendPreview(); status('exportStatus', '✓ الخلفية مضافة لكل المشاهد: ' + f.name); $('bgClear').style.display = ''; }
  catch (err) { status('exportStatus', 'فشل رفع الخلفية: ' + err.message, 1); }
};
$('bgClear').onclick = () => { PJ.bg = null; PJ.bgName = ''; PJ.bgPreview = null; save(); sendPreview(); $('bgClear').style.display = 'none'; status('exportStatus', 'تم حذف الخلفية.'); };
$('sampleFile').onchange = async e => {
  const f = e.target.files[0]; if (!f) return; if (!$('consent').checked) { status('exportStatus', 'أكّد أولاً إن صاحب الصوت موافق.', 1); e.target.value = ''; return; }
  const fd = new FormData(); fd.append('slot', $('sampleSlot').value); fd.append('consent', 'yes'); fd.append('file', f);
  try { await api('/voice-sample', { method: 'POST', body: fd }); status('exportStatus', '✓ تم حفظ عينة الصوت.'); loadConfig(); } catch (err) { status('exportStatus', 'فشل: ' + err.message, 1); }
};

$('renderVideo').onclick = async () => {
  if (!PJ.lines.length) { status('exportStatus', 'أنشئ المشاهد أولاً.', 1); return; }
  readEditor(); save();
  const project = { title: PJ.title, caption: PJ.caption, style: PJ.style, lines: PJ.lines.map(l => ({ text: l.text, hot: l.hot, scene: l.scene })), bg: PJ.bg };
  const opts = { engine: ENG, gender: GENDER, voiceName: $('voiceName').value, sfx: $('sfxOn').checked };
  $('renderVideo').disabled = true; $('result').style.display = 'none';
  try { const j = await post('/render', { project, opts }); const jobs = JSON.parse(localStorage.getItem(LS.jobs) || '[]'); jobs.unshift(j.id); localStorage.setItem(LS.jobs, JSON.stringify(jobs.slice(0, 20))); poll(j.id); }
  catch (e) { status('exportStatus', 'ما بدأ الإنتاج: ' + e.message, 1); $('renderVideo').disabled = false; }
};
function poll(id) {
  clearTimeout(pollT);
  api('/jobs/' + id).then(j => {
    $('renderProgress').style.width = (j.pct || 0) + '%'; status('exportStatus', (j.msg || '') + (j.stage !== 'done' && j.stage !== 'error' ? ' · ' + (j.pct || 0) + '٪' : ''), j.stage === 'error');
    if (j.stage === 'done') { showResult(j); $('renderVideo').disabled = false; listJobs(); return; }
    if (j.stage === 'error') { $('renderVideo').disabled = false; return; }
    pollT = setTimeout(() => poll(id), 2500);
  }).catch(() => { pollT = setTimeout(() => poll(id), 5000); });
}
function showResult(j) {
  const u = 'api/jobs/' + j.id + '/final.mp4?k=' + encodeURIComponent(KEY);
  $('resultVideo').src = u; $('downloadLink').href = u; $('result').style.display = '';
  const q = j.voice_quality != null ? ' · دقة النطق ' + Math.round(j.voice_quality * 100) + '٪' : '';
  $('resultMeta').textContent = `MP4 · 1080×1920 · 30fps · ${j.duration}ث${q} · الوقت: صوت ${j.timings?.voice}ث، مشاهد ${j.timings?.render}ث`;
  $('capText').value = j.caption || PJ.caption || '';
}
$('shareBtn').onclick = async () => { try { const r = await fetch($('downloadLink').href); const b = await r.blob(); const f = new File([b], 'dabla.mp4', { type: 'video/mp4' }); if (navigator.canShare && navigator.canShare({ files: [f] })) await navigator.share({ files: [f], text: $('capText').value }); else $('downloadLink').click(); } catch (e) { } };
$('copyCap').onclick = () => { navigator.clipboard.writeText($('capText').value).then(() => status('exportStatus', '✓ نُسخ الكابشن')); };
async function listJobs() { try { const js = await api('/jobs'); const root = $('jobList'); root.innerHTML = ''; js.filter(j => j.stage === 'done').slice(0, 8).forEach(j => { const b = document.createElement('button'); b.className = 'ghost'; b.style.width = '100%'; b.textContent = '▶ ' + (j.title || j.id) + ' · ' + (j.duration || '') + 'ث'; b.onclick = () => api('/jobs/' + j.id).then(showResult); root.append(b); }); if (!root.children.length) root.innerHTML = '<p class="muted">ما أكو فيديوهات بعد.</p>'; } catch (e) { } }

/* ── الدخول ── */
function showLogin() { $('login').style.display = 'grid'; $('pw').focus(); }
$('loginBtn').onclick = async () => { KEY = $('pw').value.trim(); localStorage.setItem(LS.key, KEY); try { await api('/config'); $('login').style.display = 'none'; loadConfig(); listJobs(); } catch (e) { $('loginErr').textContent = 'كلمة السر غلط'; } };
$('pw').onkeydown = e => { if (e.key === 'Enter') $('loginBtn').click(); };

load(); renderAll(); renderPlan();
fetch('api/ping').then(r => r.json()).then(p => { if (p.auth && !KEY) showLogin(); else { loadConfig(); listJobs(); const last = JSON.parse(localStorage.getItem(LS.jobs) || '[]')[0]; if (last) api('/jobs/' + last).then(j => { if (j.stage !== 'done' && j.stage !== 'error') { setTab('export'); poll(last); } }).catch(() => { }); } }).catch(() => status('studioStatus', 'الخادم غير متصل — المشروع محفوظ محلياً.', 1));
