/* Cover for the Narrative and Timeline reading pages (Dec 2026).
 *
 * The pages are lifted out of the console and run in Node against the sample
 * case and against broken, thin and hostile payloads. What this suite holds
 * the pages to: every figure comes from the payload, anything missing is said
 * to be unknown rather than drawn as zero, and nothing the payload contains
 * can reach the page unescaped. */
import fs from 'fs';
const html = fs.readFileSync('./templates/index.html','utf8');
const js   = html.match(/<script>([\s\S]*?)<\/script>/)[1];

let P=0,F=0;
const chk=(n,c,e='')=>{c?(P++,console.log(`  PASS  ${n}`))
                        :(F++,console.log(`  FAIL  ${n}  ${e}`));};

const fnSrc = (name) => {
  const i = js.indexOf('function '+name+'(');
  if (i < 0) throw new Error('missing '+name);
  const j = js.indexOf('\nfunction ', i + 10);
  const k = js.indexOf('\n/*', i + 10);
  const end = [j,k].filter(x=>x>0).reduce((a,b)=>Math.min(a,b), js.length);
  return js.slice(i, end);
};
const a = js.indexOf('/* ═══ HOME — the Narrative and Timeline pages');
const b = js.indexOf('/* ══ STAGE — the propagation graph');
const homeSrc = js.slice(a, b);
const helpers = ['esc','num','parseTs','durH','findingClauses','findingConfidence','renderLangGap',
  'renderLimits','renderSummary','renderAiDown','ntArr','xtagDiagOn','relTime','renderClaimsBlock'].map(fnSrc).join('\n');
const pmSrc = js.slice(js.indexOf('var PM={'), js.indexOf('function pm(p)')) + fnSrc('pm');

const mk = new Function('state', `
  var restoredAt=state.restoredAt||null, currentCase=state.currentCase||null, activeMode='narrative';
  var briefState=state.briefState||'ready', briefHTML=state.briefHTML||'<dl></dl>';
  var XG={count:function(){return 187;}};
  var HIST=state.hist||[];
  function loadHist(){return HIST;}
  function $(){return null;}
  function renderWorking(){return '<div id="working"></div>';}
  var localStorage={getItem:function(){return null;},setItem:function(){}};
  ${pmSrc}
  ${helpers}
  ${homeSrc}
  return {renderHome:renderHome, renderTimePage:renderTimePage, briefFields:briefFields, homeLeadHTML:homeLeadHTML,
          hModel:hModel, tlBuckets:tlBuckets, tlChain:tlChain, tlUnitFor:tlUnitFor,
          setDensity:function(v){homeDensity=v;}, setUnit:function(v){tlUnit=v;}};
`);

const FX = JSON.parse(fs.readFileSync(new URL('./fixtures/ashdod.json', import.meta.url),'utf8')).phase2;
const clone = (o) => JSON.parse(JSON.stringify(o));
const BRIEF = "SITUATION: A claim that a hacktivist persona disabled chlorination at the plant is circulating.\n"+
  "DOMINANT NARRATIVE: Hacktivists poisoned the water.\nKEY ACTORS: @sayyad_cyber.\nCOORDINATION RISK: High.\n"+
  "ASSESSMENT: **Unverified.** No utility source reports an incident.";

console.log('\n=== the Narrative page on the sample case ===');
let H = mk({});
let h = H.renderHome(FX);
chk('it renders', h.startsWith('<div class="pv d-analyst'));
chk('it leads with the finding before the brief arrives', h.includes('id="homeLead"') && h.includes('The dominant narrative is'));
chk('the verdict carries the score and its band', h.includes('<div class="vd-n">72</div>') && h.includes('Threat, high'));
chk('confidence names what holds it down', h.includes('Held down by corpus purity.'));
chk('coordination is banded against the baseline', h.includes('High against a matched baseline'));
chk('the three facts are each grounded', h.includes('1 real-world event') && h.includes('Coordinated') && h.includes('107 posts in the last 6 hours, 77 in the 18 before'));
chk('a narrative shows its own count, not its cited sample', h.includes('140 posts') && h.includes('N1 cites 40 of its 140 posts'));
chk('the drivers of the score are listed with their contribution', h.includes('What drives the 72') && h.includes('17.3'));
chk('an unmeasured driver says so', h.includes('Geographic breadth</span><div class="p-bar"></div><code>not measured</code>'));
chk('the unknowns are stated, and not as absence', h.includes('Not known') && h.includes('Do not read any of these as absence.'));
chk('evidence is picked by role', ['Origin','Cluster C-1','Most reach','State media','N2 first','Latest'].every(r=>h.includes('>'+r+'<')));
chk('carriers open in the graph', h.includes('data-act="xgsel"') && h.includes('data-act="goclu" data-v="0"'));
chk('the working is not drawn outside Investigation', !h.includes('id="working"'));

