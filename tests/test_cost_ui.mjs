import fs from 'fs';
const html = fs.readFileSync('./templates/index.html','utf8');
const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const start = js.indexOf('function renderCostBlock');
const end   = js.indexOf('function renderLimits');
const esc = s => s===null||s===undefined||s===''?'':String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
const mk = new Function('esc', js.slice(start,end) + '; return {renderCostBlock};');
const {renderCostBlock} = mk(esc);

let P=0,F=0; const chk=(n,c,e='')=>{c?(P++,console.log(`  PASS  ${n}${e?'  ['+e+']':''}`)):(F++,console.log(`  FAIL  ${n}  ${e}`));};
const bad = h => /undefined|NaN|\[object Object\]/.test(h);

const cost = (over) => Object.assign({
  claude:{by_model:{'claude-haiku-4-5':{}}, calls:24, failed_calls:0,
          input_tokens:112000, output_tokens:90000, tokens_measured:true,
          usd:0.562, unpriced_models:[]},
  vendor:{by_vendor:{}, calls:30, credits:630, credits_estimated:true,
          unmetered_endpoints:[]},
  complete:true, unattributed:{claude_calls:0, vendor_calls:0}
}, over||{});

console.log('\n=== the normal case ===');
let h = renderCostBlock({cost:cost()});
chk('renders', h.length > 100);
chk('dollars to four places', /\$0\.5620/.test(h), 'a search costing half a cent must not round to $0.00');
chk('tokens are abbreviated', /112\.0k in/.test(h) && /90\.0k out/.test(h));
chk('call count shown', /24 calls/.test(h));
chk('the model is named', /claude-haiku-4-5/.test(h));
chk('credits shown', /630/.test(h));
chk('no undefined/NaN', !bad(h), h.slice(0,160));

console.log('\n=== measured and estimated are never conflated ===');
chk('credits are labelled an estimate', /per-call estimate, not metered/.test(h));
let h2 = renderCostBlock({cost:cost({vendor:Object.assign(cost().vendor,{credits_estimated:false})})});
chk('and the label is absent when they were metered', !/per-call estimate/.test(h2));

console.log('\n=== a withheld total reads as unknown, never as zero ===');
h2 = renderCostBlock({cost:cost({claude:Object.assign(cost().claude,
  {usd:null, unpriced_models:['claude-made-up-9']})})});
chk('no dollar figure is invented', !/\$/.test(h2));
chk('it says unpriced', /unpriced/.test(h2));
chk('in the warning colour', /ct-unknown/.test(h2));
chk('and names the model', /claude-made-up-9/.test(h2));
chk('explaining tokens are counted but not costed', /counted but not costed/.test(h2));

h2 = renderCostBlock({cost:cost({vendor:Object.assign(cost().vendor,
  {credits:null, unmetered_endpoints:['scrapebadger/some/new/endpoint']})})});
chk('credits read incomplete, not 0', /incomplete/.test(h2) && !/>0</.test(h2));
chk('the endpoint is named', /some\/new\/endpoint/.test(h2));

console.log('\n=== failures and uncounted calls are surfaced ===');
h2 = renderCostBlock({cost:cost({claude:Object.assign(cost().claude,{failed_calls:3})})});
chk('failed calls are shown', /3 failed/.test(h2));
chk('as a warning', /ct-unknown">3 failed/.test(h2));

h2 = renderCostBlock({cost:cost({unattributed:{claude_calls:5, vendor_calls:2}})});
chk('uncounted calls are disclosed', /5 Claude and 2 vendor calls/.test(h2));
chk('and the total is called a floor', /a floor, not a sum/.test(h2));

console.log('\n=== it is absent when there is nothing to report ===');
chk('no cost key, no block', renderCostBlock({})==='');
chk('null cost, no block', renderCostBlock({cost:null})==='');

console.log('\n=== a zero-cost search is stated, not hidden ===');
h2 = renderCostBlock({cost:cost({claude:Object.assign(cost().claude,
  {usd:0, calls:0, input_tokens:0, output_tokens:0, by_model:{}}),
  vendor:Object.assign(cost().vendor,{credits:0, calls:0, credits_estimated:false})})});
chk('$0.0000 is shown', /\$0\.0000/.test(h2));
chk('and singular call wording is right', /0 paid calls/.test(h2), h2.match(/\d+ paid call[s]?/)?.[0]);

console.log('\n=== only diagnostics reaches this ===');
const limitsSrc = js.slice(js.indexOf('function renderLimits'), js.indexOf('function renderThreatBlock'));
const diagEnd = limitsSrc.indexOf('CLIENT VIEW');
chk('renderCostBlock is called inside the diagnostic branch',
    limitsSrc.slice(0,diagEnd).includes('renderCostBlock('));
chk('and NOT in the client-facing branch',
    !limitsSrc.slice(diagEnd).includes('renderCostBlock('),
    'what XTag spends is an internal figure');

console.log(`\n${'='.repeat(46)}\n  ${P} passed, ${F} failed\n${'='.repeat(46)}`);
process.exit(F?1:0);
