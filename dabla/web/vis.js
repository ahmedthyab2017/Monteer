/* دَبْلَة · مكتبة رسوم متحركة مرسومة بالكود + ربطها بالكلمات المنطوقة.
   كل رسمة تظهر لحظة نطق كلمتها (من توقيت Whisper)، ومشاهد البحر تأخذ خلفية تحت الماء. */
(() => {
const VIS = {};
const NORM = w => w.replace(/[ً-ْـٰ]/g, '').replace(/[^؀-ۿa-z0-9]/gi, '')
  .replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي').replace(/ؤ/g, 'و').replace(/ئ/g, 'ي');
const strip = w => { w = NORM(w); for (const p of ['وبال', 'فال', 'بال', 'كال', 'وال', 'لل', 'ال', 'و', 'ف', 'ب']) if (w.startsWith(p) && w.length - p.length >= 3) return w.slice(p.length); return w; };
// [جذور الكلمات، المفتاح] — تُطابق بعد حذف «ال» وحروف الجر
const KW = [
  [['سمك', 'اسماك', 'سمكه'], 'fish'], [['دلفين', 'دلافين', 'دولفين'], 'dolphin'], [['حوت', 'حيتان'], 'whale'], [['قرش', 'قروش'], 'shark'],
  [['طحالب', 'طحلب'], 'algae'], [['نبات', 'نباتات', 'اعشاب'], 'kelp'], [['اكسجين', 'اوكسجين'], 'o2'], [['ارض', 'كوكب', 'عالم'], 'globe'],
  [['محيط', 'محيطات', 'بحر', 'بحار'], 'ocean'], [['مياه', 'ماء', 'مايه', 'مائيه'], 'drop'], [['يابسه', 'بحيره', 'بحيرات'], 'lake'],
  [['مالحه', 'مالح', 'ملح'], 'salt'], [['عذبه', 'عذب'], 'fresh'], [['شمس', 'صباح', 'اصبحنا', 'اصبحت'], 'sun'], [['مطر', 'غيوم', 'سحاب'], 'cloud'],
  [['شجره', 'اشجار', 'غابه'], 'tree'],
  [['سن', 'اسنان', 'ضرس', 'اضراس', 'لثه'], 'tooth'], [['فرشاه', 'تفريش', 'معجون'], 'brush'], [['بكتيريا', 'جراثيم', 'ميكروب', 'ميكروبات'], 'germ'],
  [['فيروس', 'فايروس', 'فيروسات'], 'virus'], [['حراره', 'حمي', 'سخونه'], 'thermo'], [['صداع'], 'head'], [['دماغ', 'عقل'], 'brain'],
  [['قلب'], 'heart'], [['طبيب', 'دكتور', 'فحص', 'تشخيص'], 'steth'], [['لقاح', 'لقاحات', 'تطعيم', 'لقاحاتك'], 'syringe'],
  [['دواء', 'ادويه', 'علاج', 'حبوب', 'مضاد'], 'pill'], [['وقايه', 'حمايه', 'حصن', 'تحصين', 'يحمي'], 'shield'], [['مستشفي', 'طوارئ'], 'hosp'],
  [['وقت', 'ساعه', 'دقيقه', 'دقائق', 'تنتظر'], 'clock'], [['عائله', 'اهل', 'اهلك', 'اطفال', 'اطفالك', 'طفل', 'اسره'], 'family'],
  [['قران', 'ايه', 'سوره', 'كتاب'], 'book'], [['ليل', 'ليله', 'ليلته', 'مساء', 'قمر'], 'moon'], [['جنه'], 'star'],
  [['فكره', 'تعلم', 'اعلم'], 'idea'], [['خطر', 'احذر', 'تحذير', 'خطير'], 'warn'], [['صحيحه', 'ثابته', 'صحيح'], 'check'],
];
const KMAP = new Map(); KW.forEach(([ws, k]) => ws.forEach(w => KMAP.set(NORM(w), k)));
const OCEAN = new Set(['fish', 'dolphin', 'whale', 'shark', 'algae', 'ocean', 'o2']);
const SWIM = new Set(['fish', 'dolphin', 'whale', 'shark']);
const cl = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), eo = k => 1 - Math.pow(1 - cl(k), 3);
const es = k => { k = cl(k); const c1 = 1.3, c3 = c1 + 1; return 1 + c3 * Math.pow(k - 1, 3) + c1 * Math.pow(k - 1, 2); };

function match(word) { const n = NORM(word), s = strip(word); return KMAP.get(n) || KMAP.get(s) || null; }

/* يحسب لكل بطاقة رسوماتها: [{key, at}] + هل هي مشهد بحري */
function plan(cards, words) {
  const all = []; (words || []).forEach(w => { const k = match(w.w || ''); if (k) all.push({ key: k, at: +w.s }); });
  // إذا ماكو توقيت كلمات (معاينة قديمة) نطابق نص الأسطر
  cards.forEach(c => {
    let hits = all.filter(h => h.at >= c.s - .05 && h.at < c.e - .3);
    if (!words || !words.length) { hits = []; c.lines.forEach(l => l.text.split(/\s+/).forEach(w => { const k = match(w); if (k) hits.push({ key: k, at: l.s }); })); }
    const seen = new Set(), vis = [];
    for (const h of hits) { let k = h.key; if (k === 'kelp' && !hits.some(x => OCEAN.has(x.key))) k = 'plant'; if (!seen.has(k)) { seen.add(k); vis.push({ key: k, at: h.at }); } }
    let vv = vis; if (vv.length > 1 && vv.some(v => v.key === 'ocean')) vv = vv.filter(v => v.key !== 'ocean');
    c.vis = vv.slice(0, 3);
    c.ocean = hits.some(h => OCEAN.has(h.key));
  });
  // الرسوم اللي ظهرت بآخر ثانيتين من بطاقة قصيرة تكمل بالبطاقة اللي بعدها حتى تنشاف
  cards.forEach((c, i) => { const pv = cards[i - 1]; if (!pv) return;
    pv.vis.filter(v => !v.carry && pv.e - v.at < 2.5).reverse().forEach(v => { if (c.vis.length < 4 && !c.vis.some(x => x.key === v.key)) c.vis.unshift({ key: v.key, at: c.s - 1, carry: true }); }); });
  // استمرارية: بطاقة بين بطاقتين بحريتين تبقى بحرية
  cards.forEach((c, i) => { if (!c.ocean && cards[i - 1] && cards[i - 1].ocean && cards[i + 1] && cards[i + 1].ocean) c.ocean = true; });
}

/* ── الرسوم ── كلها حول (0,0) بحجم تقريبي 320×260 */
let X, T = 0, A = { acc: '#FFD23F', txt: '#fff', dark: '#0B2A55' };
function rr(x, y, w, h, r) { X.beginPath(); X.roundRect(x, y, w, h, r); }
function fishOne(x, y, s, col, dir, ph) {
  X.save(); X.translate(x, y); X.scale(s * dir, s); const w = Math.sin(T * 8 + ph) * .25;
  X.fillStyle = col; X.beginPath(); X.ellipse(0, 0, 60, 34, 0, 0, 7); X.fill();
  X.save(); X.translate(-52, 0); X.rotate(w); X.beginPath(); X.moveTo(0, 0); X.lineTo(-40, -30); X.lineTo(-40, 30); X.closePath(); X.fill(); X.restore();
  X.beginPath(); X.moveTo(-5, -30); X.lineTo(15, -52); X.lineTo(25, -28); X.fill();
  X.fillStyle = 'rgba(255,255,255,.25)'; X.beginPath(); X.ellipse(6, -4, 26, 14, 0, 0, 7); X.fill();
  X.fillStyle = '#fff'; X.beginPath(); X.arc(32, -8, 10, 0, 7); X.fill(); X.fillStyle = '#0b1b2e'; X.beginPath(); X.arc(35, -8, 5, 0, 7); X.fill(); X.restore();
}
VIS.fish = () => { const C = ['#FFD23F', '#FF7A59', '#3DDC97']; for (let j = 0; j < 3; j++) fishOne(Math.sin(T * .9 + j * 2.1) * 120, -80 + j * 80, .9, C[j], j % 2 ? -1 : 1, j); };
VIS.dolphin = () => {
  X.save(); X.rotate(Math.sin(T * 2) * .08); X.translate(0, Math.sin(T * 2) * 14); X.fillStyle = '#78A6C8';
  X.beginPath(); X.moveTo(150, 0); X.bezierCurveTo(120, -50, 20, -70, -60, -40); X.bezierCurveTo(-110, -25, -140, -5, -160, 10); X.lineTo(-200, -20); X.lineTo(-190, 15); X.lineTo(-210, 45); X.lineTo(-155, 25);
  X.bezierCurveTo(-90, 40, 40, 45, 110, 25); X.lineTo(170, 20); X.lineTo(175, 8); X.closePath(); X.fill();
  X.beginPath(); X.moveTo(-10, -55); X.lineTo(-40, -110); X.lineTo(30, -60); X.fill();
  X.beginPath(); X.moveTo(20, 30); X.lineTo(-10, 75); X.lineTo(50, 35); X.fill();
  X.fillStyle = '#D6E8F5'; X.beginPath(); X.moveTo(140, 14); X.bezierCurveTo(60, 40, -40, 38, -120, 22); X.bezierCurveTo(-40, 20, 60, 16, 140, 14); X.fill();
  X.fillStyle = '#0b1b2e'; X.beginPath(); X.arc(95, -12, 7, 0, 7); X.fill(); X.restore();
};
VIS.whale = () => {
  X.save(); X.translate(0, Math.sin(T * 1.2) * 10); X.scale(.85, .85); X.fillStyle = '#3F5F8A';
  X.beginPath(); X.moveTo(200, 10); X.bezierCurveTo(200, -90, 60, -110, -60, -70); X.bezierCurveTo(-140, -45, -190, -10, -230, -30);
  X.lineTo(-290, -80 + Math.sin(T * 2) * 10); X.lineTo(-270, -20); X.lineTo(-300, 30 + Math.sin(T * 2) * 10); X.lineTo(-225, 10);
  X.bezierCurveTo(-150, 70, 100, 90, 200, 10); X.closePath(); X.fill();
  X.fillStyle = '#A9C3DD'; X.beginPath(); X.moveTo(195, 20); X.bezierCurveTo(100, 80, -60, 75, -150, 40); X.bezierCurveTo(-40, 55, 100, 50, 195, 20); X.fill();
  X.strokeStyle = '#2C4569'; X.lineWidth = 4; for (let i = 0; i < 4; i++) { X.beginPath(); X.moveTo(150 - i * 30, 40 + i * 4); X.lineTo(60 - i * 30, 55 + i * 3); X.stroke(); }
  X.fillStyle = '#0b1b2e'; X.beginPath(); X.arc(130, -15, 8, 0, 7); X.fill();
  // نافورة
  X.fillStyle = 'rgba(200,235,255,.8)'; for (let i = 0; i < 5; i++) { const p = (T * 1.5 + i / 5) % 1; X.beginPath(); X.arc(90 + Math.sin(i * 2) * 20 * p, -100 - p * 90, 9 * (1 - p) + 3, 0, 7); X.fill(); }
  X.restore();
};
VIS.shark = () => {
  X.save(); X.translate(0, Math.sin(T * 1.6) * 10); X.fillStyle = '#7D8C99';
  X.beginPath(); X.moveTo(190, 10); X.bezierCurveTo(150, -40, 40, -60, -80, -35); X.bezierCurveTo(-140, -22, -170, -8, -190, 0);
  X.lineTo(-245, -55 + Math.sin(T * 5) * 8); X.lineTo(-225, 5); X.lineTo(-250, 55 + Math.sin(T * 5) * 8); X.lineTo(-185, 12);
  X.bezierCurveTo(-100, 40, 80, 45, 190, 10); X.closePath(); X.fill();
  X.beginPath(); X.moveTo(-10, -45); X.lineTo(-50, -120); X.lineTo(50, -48); X.fill();
  X.beginPath(); X.moveTo(40, 30); X.lineTo(0, 90); X.lineTo(80, 34); X.fill();
  X.fillStyle = '#E4E9EE'; X.beginPath(); X.moveTo(185, 14); X.bezierCurveTo(90, 42, -40, 40, -150, 18); X.bezierCurveTo(-40, 24, 90, 22, 185, 14); X.fill();
  X.strokeStyle = '#5E6B77'; X.lineWidth = 4; for (let i = 0; i < 3; i++) { X.beginPath(); X.moveTo(95 - i * 16, -15); X.lineTo(88 - i * 16, 15); X.stroke(); }
  X.fillStyle = '#0b1b2e'; X.beginPath(); X.arc(140, -8, 7, 0, 7); X.fill();
  X.strokeStyle = '#fff'; X.lineWidth = 3; X.beginPath(); for (let i = 0; i < 5; i++) { X.lineTo(160 - i * 9, 22 + (i % 2) * 6); } X.stroke(); X.restore();
};
function weed(x, y, h, col, ph, wd = 14) {
  X.save(); X.strokeStyle = col; X.lineWidth = wd; X.lineCap = 'round'; X.beginPath(); X.moveTo(x, y);
  for (let i = 1; i <= 10; i++) { const k = i / 10; X.lineTo(x + Math.sin(T * 1.6 + ph + k * 3) * 26 * k, y - h * k); } X.stroke();
  X.fillStyle = col; for (let i = 2; i < 10; i += 2) { const k = i / 10, px = x + Math.sin(T * 1.6 + ph + k * 3) * 26 * k, py = y - h * k; X.beginPath(); X.ellipse(px + (i % 4 ? 20 : -20), py, 24, 10, i % 4 ? -.5 : .5, 0, 7); X.fill(); }
  X.restore();
}
VIS.kelp = () => { [[-120, 300, '#2E7D32'], [-30, 230, '#43A047'], [70, 330, '#2E7D32'], [150, 210, '#66BB6A']].forEach(([x, h, c], j) => weed(x, 140, h, c, j, 16)); };
VIS.algae = () => { for (let j = 0; j < 9; j++) weed(-160 + j * 40, 120, 90 + (j % 3) * 40, j % 2 ? '#8BC34A' : '#689F38', j * .7, 9);
  X.fillStyle = 'rgba(139,195,74,.5)'; for (let j = 0; j < 14; j++) { X.beginPath(); X.arc(-150 + (j * 47) % 300, -60 + (j * 31) % 150 + Math.sin(T + j) * 6, 6 + j % 3 * 3, 0, 7); X.fill(); } };
VIS.plant = () => { X.strokeStyle = '#6D4C41'; X.lineWidth = 12; X.beginPath(); X.moveTo(0, 120); X.lineTo(0, -20); X.stroke();
  X.fillStyle = '#8D6E63'; rr(-70, 110, 140, 60, 12); X.fill(); X.fillStyle = '#43A047';
  for (const [x, y, r] of [[-50, -40, -.6], [50, -60, .6], [-40, 20, -.5], [45, 10, .5]]) { X.save(); X.translate(x, y + Math.sin(T * 2 + x) * 4); X.rotate(r); X.beginPath(); X.ellipse(0, 0, 55, 24, 0, 0, 7); X.fill(); X.restore(); } };
VIS.tree = () => { X.fillStyle = '#6D4C41'; rr(-20, 0, 40, 140, 10); X.fill(); X.fillStyle = '#2E7D32';
  for (const [x, y, r] of [[0, -70, 90], [-70, -20, 70], [70, -20, 70], [0, 10, 70]]) { X.beginPath(); X.arc(x + Math.sin(T + x) * 3, y, r, 0, 7); X.fill(); } };
function bubble(x, y, r, lab) { X.strokeStyle = 'rgba(255,255,255,.9)'; X.lineWidth = 4; X.fillStyle = 'rgba(255,255,255,.14)'; X.beginPath(); X.arc(x, y, r, 0, 7); X.fill(); X.stroke(); if (lab) { X.font = `900 ${Math.round(r * .7)}px T`; X.fillStyle = '#fff'; X.textAlign = 'center'; X.textBaseline = 'middle'; X.fillText(lab, x, y + 3); } }
VIS.o2 = () => { for (let j = 0; j < 6; j++) { const p = (T * .3 + j / 6) % 1; bubble(-150 + (j * 67) % 300 + Math.sin(T * 2 + j) * 14, 150 - p * 320, 30 + (j % 3) * 10, 'O₂'); } };
VIS.globe = () => { const r = 150; X.save(); X.beginPath(); X.arc(0, 0, r, 0, 7); X.fillStyle = '#1E88E5'; X.fill(); X.clip(); X.fillStyle = '#7CB342'; const o = (T * 20) % (r * 4);
  for (const [cx, cy, rx, ry] of [[-60, -60, 55, 40], [30, -20, 40, 65], [-30, 75, 45, 30], [100, 60, 35, 45], [-115, 15, 30, 45]]) for (const sh of [-r * 4, 0, r * 4]) { X.beginPath(); X.ellipse(cx + o + sh - r * 2, cy, rx, ry, .3, 0, 7); X.fill(); }
  const g = X.createRadialGradient(-r * .35, -r * .35, r * .1, 0, 0, r); g.addColorStop(0, 'rgba(255,255,255,.28)'); g.addColorStop(1, 'rgba(0,0,30,.35)'); X.fillStyle = g; X.fillRect(-r, -r, 2 * r, 2 * r); X.restore();
  X.strokeStyle = 'rgba(255,255,255,.6)'; X.lineWidth = 5; X.beginPath(); X.arc(0, 0, r, 0, 7); X.stroke(); };
function dropShape(s, col) { X.save(); X.scale(s, s); X.fillStyle = col; X.beginPath(); X.moveTo(0, -90); X.bezierCurveTo(55, -20, 70, 20, 70, 40); X.arc(0, 40, 70, 0, Math.PI); X.bezierCurveTo(-70, 20, -55, -20, 0, -90); X.fill();
  X.fillStyle = 'rgba(255,255,255,.55)'; X.beginPath(); X.ellipse(-28, 30, 12, 24, -.4, 0, 7); X.fill(); X.restore(); }
VIS.drop = () => { X.translate(0, Math.sin(T * 2.2) * 12); dropShape(1.3, '#4FC3F7'); };
VIS.ocean = () => { X.save(); X.beginPath(); X.arc(0, 0, 150, 0, 7); X.clip(); X.fillStyle = '#0D47A1'; X.fillRect(-160, -160, 320, 320);
  for (let j = 0; j < 4; j++) { X.fillStyle = ['#1565C0', '#1E88E5', '#42A5F5', '#90CAF9'][j]; X.beginPath(); X.moveTo(-160, 160); for (let x = -160; x <= 160; x += 10) X.lineTo(x, -40 + j * 45 + Math.sin(x / 30 + T * 2 + j) * 12); X.lineTo(160, 160); X.fill(); } X.restore();
  X.strokeStyle = '#fff'; X.lineWidth = 6; X.beginPath(); X.arc(0, 0, 150, 0, 7); X.stroke(); };
VIS.lake = () => { X.fillStyle = '#C8A165'; rr(-190, -130, 380, 260, 80); X.fill(); X.fillStyle = '#7CB342'; rr(-175, -115, 350, 230, 70); X.fill();
  X.fillStyle = '#1E88E5'; X.beginPath(); X.ellipse(0, 0, 130, 85, 0, 0, 7); X.fill(); X.strokeStyle = 'rgba(255,255,255,.45)'; X.lineWidth = 4;
  for (let j = 0; j < 3; j++) { X.beginPath(); for (let x = -100; x <= 100; x += 10) X.lineTo(x, -40 + j * 35 + Math.sin(x / 25 + T * 3 + j) * 5); X.stroke(); } };
function glass(col, salt) { X.save(); X.beginPath(); X.moveTo(-100, -130); X.lineTo(100, -130); X.lineTo(80, 130); X.lineTo(-80, 130); X.closePath(); X.clip();
  X.fillStyle = col; X.beginPath(); X.moveTo(-110, 130); X.lineTo(-110, -50); for (let i = -110; i <= 110; i += 10) X.lineTo(i, -50 + Math.sin(i / 30 + T * 3) * 7); X.lineTo(110, 130); X.fill();
  if (salt) { X.fillStyle = '#fff'; for (let i = 0; i < 24; i++) { X.fillRect(((i * 53) % 180) - 90, -30 + ((i * 37 + T * 40 * (1 + i % 3)) % 150), 8, 8); } } X.restore();
  X.strokeStyle = '#fff'; X.lineWidth = 8; X.lineJoin = 'round'; X.beginPath(); X.moveTo(-100, -130); X.lineTo(-80, 130); X.lineTo(80, 130); X.lineTo(100, -130); X.stroke(); }
VIS.salt = () => glass('#1976D2', true);
VIS.fresh = () => glass('#81D4FA', false);
VIS.sun = () => { X.save(); X.rotate(T * .3); X.strokeStyle = '#FFC107'; X.lineWidth = 12; X.lineCap = 'round'; for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; X.beginPath(); X.moveTo(Math.cos(a) * 110, Math.sin(a) * 110); X.lineTo(Math.cos(a) * 150, Math.sin(a) * 150); X.stroke(); } X.restore();
  X.fillStyle = '#FFD54F'; X.beginPath(); X.arc(0, 0, 90, 0, 7); X.fill(); };
