/* Cover for the New case page and the Settings menu (Dec 2026).
 *
 * The module is lifted out of the console and run in Node against empty,
 * thin and hostile saved-case indexes. What this suite holds it to: the page a
 * new case opens on follows session-then-default-then-Ring, every figure comes
 * from /api/status or the analyst's own saved cases, an unavailable fact is
 * said to be unavailable, and nothing a query contains reaches the page
 * unescaped. */
import fs from 'fs';
const html = fs.readFileSync('./templates/index.html', 'utf8');
const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];

let P = 0, F = 0;
const chk = (n, c, e = '') => { c ? (P++, console.log(`  PASS  ${n}`)) : (F++, console.log(`  FAIL  ${n}  ${e}`)); };

const a = js.indexOf('/* ═══ NEW CASE PAGE');
const b = js.indexOf('/* ══════════════════════════════════════════════════════════════\n   WATCHLISTS & ALERTS');
const src = js.slice(a, b);
const fnSrc = (name) => {
  const i = js.indexOf('function ' + name + '(');
  if (i < 0) throw new Error('missing ' + name);
  const j = js.indexOf('\nfunction ', i + 10), k = js.indexOf('\n/*', i + 10);
  return js.slice(i, [j, k].filter(x => x > 0).reduce((x, y) => Math.min(x, y), js.length));
};
const helpers = ['esc', 'num', 'parseTs', 'ago', 'relTime', 'bandClass'].map(fnSrc).join('\n');
const bands = js.slice(js.indexOf('var THREAT_BANDS='), js.indexOf('function bandClass('));

function store() { const m = {}; return { getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); },
  removeItem: k => { delete m[k]; }, _m: m }; }
const mk = new Function('state', `
  var localStorage=state.ls, sessionStorage=state.ss;
  var HIST=state.hist||[], WL=state.wl||[];
  function loadHist(){return HIST;} function loadWL(){return WL;}
  var theme='dark'; function toggleTheme(){theme=theme==='dark'?'light':'dark';}
  var els={win:{value:String(state.win||7),options:[{value:'1',textContent:'24 h'},{value:'7',textContent:'7 days'},{value:'90',textContent:'90 days'}]}};
  function $(id){return els[id]||null;}
  var XG={reset:function(){},build:function(){},draw:function(){},count:function(){return 0;},st:{lanes:[],clusters:[]}};
  function caseGet(){return Promise.resolve(null);} function pm(p){return{n:p};} function doSearch(){}
  var document={addEventListener:function(){},querySelectorAll:function(){return[];},querySelector:function(){return null;},activeElement:null};
  var window={addEventListener:function(){}};
  var fetch=undefined;
  ${bands}
  ${helpers}
  ${src}
  return {ncPage:ncPage,ncDefault:ncDefault,ncSession:ncSession,ncSet:ncSet,ncReset:ncReset,ncFamilies:ncFamilies,ncCount:ncCount,
          ncDelta:ncDelta,ncDeskHead:ncDeskHead,ncRing:ncRing,ncDesk:ncDesk,ncStage:ncStage,ncPlan:ncPlan,ncPlanExp:ncPlanExp,
          ncDial:ncDial,ncAngles:ncAngles,ncRingFams:ncRingFams,ncLabBox:ncLabBox,ncPlaceLabels:ncPlaceLabels,
          setStatus:function(s,failed){ncStatus=s;ncStatusFailed=!!failed;}};
`);

const now = Date.now(), H = 36e5;
const STATUS = { telegram_channels: 20, state_media_feeds: 17,
  embeddings: { semantic: false },
  platforms: { x: 'live', tiktok: 'live', reddit: 'live', instagram: 'paused', youtube: 'live', bluesky: 'nologin',
    mastodon: 'live', hackernews: 'live', gnews: 'live', google: 'off', gdelt: 'live', telegram: 'live',
    state_media: 'live', podcasts: 'live', academic: 'live' } };
const HOSTILE = '<img src=x onerror=alert(1)>"\'&';
const HIST = [
  { id: 'c1', q: 'Port strike claims', ts: now - 2 * H, state: 'done', band: 'high', score: 61.4, docs: 400, plats: ['x', 'telegram'],
    prev: { ts: now - 30 * H, docs: 120, score: 44, band: 'elevated' } },
  { id: 'c2', q: HOSTILE, ts: now - 5 * H, state: 'done', band: 'moderate', score: 30, docs: 10, plats: ['x'], prev: { docs: 10, score: 30, band: 'moderate' } },
  { id: 'c3', q: 'Partial one', ts: now - 9 * H, state: 'partial', docs: 50, plats: [] },
  { id: 'c4', q: 'Never compared', ts: now - 20 * H, state: 'done', band: 'low', score: 5, docs: 3, plats: ['x'], prev: null },
];

