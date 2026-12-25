// Numeric grounding verifier. Mirrors variance_analyst/grounding.py (tests/grounding_parity.js checks parity).
(function(root){
const IGNORE=/\b\d{4}-\d{2}(?:-\d{2})?\b|\bFY\s*\d{2,4}\b|\bQ[1-4]\b|(?:^|\n)\s*\d+[.)]\s|\b(?:19|20)\d{2}\b/gi;
const CURRENCY=/(?<![A-Za-z0-9.])([+-])?\$([+-])?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?([KMBkmb])?(?![A-Za-z0-9])/g;
const PERCENT=/(?<![A-Za-z0-9.])([+-])?(\d+(?:\.\d+)?)%/g;
const UNITS=/(?<![A-Za-z0-9.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s+units\b/gi;
const UNITS_VS=/units(?:\s+sold)?\s+vs\s+(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\b/gi;
const MONTHS=/(?<![A-Za-z0-9.])(\d+)\s*\+?\s*(?:consecutive\s+)?months?\b|(?<![A-Za-z0-9.])(\d+)-month\b/gi;
const OF_LINES=/(?<![A-Za-z0-9.])(\d+)\s+of\s+(\d+)\s+lines\b/gi;
const SCALE={"":1,K:1e3,M:1e6,B:1e9};

function ignoredSpans(text){const out=[]; IGNORE.lastIndex=0; let m; while((m=IGNORE.exec(text))) out.push([m.index,m.index+m[0].length]); return out;}
function overlaps(s,e,spans){return spans.some(([a,b])=>s<b&&e>a);}
function parseNum(num,frac){const raw=num.replace(/,/g,"")+(frac?"."+frac:""); return {mag:parseFloat(raw),decimals:frac?frac.length:0};}

function extractClaims(text){
  const taken=ignoredSpans(text), claims=[];
  const add=(raw,value,kind,start,end,signed,scale,decimals)=>{
    if(overlaps(start,end,taken)) return; taken.push([start,end]);
    claims.push({raw,value,kind,start,end,signed,scale,decimals,grounded:false});};
  CURRENCY.lastIndex=0; let m;
  while((m=CURRENCY.exec(text))){
    const {mag,decimals}=parseNum(m[3],m[4]||null), suf=(m[5]||"").toUpperCase(), scale=SCALE[suf]||1;
    const sign=m[1]||m[2]||"", value=mag*scale*(sign==="-"?-1:1);
    add(m[0],value,"currency",m.index,m.index+m[0].length,!!sign,scale,decimals);}
  PERCENT.lastIndex=0;
  while((m=PERCENT.exec(text))){
    const raw=m[2], decimals=raw.includes(".")?raw.split(".")[1].length:0, mag=parseFloat(raw), sign=m[1]||"";
    add(m[0],mag*(sign==="-"?-1:1),"percent",m.index,m.index+m[0].length,!!sign,1,decimals);}
  const addCount=(num,start)=>{add(num,parseFloat(num.replace(/,/g,"")),"count",start,start+num.length,false,1,0);};
  UNITS.lastIndex=0; while((m=UNITS.exec(text))) addCount(m[1], m.index+m[0].indexOf(m[1]));
  UNITS_VS.lastIndex=0; while((m=UNITS_VS.exec(text))) addCount(m[1], m.index+m[0].lastIndexOf(m[1]));
  MONTHS.lastIndex=0; while((m=MONTHS.exec(text))){const raw=m[1]||m[2]; addCount(raw, m.index+m[0].indexOf(raw));}
  OF_LINES.lastIndex=0; while((m=OF_LINES.exec(text))){addCount(m[1], m.index+m[0].indexOf(m[1])); addCount(m[2], m.index+m[0].lastIndexOf(m[2]));}
  return claims.sort((a,b)=>a.start-b.start);
}

function addMoney(out, ...vals){vals.forEach(v=>{if(v===null||v===undefined||Number.isNaN(v)) return; out.push(+v, Math.abs(+v));});}
function addPct(out, ...vals){vals.forEach(v=>{if(v===null||v===undefined||Number.isNaN(v)) return; out.push(+v, Math.abs(+v), +v*100, Math.abs(+v)*100);});}
function addCount(out, ...vals){vals.forEach(v=>{if(v===null||v===undefined||Number.isNaN(v)) return; out.push(+v);});}
function uniq(xs){const s=new Set(); xs.forEach(x=>s.add(Math.round(x*1e10)/1e10)); return [...s];}

function summarize(ls){const s=(t,k)=>ls.filter(l=>l.account_type===t).reduce((a,l)=>a+l[k],0);
  const rb=s("revenue","budget"),ra=s("revenue","actual"),eb=s("expense","budget"),ea=s("expense","actual");
  return {revenue_budget:rb,revenue_actual:ra,expense_budget:eb,expense_actual:ea,profit_budget:rb-eb,profit_actual:ra-ea,
    profit_variance:(ra-ea)-(rb-eb),material_count:ls.filter(l=>l.material).length,line_count:ls.length};}
function rollup(ls,by){const m={}; ls.forEach(l=>{const k=l[by]; m[k]=m[k]||{budget:0,actual:0,net_impact:0};
  m[k].budget+=l.budget; m[k].actual+=l.actual; m[k].net_impact+=l.favorable?Math.abs(l.variance):-Math.abs(l.variance);});
  return Object.values(m);}

function collectFacts(report){
  const lines=report.lines||[], runN=report.runRateMonths||2, patterns=report.patterns||[], pvm=report.pvm||[], outlook=report.outlook||null;
  const currency=[], percent=[], count=[];
  const s=summarize(lines), rev=s.revenue_actual-s.revenue_budget, exp=s.expense_actual-s.expense_budget;
  addMoney(currency,s.revenue_budget,s.revenue_actual,rev,s.expense_budget,s.expense_actual,exp,s.profit_budget,s.profit_actual,s.profit_variance,0);
  addPct(percent, s.revenue_budget===0?null:rev/Math.abs(s.revenue_budget), s.expense_budget===0?null:exp/Math.abs(s.expense_budget),
    s.profit_budget===0?null:s.profit_variance/Math.abs(s.profit_budget));
  addCount(count,s.material_count,s.line_count,runN);
  ["department","account","month"].forEach(k=>rollup(lines,k).forEach(r=>addMoney(currency,r.budget,r.actual,r.actual-r.budget,r.net_impact)));
  lines.forEach(ln=>{addMoney(currency,ln.budget,ln.actual,ln.variance); addPct(percent,ln.variance_pct); addCount(count,ln.budget_units,ln.actual_units);});
  if(patterns.length){
    addCount(count, patterns.filter(p=>p.pattern==="run-rate").length, patterns.filter(p=>p.pattern==="timing").length);
    patterns.forEach(p=>{addCount(count,p.streak); addMoney(currency,p.streak_variance,p.last_material_variance);});
  }
  pvm.forEach(g=>{
    addMoney(currency,g.budget,g.actual,g.variance,g.price_effect,g.volume_effect,g.mix_effect);
    addCount(count,g.budget_units,g.actual_units);
    (g.products||[]).forEach(p=>{
      addMoney(currency,p.budget,p.actual,p.variance,p.price_effect,p.volume_effect,p.mix_effect,p.budget_price,p.actual_price);
      addCount(count,p.budget_units,p.actual_units);
      if(g.budget_units) addPct(percent,p.budget_units/g.budget_units);
      if(g.actual_units) addPct(percent,p.actual_units/g.actual_units);});
  });
  if(outlook){
    const o=outlook, rest=o.profit_variance-o.ytd_profit_variance;
    addMoney(currency,o.profit_budget,o.profit_outlook,o.profit_variance,o.ytd_profit_variance,rest,
      o.revenue_budget,o.revenue_outlook,o.revenue_outlook-o.revenue_budget,o.expense_budget,o.expense_outlook,o.expense_outlook-o.expense_budget);
    addPct(percent, o.profit_budget===0?null:o.profit_variance/Math.abs(o.profit_budget),
      o.revenue_budget===0?null:(o.revenue_outlook-o.revenue_budget)/Math.abs(o.revenue_budget),
      o.expense_budget===0?null:(o.expense_outlook-o.expense_budget)/Math.abs(o.expense_budget));
    addCount(count,o.trailing_months);
    (o.lines||[]).forEach(ln=>{
      addMoney(currency,ln.ytd_budget,ln.ytd_actual,ln.remaining_budget,ln.remaining_forecast,ln.fy_budget,ln.fy_outlook,ln.variance);
      addPct(percent,ln.ratio);
      if(ln.closed_months) addCount(count, Math.min(o.trailing_months, ln.closed_months));});
    (o.months||[]).forEach(m=>addMoney(currency,m.budget_profit,m.actual_profit,m.forecast_profit));
  }
  return {currency:uniq(currency), percent:uniq(percent), count:uniq(count)};
}

function tolerance(claim){
  if(claim.kind==="percent") return 0.5*Math.pow(10,-claim.decimals);
  if(claim.kind==="count") return 0;
  return 0.5*claim.scale*Math.pow(10,-claim.decimals);
}
function close(a,b,tol){return Math.abs(a-b)<=tol+1e-9;}
function signedClose(fact,claim,tol,signed){return signed?close(fact,claim,tol):close(Math.abs(fact),Math.abs(claim),tol);}
function claimMatches(claim,facts){
  if(claim.kind==="count") return facts.count.some(f=>close(f,claim.value,1e-9));
  const tol=tolerance(claim);
  if(claim.kind==="currency"){
    const display=claim.value/claim.scale, dt=tol/claim.scale;
    return facts.currency.some(f=>signedClose(f/claim.scale, display, dt, claim.signed));
  }
  const points=claim.value, ratio=claim.value/100, rt=tol/100;
  return facts.percent.some(f=>signedClose(f,points,tol,claim.signed)||signedClose(f,ratio,rt,claim.signed)||signedClose(f*100,points,tol,claim.signed));
}

function verifyGrounding(text, report){
  const facts=report&&report.currency?report:collectFacts(report||{});
  const checked=extractClaims(text).map(c=>({...c, grounded:claimMatches(c,facts)}));
  const ungrounded=checked.filter(c=>!c.grounded);
  const n=checked.length, rate=n===0?1:(n-ungrounded.length)/n;
  return {passed:ungrounded.length===0, checked_claims:checked, ungrounded_claims:ungrounded, grounding_rate:rate};
}
function formatGrounding(result){
  const n=result.checked_claims.length, bad=result.ungrounded_claims.length;
  if(result.passed) return `Grounded: ${n}/${n} numbers verified`;
  const shown=result.ungrounded_claims.slice(0,8).map(c=>c.raw).join(", ");
  return `Ungrounded: ${bad}/${n} numbers not in the facts: ${shown}`+(bad>8?` (+${bad-8} more)`:"");
}
function highlightCommentary(text, result){
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const marks=[...result.ungrounded_claims].sort((a,b)=>a.start-b.start);
  let html="", i=0;
  marks.forEach(c=>{html+=esc(text.slice(i,c.start))+`<mark class="ungrounded" title="not in the computed facts">${esc(c.raw)}</mark>`; i=c.end;});
  return html+esc(text.slice(i));
}

const api={extractClaims,collectFacts,verifyGrounding,formatGrounding,highlightCommentary};
if(typeof module!=="undefined"&&module.exports) module.exports=api; else Object.assign(root,api);
})(this);