VIS.cloud = () => { X.fillStyle = '#ECEFF1'; for (const [x, y, r] of [[-70, 0, 60], [0, -30, 80], [80, 0, 60], [0, 20, 60]]) { X.beginPath(); X.arc(x, y, r, 0, 7); X.fill(); }
  X.strokeStyle = '#4FC3F7'; X.lineWidth = 8; X.lineCap = 'round'; for (let i = 0; i < 5; i++) { const p = (T * 1.5 + i / 5) % 1; X.beginPath(); X.moveTo(-80 + i * 40, 80 + p * 70); X.lineTo(-90 + i * 40, 105 + p * 70); X.stroke(); } };
VIS.moon = () => { X.fillStyle = '#FFE082'; X.beginPath(); X.arc(0, 0, 110, 0, 7); X.fill(); X.globalCompositeOperation = 'destination-out'; X.beginPath(); X.arc(50, -30, 100, 0, 7); X.fill(); X.globalCompositeOperation = 'source-over';
  X.fillStyle = '#FFE082'; star(110, -90, 22 + Math.sin(T * 3) * 4); };
function star(x, y, r) { X.beginPath(); for (let i = 0; i < 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * .45 : r; X.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); } X.closePath(); X.fill(); }
VIS.star = () => { X.fillStyle = '#FFD54F'; X.save(); X.scale(1 + Math.sin(T * 3) * .05, 1 + Math.sin(T * 3) * .05); star(0, 0, 120); X.restore(); X.fillStyle = 'rgba(255,213,79,.6)'; star(-140, -80, 26); star(150, -60, 20); star(120, 110, 24); };
// أيقونات دائرية (صحة وعامة)
function ring(col) { X.fillStyle = 'rgba(255,255,255,.08)'; X.beginPath(); X.arc(0, 0, 140, 0, 7); X.fill(); X.lineWidth = 8; X.strokeStyle = col; X.beginPath(); X.arc(0, 0, 140, 0, 7); X.stroke();
  X.strokeStyle = '#fff'; X.fillStyle = '#fff'; X.lineWidth = 12; X.lineCap = 'round'; X.lineJoin = 'round'; X.scale(1.4, 1.4); }