console.log('\n=== the brief, density and what moved ===');
const withBrief = {...clone(FX), _brief: BRIEF};
const L = H.homeLeadHTML(withBrief);
chk('the lead uses the brief once it exists', L.brief && L.html.startsWith('A claim that a hacktivist persona'));
chk('the brief markdown is dropped, not rendered', L.html.includes('<span>Unverified. No utility source') && !L.html.includes('**'));
chk('an unstructured brief leaves the finding as the lead', !H.homeLeadHTML({...clone(FX), _brief:'just prose'}).brief);
H.setDensity('executive');
chk('Executive density is a class the page can hide working by', H.renderHome(FX).startsWith('<div class="pv d-executive'));
H.setDensity('investigation');
chk('Investigation density adds the working', H.renderHome(FX).includes('id="working"'));
H.setDensity('analyst');
const H2 = mk({currentCase:'c2', hist:[{id:'c2',q:FX.query,prev:{ts:Date.parse('2026-12-01T14:20:00Z'),docs:131,score:61,plats:['telegram','x','state_media','reddit']}}]});
const h2 = H2.renderHome(FX);
chk('what moved since the last run is counted', h2.includes('<b>+170</b> posts') && h2.includes('Threat <b>61 → 72</b>'));
chk('platforms that joined since are named', h2.includes('<b>Google News, TikTok, YouTube</b> joined'));
chk('narrative tracking feeds the same band', h2.includes('new narrative') && h2.includes('grew'));
chk('no previous run and no tracking means no band', !mk({}).renderHome({...clone(FX), narrative_tracking:null}).includes('nv-since'));

console.log('\n=== thin, broken and hostile payloads ===');
const bad = [{}, {totals:{}}, {totals:{mentions:0}}, {totals:{mentions:3}, platforms:{x:{results:[{url:'u',timestamp:null}]}}},
  {totals:{mentions:2}, platforms:null, threat:null, coordination:null, velocity:null, narratives:null, events:null},
  {totals:{mentions:2}, platforms:{x:{results:[{timestamp:'not a date', engagement:'x'}]}}, narratives:[{label:null, doc_urls:null}]}];
bad.forEach((p,i)=>{
  try{ H.renderHome(p); H.renderTimePage(p); chk('payload '+i+' renders without throwing', true); }
  catch(e){ chk('payload '+i+' renders without throwing', false, e.message); }
});
chk('an empty case says what was not collected', H.renderHome({totals:{mentions:0}, query:'q'}).includes('No post in the window matched this query.'));
const un = clone(FX); un.threat = {band:'unknown', score:null};
chk('an unscored threat is not drawn as a number', H.renderHome(un).includes('Threat not scored') && !H.renderHome(un).includes('What drives'));
const lv = clone(FX); lv.velocity.acceleration_basis.low_volume = true;
chk('a thin trend is not called', H.renderHome(lv).includes('Trend not called'));
const nc = clone(FX); nc.coordination = {coordination_score:12, clusters:[], risk:'low'};
chk('no cluster is stated, not omitted', H.renderHome(nc).includes('No coordinated cluster'));
const ub = clone(FX); ub.coordination.risk = 'unbanded';
chk('an unbanded coordination score is a magnitude', H.renderHome(ub).includes('No matched baseline'));
const x = clone(FX); x.query = '<img src=x onerror=alert(1)>'; x.narratives[0].label = '<script>1</script>';
x.platforms.telegram.results[0].excerpt = '<b onclick=1>hi</b>'; x.platforms.telegram.results[0].url='javascript:alert(1)';
const hx = H.renderHome(x) + H.renderTimePage(x);
chk('nothing from the payload reaches the page unescaped', !hx.includes('<img src=x') && !hx.includes('<script>1') && !hx.includes('<b onclick'));
chk('only web links become links', !hx.includes('href="javascript:'));

