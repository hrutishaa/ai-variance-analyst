// Rolling forecast / full-year outlook. Mirrors variance_analyst/forecast.py (tests/forecast_parity.js checks parity).
// Rows need: month, department, account, account_type, budget, actual (null = open month, not closed yet).
(function(root){
const METHODS=["trend","run-rate"];
function forecastFullYear(rows,method="trend",trailing=3){
  if(!METHODS.includes(method)) throw new Error(`method must be one of trend, run-rate, got ${method}`);
  if(!(trailing>=1)) throw new Error("trailing_months must be at least 1");
  const closed=[...new Set(rows.filter(r=>r.actual!==null).map(r=>r.month))].sort(), opened=[...new Set(rows.filter(r=>r.actual===null).map(r=>r.month))].sort();
  if(!closed.length) throw new Error("no closed months: fill in actuals for at least one month");
  if(!opened.length) throw new Error("no open months: add budget rows with a blank actual for the months to forecast");
  const through=closed[closed.length-1], early=opened.filter(m=>m<=through);
  if(early.length) throw new Error(`blank actual in ${early[0]}, but ${through} is closed; open months must come after the latest closed month`);
  const items=new Map();
  rows.forEach(r=>{const k=r.department+"\u0000"+r.account; if(!items.has(k)) items.set(k,{department:r.department,account:r.account,account_type:r.account_type,months:new Map()});
    const ms=items.get(k).months; if(!ms.has(r.month)) ms.set(r.month,[0,null]); const c=ms.get(r.month);
    c[0]+=r.budget; if(r.actual!==null) c[1]=(c[1]||0)+r.actual;});
  const lines=[], fcByMonth=new Map(), sum=a=>a.reduce((t,x)=>t+x,0);
  items.forEach(it=>{const ms=it.months, sign=it.account_type==="revenue"?1:-1;
    const c=[...ms.keys()].filter(m=>ms.get(m)[1]!==null).sort(), o=[...ms.keys()].filter(m=>ms.get(m)[1]===null).sort();
    const trail=c.slice(-trailing), tb=sum(trail.map(m=>ms.get(m)[0])), ta=sum(trail.map(m=>ms.get(m)[1]));
    let basis, ratio=null, fc;
    if(!trail.length){basis="budget"; fc=o.map(m=>ms.get(m)[0]);}
    else if(method==="trend"&&tb!==0){basis="trend"; ratio=ta/tb; fc=o.map(m=>ms.get(m)[0]*ratio);}
    else {basis="run-rate"; fc=o.map(()=>ta/trail.length);}
    o.forEach((m,i)=>fcByMonth.set(m,(fcByMonth.get(m)||0)+sign*fc[i]));
    const yb=sum(c.map(m=>ms.get(m)[0])), ya=sum(c.map(m=>ms.get(m)[1])), rb=sum(o.map(m=>ms.get(m)[0])), rf=sum(fc);
    const fb=yb+rb, fo=ya+rf, v=fo-fb;
    lines.push({department:it.department,account:it.account,account_type:it.account_type,closed_months:c.length,open_months:o.length,
      ytd_budget:yb,ytd_actual:ya,remaining_budget:rb,remaining_forecast:rf,fy_budget:fb,fy_outlook:fo,variance:v,
      favorable:it.account_type==="revenue"?v>=0:v<=0,basis,ratio});});
  lines.sort((a,b)=>Math.abs(b.variance)-Math.abs(a.variance)||(a.department<b.department?-1:a.department>b.department?1:0)||(a.account<b.account?-1:a.account>b.account?1:0));
  const sg=r=>r.account_type==="revenue"?1:-1;
  const months=[...new Set(closed.concat(opened))].sort().map(m=>{const isOpen=opened.includes(m), rs=rows.filter(r=>r.month===m);
    return {month:m,budget_profit:rs.reduce((t,r)=>t+sg(r)*r.budget,0),
      actual_profit:isOpen?null:rs.filter(r=>r.actual!==null).reduce((t,r)=>t+sg(r)*r.actual,0),
      forecast_profit:isOpen?(fcByMonth.get(m)||0):null};});
  const tot=(t,k)=>lines.filter(l=>l.account_type===t).reduce((a,l)=>a+l[k],0);
  const rb=tot("revenue","fy_budget"), ro=tot("revenue","fy_outlook"), eb=tot("expense","fy_budget"), eo=tot("expense","fy_outlook");
  const ytd=lines.reduce((a,l)=>a+(l.account_type==="revenue"?1:-1)*(l.ytd_actual-l.ytd_budget),0);
  return {method,trailing_months:trailing,through,open_months:opened,lines,months,revenue_budget:rb,revenue_outlook:ro,
    expense_budget:eb,expense_outlook:eo,profit_budget:rb-eb,profit_outlook:ro-eo,profit_variance:(ro-eo)-(rb-eb),ytd_profit_variance:ytd};}
const hasOpenMonths=rows=>rows.some(r=>r.actual===null);
const api={forecastFullYear,hasOpenMonths};
if(typeof module!=="undefined"&&module.exports) module.exports=api; else Object.assign(root,api);
})(this);