const RED = '#FF5D66', TEAL = '#3CC8C8', GRN = '#3DDC97';
VIS.tooth = () => { ring(TEAL); X.fillStyle = '#fff'; X.beginPath(); X.moveTo(-45, -40); X.bezierCurveTo(-45, -70, -10, -70, 0, -55); X.bezierCurveTo(10, -70, 45, -70, 45, -40); X.bezierCurveTo(45, -5, 35, 10, 30, 55); X.quadraticCurveTo(20, 70, 12, 50); X.lineTo(5, 15); X.lineTo(-5, 15); X.lineTo(-12, 50); X.quadraticCurveTo(-20, 70, -30, 55); X.bezierCurveTo(-35, 10, -45, -5, -45, -40); X.fill();
  X.fillStyle = TEAL; star(30, -50, 10 + Math.sin(T * 4) * 3); };
VIS.brush = () => { ring(TEAL); X.save(); X.rotate(-.6 + Math.sin(T * 6) * .08); rr(-10, -10, 20, 90, 8); X.fill(); X.fillStyle = TEAL; rr(-16, -70, 32, 60, 6); X.fill(); X.fillStyle = '#fff'; for (let i = 0; i < 4; i++) X.fillRect(-26, -66 + i * 14, 10, 8); X.restore(); };
VIS.germ = () => { ring(RED); X.scale(1 / 1.4, 1 / 1.4); for (const [x, y, r] of [[-40, -20, 40], [45, 25, 32], [0, 60, 24]]) { X.save(); X.translate(x, y); X.rotate(T + x); X.fillStyle = '#E98A6B'; for (const dx of [-r * .55, r * .55]) { X.beginPath(); X.ellipse(dx, 0, r * .62, r * .8, 0, 0, 7); X.fill(); } X.restore(); } };
VIS.virus = () => { ring(RED); X.scale(1 / 1.4, 1 / 1.4); X.save(); X.rotate(T * .6); X.strokeStyle = '#8E7CFF'; X.lineWidth = 7; for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; X.beginPath(); X.moveTo(Math.cos(a) * 55, Math.sin(a) * 55); X.lineTo(Math.cos(a) * 80, Math.sin(a) * 80); X.stroke(); X.fillStyle = '#B3A6FF'; X.beginPath(); X.arc(Math.cos(a) * 84, Math.sin(a) * 84, 9, 0, 7); X.fill(); }
  X.fillStyle = '#6F5CE0'; X.beginPath(); X.arc(0, 0, 58, 0, 7); X.fill(); X.restore(); };
