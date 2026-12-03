/* Cover for the split, the tab views, and session persistence.
 *
 * The defect this suite exists for: all three tabs rendered the SAME fifteen
 * blocks before appending their own, so "Entities" meant scrolling past the
 * whole narrative report, and Key Entities and the geo breakdown were each
 * drawn under two different tabs. */
import fs from 'fs';
const html = fs.readFileSync('./templates/index.html','utf8');
const js   = html.match(/<script>([\s\S]*?)<\/script>/)[1];

let P=0,F=0;
const chk=(n,c,e='')=>{c?(P++,console.log(`  PASS  ${n}${e?'  ['+e+']':''}`))
                        :(F++,console.log(`  FAIL  ${n}  ${e}`));};

// Narrative and Timeline are reading pages (Dec 2026): each is its own
// function and owns its content; Entities keeps the report-and-grid branch.
const fnSrc = (name) => {
  const i = js.indexOf('function '+name+'(');
  if (i < 0) return '';
  const j = js.indexOf('\nfunction ', i + 10);
  return js.slice(i, j > 0 ? j : i + 40000);
};
const rr      = fnSrc('renderReport');
const iRead   = rr.indexOf("if(activeMode!=='entities'){");
const iEnt    = rr.indexOf("if(activeMode==='entities'){");
const reading = rr.slice(iRead, rr.indexOf('return;', iRead));
const shared  = rr.slice(rr.indexOf('return;', iRead), iEnt);
const entBranch = rr.slice(iEnt);
const home    = fnSrc('renderHome');
const timePg  = fnSrc('renderTimePage');
const working = fnSrc('renderWorking');

console.log('\n=== tabs are views, not appendices ===');
chk('the reading pages branch off before anything else is drawn',
    iRead > 0 && iEnt > iRead && reading.includes("activeMode==='timeline'?renderTimePage(data):renderHome(data)"));
chk('each page owns a function', home.length > 0 && timePg.length > 0 && working.length > 0);

// The heavy analytical blocks must appear under exactly ONE view.
const owned = {
  renderThreatBlock:      'working',
  renderRelevanceBlock:   'working',
  renderEventsBlock:      'working',
  renderCoordinationBlock:'entities',
  renderInauthBlock:      'entities',
  renderGeoBlock:         'entities',
  renderEntitiesView:     'entities',
};
const where = {working, entities: entBranch, timeline: timePg, home, shared};
for (const [needle, at] of Object.entries(owned)) {
  const hits = Object.entries(where).filter(([,src]) => src.includes(needle+'(')).map(([k])=>k);
  chk(`${needle} renders under ${at} only`, hits.length === 1 && hits[0] === at, hits.join('+') || 'nowhere');
}
chk('the full working is reached only from the Narrative page, under Investigation',
    home.includes("if(homeDensity==='investigation')") && home.includes('renderWorking(data)') &&
    !timePg.includes('renderWorking') && !entBranch.includes('renderWorking'));
chk('the retired timeline view is not drawn on any tab',
    !Object.values(where).some(src => src.includes('renderTimelineView(')));

chk('the Entities prefix does not carry the whole report',
    !shared.includes('renderThreatBlock') && !shared.includes('renderEventsBlock') &&
    !shared.includes('renderRelevanceBlock'),
    'a heavy block is still rendered above Entities');
chk('the Entities prefix keeps the answer',
    shared.includes('renderFinding(data)') && shared.includes('renderLimits(data)'));
chk('Entities keeps the summary ahead of the finding',
    shared.includes('html+=renderSummary(data);') &&
    shared.indexOf('html+=renderSummary(data);') < shared.indexOf('html+=renderFinding(data);'));
chk('the Narrative page carries the summary, the limits and the unknowns',
    home.includes('renderSummary(data)') && home.includes('renderLimits(data)') && home.includes('homeUnknown(data,M)'));
chk('the Narrative page leads with the answer, before the narratives',
    home.indexOf('id="homeLead"') > 0 && home.indexOf('id="homeLead"') < home.indexOf('id="homeStrip"'));
chk('the brief is not also drawn inside a tab',
    ![home, timePg, entBranch, working].some(src => src.includes('briefBody')));
chk('the collection gap is shown on every tab',
    shared.includes('renderLangGap(data)') && home.includes('renderLangGap(data)') && timePg.includes('renderLangGap(data)'));
chk('the language distribution is not repeated outside Entities',
    (rr.match(/lang-row/g)||[]).length === 1 && !home.includes('lang-row') && !timePg.includes('lang-row'));