const many = clone(FX); many.narratives = many.narratives.concat([0,1,2].map(i=>({label:'Minor '+i, count:3, doc_urls:[]})));
const hm = H.renderHome(many);
chk('narratives beyond the four drawn are listed, not promised elsewhere',
    hm.includes('class="st-more"') && hm.includes('>N5<') && !hm.includes('listed under Investigation'));
chk('a narrative with no cited post says so in words', hm.includes('cites none of its 3 posts'));
chk('the graph count on Next comes from this payload, not a stale graph',
    /Open the graph<\/span><em>\d+ accounts<\/em>/.test(h));
chk('the post list can still be opened on a narrow window',
    html.includes('.split.solo:not(.show-grid) .grid-panel'));
chk('drift is marked without the threat colour', !h2.includes('class="warn"'));

console.log('\n=== the Timeline page ===');
let t = H.renderTimePage(FX);
chk('it renders', t.startsWith('<div class="pv" id="timePage">'));
chk('the first post is named with its account', t.includes('First post') && t.includes('Telegram · @sayyad_cyber'));
chk('time to reach every platform comes from the chain', t.includes('Reached 7 platforms') && t.includes('YouTube last'));
chk('the busiest hour is found', t.includes('Busiest hour'));
chk('velocity states its own rule', t.includes('more than 1.3 times the 77 in the 18 hours before'));
chk('the chain lists each first account and lag', t.includes('origin') && t.includes('+3h') && t.includes('@sayyad_cyber'));
chk('an event shows the posts either side of it', /posts? in the 6 hours after, \d+ in the 6 hours before/.test(t));
chk('set-aside and undated posts are stated', t.includes('1 post from before the window is set aside') && t.includes('5 undated posts are counted but not placed'));
const ar = clone(FX); ar.propagation.spread_hours = 24*400;
const ta = H.renderTimePage(ar), ha = H.renderHome(ar);
chk('archive depth is not drawn as spread', ta.includes('How far back each platform goes') && ta.includes('Archive depth, not spread'));
chk('archive depth withholds the origin on the Narrative page too', !ha.includes('>Origin<'));
const M = H.hModel(FX);
chk('the sample case is counted hour by hour', H.tlUnitFor(M) === 'hours');
H.setUnit('days');
chk('days can be chosen', H.tlUnitFor(M) === 'days' && H.tlBuckets(M,'days').n >= 2);
H.setUnit('auto');
const long = clone(FX); long.window = {days:30};
Object.values(long.platforms).forEach(p=>p.results.forEach((r,i)=>{ if(r.timestamp && i%3===0) r.timestamp = new Date(Date.parse(r.timestamp)-864e5*12).toISOString(); }));
chk('a long span switches to days on its own', H.tlUnitFor(H.hModel(long)) === 'days');
const B = H.tlBuckets(M,'hours');
chk('every dated post in the window lands in a bucket', B.c.reduce((s,v)=>s+v,0) === M.inwin.length);
chk('platform lanes follow the propagation chain', H.tlChain(FX,M).map(c=>c.pid).join(',') === 'telegram,x,state_media,reddit,gnews,tiktok,youtube');
const nd = clone(FX); Object.values(nd.platforms).forEach(p=>p.results.forEach(r=>{r.timestamp=null;}));
chk('a corpus with no dates says it cannot be placed', H.renderTimePage(nd).includes('No post in this case carries a usable date.'));

console.log(`\n  ${P} passed, ${F} failed`);
process.exit(F?1:0);