VIS.thermo = () => { ring(RED); rr(-12, -55, 24, 80, 12); X.stroke(); X.fillStyle = RED; X.beginPath(); X.arc(0, 38, 20, 0, 7); X.fill(); const h = 30 + Math.sin(T * 2) * 15; X.fillRect(-5, 30 - h, 10, h); };
VIS.head = () => { ring(RED); X.beginPath(); X.arc(0, 6, 44, 0, 7); X.stroke(); X.lineWidth = 6; X.beginPath(); X.moveTo(-24, -2); X.lineTo(-8, 4); X.moveTo(24, -2); X.lineTo(8, 4); X.stroke(); X.beginPath(); X.arc(0, 34, 12, Math.PI * 1.15, Math.PI * 1.85); X.stroke();
  X.strokeStyle = '#FFD23F'; X.lineWidth = 7; const j = Math.sin(T * 12) * 2; X.beginPath(); X.moveTo(52 + j, -52); X.lineTo(64, -34); X.lineTo(52, -30); X.lineTo(66, -12); X.moveTo(-52 - j, -52); X.lineTo(-64, -34); X.lineTo(-52, -30); X.lineTo(-66, -12); X.stroke(); };
VIS.brain = () => { ring(TEAL); X.fillStyle = '#F48FB1'; X.beginPath(); X.ellipse(-20, 0, 42, 50, 0, 0, 7); X.ellipse(20, 0, 42, 50, 0, 0, 7); X.fill(); X.strokeStyle = '#AD1457'; X.lineWidth = 4; X.beginPath(); X.moveTo(0, -48); X.lineTo(0, 48); X.stroke();
  for (let i = 0; i < 3; i++) { X.beginPath(); X.arc(-24, -24 + i * 24, 12, 0, Math.PI); X.stroke(); X.beginPath(); X.arc(24, -24 + i * 24, 12, 0, Math.PI); X.stroke(); } };