console.log('\n=== which page a new case opens on ===');
let ls = store(), ss = store();
let M = mk({ ls, ss });
chk('Ring when nothing is set', M.ncPage() === 'ring');
ls.setItem('xtag-newcase-page', 'desk');
chk('the default wins over Ring', M.ncPage() === 'desk');
ss.setItem('xtag-newcase-page', 'plan');
chk('this session wins over the default', M.ncPage() === 'plan');
ss.setItem('xtag-newcase-page', 'nonsense'); ls.setItem('xtag-newcase-page', '<script>');
chk('an invalid stored value falls back to Ring', M.ncPage() === 'ring');
ls = store(); ss = store(); M = mk({ ls, ss });
M.ncSet('stage', 'session');
chk('a session choice does not touch the default', M.ncPage() === 'stage' && ls.getItem('xtag-newcase-page') === null && M.ncDefault() === 'ring');
M.ncSet('ring', 'session');
chk('choosing the default for the session clears the override', ss.getItem('xtag-newcase-page') === null && M.ncPage() === 'ring');
M.ncSet('stage', 'session'); M.ncSet('plan', 'default');
chk('making a page the default clears the session override', M.ncPage() === 'plan' && ss.getItem('xtag-newcase-page') === null);
M.ncSet('ring', 'default');
chk('Ring as the default is stored as no preference', ls.getItem('xtag-newcase-page') === null);
M.ncSet('desk', 'default'); M.ncSet('stage', 'session'); M.ncReset();
chk('Reset to Ring clears both', M.ncPage() === 'ring' && ls.getItem('xtag-newcase-page') === null && ss.getItem('xtag-newcase-page') === null);
M.ncSet('evil', 'default');
chk('an unknown page is refused', ls.getItem('xtag-newcase-page') === null);

console.log('\n=== sources come from /api/status ===');
M = mk({ ls: store(), ss: store() });
const fams = M.ncFamilies(STATUS), cnt = M.ncCount(fams);
chk('no status, no families', M.ncFamilies(null) === null && M.ncFamilies({}) === null);
chk('one tick per Telegram channel and per state-media feed', fams[0].ticks.length === 20 && fams[1].ticks.length === 17);
chk('social counts what is live', fams[3].sub === '6 of 8 live', fams[3].sub);
chk('totals add up', cnt.total === 20 + 17 + 1 + 8 + 3 + 2 && cnt.live === cnt.total - 3, JSON.stringify(cnt));
chk('what is down is named, in words', cnt.down.includes('Instagram paused') && cnt.down.includes('Bluesky not signed in') && cnt.down.includes('Google web off'));
chk('the dial draws one line per source plus the 90-day window', (M.ncDial(fams).match(/<line /g) || []).length === cnt.total + 90);
const off = JSON.parse(JSON.stringify(STATUS)); off.platforms.telegram = 'off'; off.telegram_channels = 0;
chk('Telegram with no channels says so', M.ncFamilies(off)[0].sub === 'no channels set');

console.log('\n=== what moved ===');
chk('a case run once has nothing to compare', M.ncDelta(HIST[3]).t === 'first run' && !M.ncDelta(HIST[3]).moved);
chk('a partial case is not assessed', M.ncDelta(HIST[2]).t === 'not assessed');
const d0 = M.ncDelta(HIST[0]);
chk('a band change and a score change are both reported', d0.moved && d0.bandMoved && d0.t.includes('17') && d0.t.includes('from elevated'), d0.t);
chk('documents gained are counted', d0.dd === 280);
chk('same score and band is no change', M.ncDelta(HIST[1]).t === 'no change' && !M.ncDelta(HIST[1]).moved);
chk('no cases: says so', M.ncDeskHead([]).h.startsWith('No cases yet'));
chk('nothing run twice: says there is nothing to compare', M.ncDeskHead([HIST[3]]).h.includes('nothing to compare'));
const hd = M.ncDeskHead(HIST);
chk('the headline counts the movers and names the biggest', hd.h.startsWith('One of your four cases moved') && hd.h.includes('Port strike claims went from elevated to high'), hd.h);
chk('the facts come from the cases', hd.facts.some(f => f.v === '44 → 61') && hd.facts.some(f => f.v === '+280'));