console.log('\n=== duplication inside a tab ===');
chk('Key Entities is not drawn beside the actor list it duplicates',
    !entBranch.includes('Key Entities'));
chk('the actor list is the clickable one',
    js.includes('data-act="entgrid"') && js.includes('class="ent-row'));
chk('the actor count is the count the click produces',
    /var n=entDocCount\(e\.name\);/.test(js));
chk('Velocity is drawn once on Timeline',
    (timePg.match(/homeSec\('Velocity'/g)||[]).length === 1);
chk('the standalone events list is not stacked on the timeline',
    !timePg.includes('renderEventsBlock'));
chk('the timeline keeps the archive-depth rule',
    timePg.includes('(prop.spread_hours||0)>24*90') && timePg.includes('How far back each platform goes'));
chk('the timeline keeps the origin caveat', timePg.includes('prop.origin_caveat'));
chk('the post list opens beside a reading page on request',
    js.includes("sp.classList.toggle('solo',!homePosts)") && js.includes('homeposts:function()'));
chk('the post list shows while the analysis is still running',
    /function reportPending\(data\)\{[\s\S]{0,200}classList\.remove\('solo'\)/.test(js));

console.log('\n=== scroll and tab state ===');
chk('each tab remembers where it was read', js.includes('var tabScroll='));
chk('scroll is restored after the DOM is replaced',
    /restoreTabScroll[\s\S]{0,300}requestAnimationFrame/.test(js));
chk('re-clicking the active tab does not re-render',
    js.includes("if(btn.dataset.mode===activeMode)return;"));
chk('aria-selected tracks the active tab', js.includes("t.setAttribute('aria-selected'"));

console.log('\n=== split ===');
chk('the report gets 60% by default', js.includes('SPLIT_DEFAULT=60'));
chk('the width is a variable, not a hard cap',
    html.includes('.report-panel{width:var(--split,60%)'));
chk('the seam is draggable', html.includes('class="split-h"') && js.includes("h.addEventListener('mousedown',start)"));
chk('the seam answers the keyboard', js.includes("h.addEventListener('keydown'"));
chk('double-click resets to 60/40', js.includes("h.addEventListener('dblclick'"));
chk('the split is clamped to a usable range',
    js.includes('SPLIT_MIN=25') && js.includes('SPLIT_MAX=75'));
chk('the choice is remembered', js.includes("localStorage.setItem(SPLIT_KEY"));
chk('storage failure never breaks the layout',
    /localStorage\.setItem\(SPLIT_KEY[\s\S]{0,40}catch\(e\)/.test(js));
chk('one write per drag, not one per pixel',
    /function stop\(\)\{[\s\S]{0,220}applySplit\(splitPct,true\)/.test(js));
chk('canvas views are told the container changed',
    js.includes('EMAP.resize') && js.includes("new Event('resize')"));
chk('the seam is hidden where there is only one pane',
    html.includes('.split.landing .split-h{display:none;}'));

console.log('\n=== sessions ===');
chk('the rail remembers whether it was open', js.includes("localStorage.setItem(RAIL_KEY"));
chk('the rail opens itself when there is history to find',
    js.includes('setRail(v===null ? loadHist().length>0 : v===\'1\', false)'));
chk('rail init runs after HIST_KEY is assigned, not before',
    js.indexOf('initRail();') > js.indexOf("var HIST_KEY="),
    'initRail would read localStorage under the key `undefined`');
chk('"+" says where the search went', js.includes("Saved \\u201c'+kept+'\\u201d to your searches"));
chk('"+" opens the drawer holding it', /if\(kept\)\{[\s\S]{0,120}setRail\(true,true\)/.test(js));
chk('the saved row is highlighted so it can be found',
    js.includes('function railFlash(id)') && html.includes('.rh-item.flash'));
chk('a collapsed rail still advertises its contents',
    html.includes('id="railCount"') && js.includes("rcn.textContent="));
chk('the restore banner says it cost nothing',
    js.includes('no sources were queried and nothing was spent'));

console.log('\n=== the score is stated once ===');
chk('the threat block does not restate a score the finding already gave',
    js.includes("var solo=!((data.totals||{}).mentions)||!findingClauses(data).length;"));
chk('that check is not a DOM query against unrendered HTML',
    !/var solo=!document\.querySelector/.test(js),
    'the report is built as a string; nothing is in the DOM yet');
chk('the finding strip does not restate its own first sentence',
    !/fd-basis">'\+cf\.docs/.test(js));

console.log(`\n  ${P} passed, ${F} failed`);
process.exit(F ? 1 : 0);