VIS.heart = () => { ring(RED); const s = 1 + Math.max(0, Math.sin(T * 6)) * .12; X.scale(s, s); X.fillStyle = RED; X.beginPath(); X.moveTo(0, 50); X.bezierCurveTo(-80, -5, -45, -70, 0, -30); X.bezierCurveTo(45, -70, 80, -5, 0, 50); X.fill(); };
VIS.steth = () => { ring(TEAL); X.beginPath(); X.moveTo(-28, -50); X.lineTo(-28, -5); X.quadraticCurveTo(-28, 30, 0, 30); X.quadraticCurveTo(28, 30, 28, -5); X.lineTo(28, -50); X.stroke(); X.beginPath(); X.moveTo(0, 30); X.lineTo(0, 45); X.quadraticCurveTo(0, 62, 25, 62); X.stroke(); X.beginPath(); X.arc(36, 58, 12, 0, 7); X.fillStyle = TEAL; X.fill(); };
VIS.syringe = () => { ring(GRN); X.save(); X.rotate(-.7); rr(-16, -48, 32, 78, 8); X.stroke(); X.beginPath(); X.moveTo(0, 30); X.lineTo(0, 62); X.stroke(); X.beginPath(); X.moveTo(-24, -48); X.lineTo(24, -48); X.moveTo(0, -48); X.lineTo(0, -66 + Math.sin(T * 2) * 6); X.moveTo(-14, -66 + Math.sin(T * 2) * 6); X.lineTo(14, -66 + Math.sin(T * 2) * 6); X.stroke(); X.fillStyle = GRN; X.fillRect(-10, -10, 20, 36); X.restore(); };
VIS.pill = () => { ring(TEAL); X.save(); X.rotate(-.6 + Math.sin(T) * .1); X.fillStyle = '#fff'; rr(-60, -24, 120, 48, 24); X.fill(); X.fillStyle = RED; X.beginPath(); X.moveTo(0, -24); X.lineTo(36, -24); X.arc(36, 0, 24, -Math.PI / 2, Math.PI / 2); X.lineTo(0, 24); X.fill(); X.restore(); };
VIS.shield = () => { ring(GRN); X.beginPath(); X.moveTo(0, -58); X.lineTo(48, -38); X.lineTo(44, 14); X.quadraticCurveTo(30, 46, 0, 62); X.quadraticCurveTo(-30, 46, -44, 14); X.lineTo(-48, -38); X.closePath(); X.stroke(); X.strokeStyle = GRN; X.beginPath(); X.moveTo(-18, 2); X.lineTo(-4, 16); X.lineTo(22, -14); X.stroke(); };
VIS.hosp = () => { ring(RED); rr(-46, -40, 92, 84, 10); X.stroke(); X.fillStyle = RED; X.fillRect(-8, -28, 16, 44); X.fillRect(-22, -14, 44, 16); };
VIS.clock = () => { ring(A.acc); X.beginPath(); X.arc(0, 0, 46, 0, 7); X.stroke(); X.save(); X.rotate(T * 1.5); X.beginPath(); X.moveTo(0, 0); X.lineTo(0, -32); X.stroke(); X.restore(); X.save(); X.rotate(T * .2); X.beginPath(); X.moveTo(0, 0); X.lineTo(22, 0); X.stroke(); X.restore(); };
VIS.family = () => { ring(A.acc); X.scale(1 / 1.4, 1 / 1.4); for (const [x, s, c] of [[-60, 1, '#4FC3F7'], [60, 1, '#F48FB1'], [0, .7, '#FFD54F']]) { X.save(); X.translate(x, 20 + (s < 1 ? 25 : 0) + Math.sin(T * 3 + x) * 3); X.scale(s, s); X.fillStyle = c; X.beginPath(); X.arc(0, -55, 26, 0, 7); X.fill(); rr(-32, -22, 64, 80, 30); X.fill(); X.restore(); } };
VIS.book = () => { ring(A.acc); X.fillStyle = '#2E7D32'; X.save(); X.translate(0, Math.sin(T * 2) * 3); X.beginPath(); X.moveTo(0, -30); X.quadraticCurveTo(-30, -45, -65, -35); X.lineTo(-65, 40); X.quadraticCurveTo(-30, 30, 0, 45); X.quadraticCurveTo(30, 30, 65, 40); X.lineTo(65, -35); X.quadraticCurveTo(30, -45, 0, -30); X.fill();
  X.strokeStyle = '#FFD54F'; X.lineWidth = 3; X.beginPath(); X.moveTo(0, -30); X.lineTo(0, 45); X.stroke(); for (let i = 0; i < 3; i++) { X.beginPath(); X.moveTo(-52, -18 + i * 18); X.lineTo(-12, -14 + i * 18); X.moveTo(52, -18 + i * 18); X.lineTo(12, -14 + i * 18); X.stroke(); } X.restore(); };