console.log('\n=== the four pages render, and escape ===');
for (const [name, histIn, st] of [['empty', [], null], ['thin', [HIST[3]], STATUS], ['hostile', HIST, STATUS]]) {
  M = mk({ ls: store(), ss: store(), hist: histIn, wl: name === 'hostile' ? [{ id: 'w', query: HOSTILE, last_checked: new Date().toISOString(),
    last_alerts: [{ message: HOSTILE }] }] : [] });
  M.setStatus(st, false);
  for (const pg of ['ncRing', 'ncDesk', 'ncStage', 'ncPlan']) {
    let out = '';
    try { out = M[pg](); } catch (e) { chk(`${pg} on ${name}`, false, e.message); continue; }
    chk(`${pg} renders on ${name}`, typeof out === 'string' && out.length > 200);
    chk(`${pg} on ${name} lets no markup through`, !out.includes('<img src=x') && !/onerror=alert/.test(out.replace(/&lt;img src=x onerror=alert\(1\)&gt;/g, '')));
  }
}
M = mk({ ls: store(), ss: store(), hist: [] });
M.setStatus(null, false);
chk('before status arrives the page says it is reading it', M.ncRing().includes('Reading source status'));
M.setStatus(null, true);
chk('when status fails the page says it is unavailable', M.ncRing().includes('Source status unavailable') && M.ncDesk().includes('Source status unavailable'));
chk('Stage with no case says where the graph will appear', M.ncStage().includes('Your last case shows here'));
chk('Ring with no case offers nothing to continue', !M.ncRing().includes('ns-cont'));
M = mk({ ls: store(), ss: store(), hist: HIST }); M.setStatus(STATUS, false);
chk('Ring continues the newest saved case', M.ncRing().includes('data-act="hist" data-i="0"') && M.ncRing().includes('Port strike claims'));
chk('the window on the dial follows the time window', mk({ ls: store(), ss: store(), win: 90 }).ncDial(null).split('t-w on').length - 1 === 90);
chk('Plan names what it cannot see', M.ncPlan().includes('Instagram paused') && M.ncPlan().includes('not read as absence'));
chk('Plan says how narratives are clustered', M.ncPlan().includes('by shared wording'));

console.log('\n=== the expansion preview ===');
let e = M.ncPlanExp({ query: 'hezbollah drone footage', ar: ['حزب الله'], fa: [], he: ['חיזבאללה'], matched: ['hezbollah', 'drone'], english_only: ['footage'], model_fallback: false });
chk('it shows each language that has terms, and only those', e.includes('>AR<') && e.includes('>HE<') && !e.includes('>FA<'));
chk('right-to-left terms are isolated', e.includes('<bdi dir="rtl" lang="ar">حزب الله</bdi>'));
chk('words left in English are named', e.includes('“footage” is not in the lexicon'));
e = M.ncPlanExp({ query: 'desalination', ar: [], fa: [], he: [], matched: [], english_only: [], model_fallback: true });
chk('no lexicon match with the model on: says the model translates it', e.includes('the model translates it'));
e = M.ncPlanExp({ query: HOSTILE, ar: [HOSTILE], fa: [], he: [], matched: ['x'], english_only: [HOSTILE], model_fallback: false });
chk('a hostile query is escaped in the preview', !e.includes('<img src=x'));
chk('an empty box asks for a narrative', M.ncPlanExp(null).includes('Type a narrative'));

console.log('\n=== the shell ===');
chk('the gear replaces the theme toggle', html.includes('id="settingsBtn"') && !html.includes('data-act="theme" id="themeBtn"'));
chk('Settings holds the New case page and Theme', html.includes('<legend>New case page</legend>') && html.includes('<legend>Theme</legend>'));
chk('both scopes are offered', html.includes('value="session"') && html.includes('value="default"') && html.includes('For this session') && html.includes('Make it my default'));
chk('no sample cases are baked into the page', !/Ashdod|Hezbollah drone|Al Mayadeen/.test(src));
chk('the old hero and its static chips are gone', !html.includes('id="hero"') && !js.includes("var SUGS="));
chk('a new case opens on the page, a search leaves it', js.includes('setStart(true);') && (js.match(/setStart\(false\);/g) || []).length >= 2);

