import fs from 'fs';
const html = fs.readFileSync('./templates/index.html','utf8');
const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const start = js.indexOf('function renderClaimsBlock');
const end   = js.indexOf('function renderRelevanceBlock');
const esc = s => s===null||s===undefined||s===''?'':String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
const xp = (t,i,b) => b ? `<div class="xp"><span>${t}</span><div class="xp-body">${b}</div></div>` : '';
const mk = new Function('esc','xp', js.slice(start,end) + '; return {renderClaimsBlock};');
const {renderClaimsBlock} = mk(esc,xp);

let P=0,F=0; const chk=(n,c,e='')=>{c?(P++,console.log(`  PASS  ${n}${e?'  ['+e+']':''}`)):(F++,console.log(`  FAIL  ${n}  ${e}`));};
const bad = h => /undefined|NaN|\[object Object\]/.test(h);

const cluster = (n, over) => Object.assign({
  n, canonical_text:`claim ${n}`, claim_count:12, author_count:5,
  first_seen_at:'2026-11-02T08:00:00Z', item_ids:['i1','i2'], reportable:true,
  floor_reason:null
}, over||{});

const full = {
  enabled:true, model:'claude-haiku-4-5', prompt_version:'read_v1',
  case_id:'c-123',
  reading:{items:600, read:588, failed:12, skipped:140, batches:24, coverage:0.98},
  gate:{items:600, kept:400, removed:170, unread:30,
        removed_by_reason:{'read as irrelevant to the subject':120,
                           'share or repost adding no assertion of its own':50}},
  grouping:{claims:900, clusters:22, reportable:3, semantic:true, backend:'voyage', note:null},
  claim_clusters:[cluster(0),cluster(1),cluster(2,{canonical_text:'the ceasefire is holding'}),
                  cluster(3,{reportable:false, claim_count:2, author_count:1,
                             floor_reason:'below the reporting floor: 2 claims from 1 authors, needs 8 from 3'})],
  narratives:[{frame:'Hezbollah is rearming in violation of the ceasefire',
               purpose:'justify renewed strikes', clusters:[0,1], is_counter:false},
              {frame:'The ceasefire is holding', purpose:'resist escalation',
               clusters:[2], is_counter:true}],
  errors:[]
};

console.log('\n=== the answer comes first ===');
let h = renderClaimsBlock(full);
chk('renders', h.length > 400);
chk('opens with what is claimed', /What is being claimed/.test(h));
chk('the claim text is there', /claim 0/.test(h));
chk('the narrative frame is there', /rearming in violation/.test(h));
chk('its purpose is stated', /justify renewed strikes/.test(h));
chk('claims precede the gap figures', h.indexOf('claim 0') < h.indexOf('cl-gaps'));
chk('no undefined/NaN', !bad(h), h.slice(0,160));

console.log('\n=== every claim carries its evidence ===');
chk('carrier count shown', /5<\/b> accounts/.test(h));
chk('claim count shown', /12<\/b> claims/.test(h));
chk('item count shown', /2<\/b> items/.test(h));
chk('first seen is dated', /first seen here 2026-11-02/.test(h));
chk('first seen is never "first ever"', !/first ever/i.test(h));

const noCarrier = JSON.parse(JSON.stringify(full));
noCarrier.claim_clusters = [cluster(0,{item_ids:[]})];
noCarrier.narratives = [{frame:'f', clusters:[0], is_counter:false}];
let h2 = renderClaimsBlock(noCarrier);
chk('a cluster with no items does not render as a finding', !/claim 0/.test(h2));

const noDate = JSON.parse(JSON.stringify(full));
noDate.claim_clusters = [cluster(0,{first_seen_at:null})];
noDate.narratives = [];
h2 = renderClaimsBlock(noDate);
chk('a missing date is its own state, not blank', /first seen — unknown/.test(h2));
chk('and is marked as unknown', /class="u"/.test(h2));

console.log('\n=== counter-claims are filed separately ===');
chk('counter section exists', /Counter-claims/.test(h));
chk('the counter claim is tagged', /cl-tag counter/.test(h));
chk('it is not merged into the narrative it opposes',
    h.indexOf('Counter-claims') > h.indexOf('rearming in violation'));

console.log('\n=== the gaps sit next to the findings ===');
chk('read coverage stated', /read <b>588<\/b> of <b>600<\/b>/.test(h));
chk('the scan cap is disclosed', /140 beyond the scan cap/.test(h));
chk('failures are disclosed', /12 could not be read/.test(h));
chk('removals are counted', /removed <b>170<\/b>/.test(h));
chk('and broken down by reason', /120 read as irrelevant/.test(h));
chk('unread is separate from removed', /30 unread/.test(h));
chk('below-floor clusters are counted, not hidden', /22 clusters, 3 above/.test(h));
chk('the model and prompt version are on the record',
    /claude-haiku-4-5/.test(h) && /read_v1/.test(h));
chk('the evidence locker is reachable', /including what was removed/.test(h));
chk('the case id is shown', /c-123/.test(h));

console.log('\n=== it says when it could not cluster across languages ===');
const noKey = JSON.parse(JSON.stringify(full));
noKey.grouping = {clusters:22, reportable:3, semantic:false,
  note:'no embeddings backend (set VOYAGE_API_KEY) — claims were matched on identical text only, so the same claim in two languages is counted as two'};
h2 = renderClaimsBlock(noKey);
chk('the caveat is shown', /VOYAGE_API_KEY/.test(h2));
chk('as a warning, not a footnote', /cl-note/.test(h2));
chk('it is absent when semantic clustering worked', !/cl-note/.test(h));

console.log('\n=== empty and failed states tell the truth ===');
h2 = renderClaimsBlock({enabled:true, reading:{items:400,read:400}, gate:{kept:400,removed:0,unread:0,items:400},
                        grouping:{clusters:6, reportable:0}, claim_clusters:[], narratives:[]});
chk('no reportable claim says so', /No claim reached the reporting floor/.test(h2));
chk('and says it is about the corpus, not the subject',
    /not a finding about the subject/.test(h2));
chk('it does not claim zero clusters were found', /6 cluster/.test(h2));

h2 = renderClaimsBlock({enabled:true, error:'Anthropic API 400: credit balance too low'});
chk('a failed reading layer is stated', /reading layer failed/.test(h2));
chk('with the real reason', /credit balance too low/.test(h2));
chk('and is not mistaken for an empty corpus',
    /not the same as nothing being there/.test(h2));

chk('no block at all when the flag is off', renderClaimsBlock({enabled:false})==='');
chk('no block when there is no pipeline', renderClaimsBlock(null)==='');

console.log('\n=== hostile content is escaped ===');
h2 = renderClaimsBlock({enabled:true, reading:{items:1,read:1}, gate:{kept:1,items:1},
  grouping:{clusters:1,reportable:1},
  claim_clusters:[cluster(0,{canonical_text:'<img src=x onerror=alert(1)>'})],
  narratives:[{frame:'<script>alert(2)</script>', clusters:[0], is_counter:false}]});
chk('a claim cannot inject markup', !/<img src=x/.test(h2) && /&lt;img/.test(h2));
chk('a frame cannot inject a script', !/<script>alert/.test(h2));

console.log(`\n${'='.repeat(46)}\n  ${P} passed, ${F} failed\n${'='.repeat(46)}`);
process.exit(F?1:0);