VIS.idea = () => { ring(A.acc); X.fillStyle = '#FFD54F'; X.globalAlpha *= .85 + Math.sin(T * 5) * .15; X.beginPath(); X.arc(0, -12, 38, 0, 7); X.fill(); X.globalAlpha = 1; X.fillStyle = '#fff'; rr(-18, 28, 36, 24, 6); X.fill(); };
VIS.warn = () => { ring(RED); X.strokeStyle = '#FFD23F'; X.beginPath(); X.moveTo(0, -52); X.lineTo(52, 42); X.lineTo(-52, 42); X.closePath(); X.stroke(); X.beginPath(); X.moveTo(0, -18); X.lineTo(0, 12); X.stroke(); X.fillStyle = '#FFD23F'; X.beginPath(); X.arc(0, 28, 6, 0, 7); X.fill(); };
VIS.check = () => { ring(GRN); X.strokeStyle = GRN; X.lineWidth = 16; X.beginPath(); X.moveTo(-34, 2); X.lineTo(-8, 28); X.lineTo(38, -24); X.stroke(); };

/* ── خلفية تحت الماء + قرش أو سمك عابر ── */
function under(ctx, t, k, W, H, idx) {
  X = ctx; X.save(); X.globalAlpha *= k; const g = X.createLinearGradient(0, 0, 0, H); g.addColorStop(0, '#0E5AA7'); g.addColorStop(.6, '#073763'); g.addColorStop(1, '#021428'); X.fillStyle = g; X.fillRect(0, 0, W, H);
  for (let i = 0; i < 5; i++) { X.save(); X.globalAlpha *= .07; X.fillStyle = '#fff'; X.beginPath(); X.moveTo(200 + i * 190 + Math.sin(t * .5 + i) * 30, 0); X.lineTo(260 + i * 190 + Math.sin(t * .5 + i) * 30, 0); X.lineTo(120 + i * 210, H); X.lineTo(40 + i * 210, H); X.fill(); X.restore(); }
  X.fillStyle = '#C9A86B'; X.beginPath(); X.moveTo(0, H); X.lineTo(0, 1800); for (let x = 0; x <= W; x += 30) X.lineTo(x, 1790 + Math.sin(x / 120) * 18); X.lineTo(W, H); X.fill();
  T = t; for (const [x, h, c, p] of [[70, 260, '#2E7D32', 0], [150, 180, '#43A047', 1], [960, 280, '#2E7D32', 2], [1020, 170, '#43A047', 3]]) weed(x, 1800, h, c, p, 14);
  // كائن عابر بالخلفية (قرش بالتناوب مع سرب سمك)
  const span = 14, p = ((t + idx * 5) % span) / span, x = -300 + p * (W + 600);
  X.save(); X.globalAlpha *= .55; X.translate(idx % 2 ? W - x : x, 1180 + Math.sin(t * .7) * 30); X.scale(idx % 2 ? -.7 : .7, .7); if (idx % 2) VIS.shark(); else VIS.fish(); X.restore();
  X.restore();
}