console.log('\n=== the ring, sized and placed ===');
{
  const M = mk({ ls: store(), ss: store(), win: 7 });
  const rf = M.ncRingFams(M.ncFamilies(STATUS)), ang = M.ncAngles(rf);
  chk('the ring opens on Telegram, then the small families, state media across the bottom',
    rf.map(f => f.k).join() === 'telegram,podcasts,academic,news,state_media,social');
  const t0 = ang[0], mid0 = (t0[0] + t0[t0.length - 1]) / 2;
  chk('the first family is centred on twelve o\'clock', Math.abs(mid0) < 1e-9);
  const all = ang.flat(), last = all[all.length - 1];
  chk('ticks run clockwise and close the circle without overlapping', all.every((a, i) => !i || a > all[i - 1]) && last - all[0] < 360);
  const big = ang[rf.findIndex(f => f.k === 'state_media')], bm = (big[0] + big[big.length - 1]) / 2;
  chk('state media sits across the bottom', Math.abs(bm - 180) < 30, bm.toFixed(1));

  const g = { W: 1210, H: 613, cx: 605, cy: 306.5, R: 280 };
  const widths = rf.map(f => Math.ceil(6.8 * Math.max(f.name.length, f.sub.length)) + 2);   // Geist 12px / Geist Mono 11px run about 6.6px a character
  const corner = [18, 493, 321, 591];
  const labs = M.ncPlaceLabels(g, rf, ang, widths, [corner]);
  chk('every family label is placed at Tej-laptop size', Array.isArray(labs) && labs.filter(Boolean).length === rf.length);
  const boxes = (labs || []).map((L, i) => { const w = widths[i], x0 = L.anc === 'start' ? L.x : L.anc === 'end' ? L.x - w : L.x - w / 2; return [x0, L.y - 10, x0 + w, L.y + 19]; });
  const hit = (a, b) => !(b[0] > a[2] || b[2] < a[0] || b[1] > a[3] || b[3] < a[1]);
  chk('no two labels overlap', boxes.every((a, i) => boxes.every((b, j) => j <= i || !hit(a, b))));
  chk('no label sits on the corner', boxes.every(b => !hit(b, corner)));
  chk('every label stays on the page', boxes.every(b => b[0] >= 8 && b[1] >= 8 && b[2] <= g.W - 8 && b[3] <= g.H - 8));
  const clear = b => { const nx = Math.max(b[0], Math.min(g.cx, b[2])), ny = Math.max(b[1], Math.min(g.cy, b[3])); return Math.hypot(nx - g.cx, ny - g.cy) >= g.R + 24; };
  chk('every label clears the ticks at full reach', boxes.every(clear));
  chk('a ring that cannot place its labels is refused', M.ncPlaceLabels({ W: 420, H: 300, cx: 210, cy: 150, R: 140 }, rf, ang, widths, []) === null);
  const L = M.ncLabBox(g, 90, 100), Lt = M.ncLabBox(g, 0, 100), Lb = M.ncLabBox(g, 180, 100), Ll = M.ncLabBox(g, 270, 100);
  chk('labels anchor away from the ring', L.anc === 'start' && Ll.anc === 'end' && Lt.anc === 'middle' && Lb.anc === 'middle');
  chk('top labels sit above the ring, bottom labels below it', Lt.b[3] < g.cy - g.R - 14 && Lb.b[1] > g.cy + g.R + 14);
  const svg = M.ncDial(M.ncFamilies(STATUS), Object.assign({}, g, { labs }));
  chk('the dial draws one label per family', (svg.match(/class="lab"/g) || []).length === rf.length);
  chk('the dial draws the reading head', (svg.match(/<circle data-l=/g) || []).length === 6);
  chk('the window label can be left out', !M.ncDial(null, Object.assign({}, g, { noWl: true })).includes('nc-wl'));
}
console.log('\n=== the ring page, finishing ===');
chk('no duplicate X mark inside the ring', !src.includes('ns-mark'));
chk('the headline breaks into two balanced lines', /\.ns-rc h1\{max-width:12\.5em;/.test(html));
chk('the ring is laid out from the page, not a fixed viewBox', src.includes('function ncLayoutRing(') && src.includes("svg.setAttribute('viewBox'"));
chk('the search keeps clear air inside the ring', /var NC_AIR=\d+;/.test(src) && +src.match(/var NC_AIR=(\d+);/)[1] >= 30);
chk('compact steps before the ring steps aside', src.includes("levels=['','c1','c2','c3']") && src.includes("classList.add('nr')"));
chk('the ring centres beside the saved-cases drawer', src.includes("classList.add('beside')") && html.includes('.ns-ring.beside .ns-corner.l{display:none;}'));
chk('the sweep holds still with reduced motion', src.includes("prefers-reduced-motion: reduce") && src.includes('function ncMotionOk('));
chk('the sweep stops when the page is hidden or left', /if\(!svg\|\|!onStart\(\)\|\|document\.hidden/.test(src));
chk('only live sources light; off ones stay dim', src.includes("querySelectorAll('.t-live')") && !/t-off'\)\.forEach[^;]*style\.stroke/.test(src));
chk('changing the window animates the marks, not a redraw', src.includes('function ncWinUpdate(') && src.includes('ncWinUpdate();'));
chk('the drawer toggle re-centres the ring', js.includes("if(onStart()&&ncPage()==='ring')ncDrawRing(false);"));
chk('the off-canvas panel cannot widen the page on phones', html.includes('overflow-x:clip;}'));

console.log(`\n${'='.repeat(46)}\n  ${P} passed, ${F} failed\n${'='.repeat(46)}`);
process.exit(F ? 1 : 0);
