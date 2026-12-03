/* Cover for the Constellation stage (Dec 2026): the propagation graph's model.
 *
 * The graph is the first thing an analyst sees after a search, so it has to say
 * only what the payload supports. These checks pin the rules that keep it
 * honest: undated accounts are counted and never placed, accounts outside the
 * window are counted and never placed, cluster membership uses the detector's
 * own actor keys, the axis fits the activity rather than the searched window,
 * the origin is withheld for archive depth, and the shell still carries every
 * id the rest of the console depends on. */
import fs from 'fs';
const html = fs.readFileSync('./templates/index.html','utf8');
const js   = html.match(/<script>([\s\S]*?)<\/script>/)[1];

let P=0,F=0;
const chk=(n,c,e='')=>{c?(P++,console.log(`  PASS  ${n}${e?'  ['+e+']':''}`))
                        :(F++,console.log(`  FAIL  ${n}  ${e}`));};

// Lift the XG module out of the console and run its model in Node.
const s = js.indexOf('var XG=(function(){');
const e = js.indexOf('\n})();', s) + 6;
chk('the graph module exists', s > 0 && e > s);
const parseTs = ts => { if(!ts) return null; const d = new Date(ts); return isNaN(d) ? null : d; };
const mk = new Function('$','parseTs','pm','esc', js.slice(s, e) + '; return XG;');
const XG = mk(() => null, parseTs, p => ({n:p}), x => String(x));

const H = 36e5, T1 = Date.parse('2026-12-02T09:40:00Z');
const at = h => new Date(T1 - (41 - h) * H).toISOString();
const doc = (platform, author, h, eng=10, extra={}) =>
  ({platform, author, url:`https://e.org/${platform}/${author}/${Math.random()}`, timestamp: h===null?null:at(h), engagement:eng, ...extra});

const data = {
  query:'q', window:{days:7},
  platforms:{
    telegram:{results:[doc('telegram','@origin',0,900), doc('telegram','@origin',2,100), doc('telegram','@rep',1)]},
    x:{results:[doc('x','@A',3), doc('x','@B',3.1), doc('x','@C',30), doc('x','@nodate',null)]},
    state_media:{results:[doc('state_media','Outlet',9,50,{credibility:'state'})]},
    reddit:{results:[doc('reddit','u/old',-9*24)]},
  },
  coordination:{coordination_score:60, clusters:[{actors:['x:@a','x:@b'], actor_count:2, cohesion:.8, traits:['text']}]},
  propagation:{origin:'telegram', spread_hours:39},
};
const st = XG.build(data);

console.log('\n=== what is placed, and what is only counted ===');
chk('one node per account per platform', st.acts.length === 6, String(st.acts.length));
chk('an undated account is counted, not placed', st.undated === 1 && !st.acts.some(a => a.name === '@nodate'));
chk('an account older than the window is counted, not placed', st.older === 1 && !st.acts.some(a => a.name === 'u/old'));
const o = st.acts.find(a => a.name === '@origin');
chk('posts are folded into their account', o && o.docs.length === 2 && o.eng === 1000);
chk('first post is the earliest dated post', o && o.first === Date.parse(at(0)));
chk('state media is marked from the payload', st.acts.find(a => a.name === 'Outlet').state === true);

console.log('\n=== coordination comes from the detector, not the picture ===');
chk('cluster members match on the detector\'s platform:author key',
    st.clusters[0].members.map(a => a.name).join(',') === '@A,@B');
chk('an account outside the cluster is not coloured as one', st.acts.find(a => a.name === '@C').clu === null);
chk('members are ordered by first post', st.clusters[0].members[0].first <= st.clusters[0].members[1].first);

console.log('\n=== the axis is where the activity is ===');
chk('the axis ends at the newest post, not the wall clock', st.t1 === Date.parse(at(30)));
chk('the axis starts at the first post, not the window edge', st.t0 > st.win0 && st.t0 <= Date.parse(at(0)));
chk('lanes run in the order platforms picked the story up',
    st.lanes.map(l => l.pid).join(',') === 'telegram,x,state_media', st.lanes.map(l => l.pid).join(','));

console.log('\n=== rendering rules in the source ===');
const mod = js.slice(s, e);
chk('origin is withheld beyond 90 days of spread', mod.includes('archive=(prop.spread_hours||0)>24*90'));
chk('a label with nowhere to go is dropped, not stacked', mod.includes('if(!free(b))continue;'));
chk('a new case opens on the Narrative page, the home of a case', js.includes("XG.st.caseKey=key;setView('report');"));
chk('the graph tab is enabled only when there is a graph to show', js.includes('gt.disabled=!XG.count();'));
chk('a report tab always opens the sheet', js.includes("function setMode(btn){\n  setView('report');"));
chk('unknowns are shown as unknown', js.includes('Do not read this as absence.'));

console.log('\n=== the shell still carries what the console depends on ===');
for (const id of ['q','win','rail','railHist','railCount','railCountN','split','report','start','setPop','gridPanel','mediaGrid',
                  'filterPanel','sortPanel','watchPanel','load','ldPills','ldStatus','xgSvg','strip','inspBody','xgLegend'])
  chk(`#${id} is in the markup`, html.includes(`id="${id}"`));
chk('the three report tabs are intact', ['narrative','entities','timeline'].every(m => html.includes(`data-mode="${m}"`)));
chk('no emoji platform glyphs', !/[\u{1F300}-\u{1FAFF}]/u.test(js.slice(js.indexOf('var PM={'), js.indexOf('function pm('))));

console.log(`\n${'='.repeat(46)}\n  ${P} passed, ${F} failed\n${'='.repeat(46)}`);
process.exit(F?1:0);