/* يرسم رسومات البطاقة بمنطقة الرسم */
function draw(ctx, c, t, a, theme) {
  X = ctx; T = t; Object.assign(A, theme || {});
  const n = c.vis.length; if (!n) return;
  const S = { 1: [[540, 720, 1.5]], 2: [[290, 720, 1.1], [790, 720, 1.1]], 3: [[540, 580, .95], [280, 880, .85], [800, 880, .85]], 4: [[290, 600, .8], [790, 600, .8], [290, 900, .8], [790, 900, .8]] }[n];
  c.vis.forEach((v, j) => {
    const k = cl((t - v.at + .1) / .6); if (k <= 0) return; const [x0, y0, s] = S[j];
    let x = x0; if (SWIM.has(v.key) && n === 1) x = x0 + Math.sin(t * .5) * 120;
    if (SWIM.has(v.key) && n > 1) x = x0 + Math.sin(t * .6 + j) * 40;
    X.save(); X.globalAlpha = a * cl(k * 1.6); X.translate(x + (1 - eo(k)) * (SWIM.has(v.key) ? 260 : 0), y0); const e = SWIM.has(v.key) ? eo(k) : es(k); X.scale(s * e, s * e);
    (VIS[v.key] || (() => { }))(); X.restore();
  });
}
window.DablaVis = { plan, draw, under, match, KEYS: Object.keys(VIS) };
})();
