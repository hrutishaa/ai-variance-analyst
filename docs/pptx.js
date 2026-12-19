// PowerPoint (.pptx) MBR deck. Mirrors variance_analyst/pptx.py (tests/test_pptx.py checks
// both write identical slide XML). No library: the deck is a few XML files in an uncompressed zip.
(function(root){
const MIME="application/vnd.openxmlformats-officedocument.presentationml.presentation";
const SW=12192000, SH=6858000, TOP_N=10, PVM_ROWS=12, DRIVER_N=5;
const NAVY="0E1C36", INK="1C2430", MUTED="5E6A7A", LINE="D8DEE8", PAPER="F4F7FB", WHITE="FFFFFF";
const GOOD="0E7A45", BAD="B42318", GOOD_BG="E7F6EE", BAD_BG="FDECEC", GOLD="C4A35A", BAND="E8EEF6";
const emu=inches=>Math.round(inches*914400);
const roundAway=x=>x>=0?Math.floor(x+0.5):-Math.floor(-x+0.5);
function commas(n){let s=String(Math.abs(n)), out=[]; while(s){out.push(s.slice(-3)); s=s.slice(0,-3);} return (n<0?"-":"")+out.reverse().join(",");}
function fmtMoney(x){const n=roundAway(x); return n===0?"$0":(n<0?"-":"")+"$"+commas(Math.abs(n)).replace(/^-/,"");}
function fmtSigned(x){const n=roundAway(x); if(n===0) return "$0"; return (n>0?"+":"-")+"$"+commas(Math.abs(n)).replace(/^-/,"");}
function fmtPct(p){if(p===null||p===undefined) return "n/a"; const t=roundAway(p*1000); if(t===0) return "0.0%"; const a=Math.abs(t); return (t>0?"+":"-")+(Math.floor(a/10))+"."+(a%10)+"%";}
function fmtRatio(p){if(p===null||p===undefined) return "n/a"; const t=roundAway(p*1000), a=Math.abs(t); return (t<0?"-":"")+Math.floor(a/10)+"."+(a%10)+"%";}
const pctOf=(v,b)=>b===0?null:v/Math.abs(b), fu=g=>g?"F":"U";
const period=ms=>ms.length===1?ms[0]:`${ms[0]} to ${ms[ms.length-1]}`;

const box=(x,y,w,h,text,o)=>{o=o||{}; return {t:"box",x,y,w,h,text:text||"",fill:o.fill||null,color:o.color||INK,sz:o.sz||1400,b:!!o.bold,align:o.align||"l",anchor:o.anchor||"t",name:o.name||"Text"};};
const cell=(text,o)=>{o=o||{}; return {text,fill:o.fill||WHITE,color:o.color||INK,b:!!o.bold,align:o.align||"l",sz:o.sz||1100};};
const table=(x,y,w,h,cols,rows,name)=>({t:"table",x,y,w,h,cols,rows,name});
function header(title,per,page,pages){return [
  box(0,0,SW,emu(0.92),"",{fill:NAVY,name:"Header"}),
  box(0,emu(0.92),SW,emu(0.06),"",{fill:GOLD,name:"Accent"}),
  box(emu(0.45),emu(0.10),emu(8.2),emu(0.28),"MONTHLY BUSINESS REVIEW",{color:GOLD,sz:1100,bold:true,anchor:"ctr",name:"Kicker"}),
  box(emu(0.45),emu(0.38),emu(8.6),emu(0.46),title,{color:WHITE,sz:2400,bold:true,anchor:"ctr",name:"Title"}),
  box(emu(8.6),emu(0.28),emu(4.25),emu(0.42),per,{color:WHITE,sz:1400,align:"r",anchor:"ctr",name:"Period"}),
  box(emu(0.45),emu(7.12),emu(9.5),emu(0.28),"AI Variance Analyst  ·  budget vs actuals",{color:MUTED,sz:1000,anchor:"ctr",name:"Footer"}),
  box(emu(10.2),emu(7.12),emu(2.65),emu(0.28),`${page}  /  ${pages}`,{color:MUTED,sz:1000,align:"r",anchor:"ctr",name:"Page"})];}
function hdrCells(labels,aligns){aligns=aligns||labels.map((_,i)=>i?"r":"l");
  return labels.map((h,i)=>cell(h,{fill:NAVY,color:WHITE,bold:true,align:aligns[i],sz:1100}));}
function kpiRow(label,budget,actual,good,bold){const v=actual-budget, fill=bold?BAND:WHITE, tone=good?GOOD:BAD;
  return [cell(label,{fill,bold,sz:1200}),cell(fmtMoney(budget),{fill,bold,align:"r",sz:1200}),cell(fmtMoney(actual),{fill,bold,align:"r",sz:1200}),
    cell(fmtSigned(v),{fill,color:tone,bold:true,align:"r",sz:1200}),cell(fmtPct(pctOf(v,budget)),{fill,color:tone,bold,align:"r",sz:1200}),
    cell(fu(good),{fill:good?GOOD_BG:BAD_BG,color:tone,bold:true,align:"ctr",sz:1200})];}

function slideSummary(lines,meta,per,page,pages){
  const tot=(t,k)=>lines.filter(l=>l.account_type===t).reduce((a,l)=>a+l[k],0);
  const rb=tot("revenue","budget"), ra=tot("revenue","actual"), eb=tot("expense","budget"), ea=tot("expense","actual");
  const pb=rb-eb, pa=ra-ea, revVar=ra-rb, expVar=ea-eb, mat=lines.filter(l=>l.material).length;
  const shapes=header("Executive Summary & Profit Bridge",per,page,pages);
  const bits=[`Period covered: ${per}`];
  if(meta.pct_threshold!=null&&meta.abs_threshold!=null) bits.push(`Materiality: ${fmtRatio(meta.pct_threshold)} and ${fmtMoney(meta.abs_threshold)}`);
  else if(meta.pct_threshold!=null) bits.push(`Materiality: ${fmtRatio(meta.pct_threshold)}`);
  else if(meta.abs_threshold!=null) bits.push(`Materiality: ${fmtMoney(meta.abs_threshold)}`);
  bits.push(`Run-rate: ${meta.run_rate_months}+ months`);
  shapes.push(box(emu(0.45),emu(1.12),emu(12.4),emu(0.32),bits.join("   ·   "),{color:MUTED,sz:1200,anchor:"ctr",name:"Meta"}));
  const cols=[emu(2.5),emu(1.9),emu(1.9),emu(2.0),emu(1.7),emu(1.15)], tw=cols.reduce((a,b)=>a+b,0);
  shapes.push(table(emu(0.45),emu(1.52),tw,emu(1.72),cols,[
    hdrCells(["","Budget","Actual","Variance $","Variance %","F/U"],["l","r","r","r","r","ctr"]),
    kpiRow("Revenue",rb,ra,ra>=rb), kpiRow("Expenses",eb,ea,ea<=eb), kpiRow("Operating profit",pb,pa,pa>=pb,true)],"KPI"));
  shapes.push(box(emu(0.45),emu(3.40),emu(12.4),emu(0.32),"Operating profit bridge",{color:NAVY,sz:1400,bold:true,name:"BridgeLabel"}));
  const steps=[
    ["Budget operating profit",fmtMoney(pb),"Starting point",NAVY,NAVY,PAPER],
    ["Revenue variance",fmtSigned(revVar),revVar>=0?"Favorable":"Unfavorable",revVar>=0?GOOD:BAD,revVar>=0?GOOD:BAD,revVar>=0?GOOD_BG:BAD_BG],
    ["Expense variance",fmtSigned(expVar),expVar<=0?"Favorable":"Unfavorable",expVar<=0?GOOD:BAD,expVar<=0?GOOD:BAD,expVar<=0?GOOD_BG:BAD_BG],
    ["Actual operating profit",fmtMoney(pa),pa>=pb?"Favorable":"Unfavorable",NAVY,WHITE,NAVY]];
  const gap=emu(0.22), cardW=emu(2.95), cardH=emu(1.28), x0=emu(0.45), y0=emu(3.78);
  steps.forEach((st,i)=>{const [label,value,note,accent,valueColor,fill]=st, x=x0+i*(cardW+gap);
    shapes.push(box(x,y0,cardW,cardH,"",{fill,name:"Bridge"+i}));
    shapes.push(box(x,y0,emu(0.08),cardH,"",{fill:accent,name:"BridgeBar"+i}));
    shapes.push(box(x+emu(0.18),y0+emu(0.10),cardW-emu(0.28),emu(0.32),label,{color:fill===NAVY?GOLD:MUTED,sz:1100,bold:true,name:"BridgeL"+i}));
    shapes.push(box(x+emu(0.18),y0+emu(0.42),cardW-emu(0.28),emu(0.42),value,{color:fill===NAVY?WHITE:valueColor,sz:2000,bold:true,name:"BridgeV"+i}));
    shapes.push(box(x+emu(0.18),y0+emu(0.88),cardW-emu(0.28),emu(0.28),note,{color:fill===NAVY?BAND:MUTED,sz:1100,name:"BridgeN"+i}));});
  shapes.push(box(emu(0.45),emu(5.18),emu(12.4),emu(0.28),"Budget operating profit + revenue variance − expense variance = actual operating profit.",{color:MUTED,sz:1100,name:"BridgeNote"}));
  const takes=[
    `Operating profit ${fmtMoney(pa)} vs budget ${fmtMoney(pb)}, a ${pa>=pb?"favorable":"unfavorable"} variance of ${fmtMoney(Math.abs(pa-pb))}.`,
    `Revenue ${fmtMoney(ra)} (${fmtSigned(revVar)} vs plan, ${ra>=rb?"favorable":"unfavorable"}); expenses ${fmtMoney(ea)} (${fmtSigned(expVar)} vs plan, ${ea<=eb?"favorable":"unfavorable"}).`,
    `${mat} of ${lines.length} lines are material; ${meta.run_rate_items} run-rate item${meta.run_rate_items!==1?"s":""} to re-forecast.`];
  shapes.push(box(emu(0.45),emu(5.52),emu(12.4),emu(0.30),"Headline takeaways",{color:NAVY,sz:1400,bold:true,name:"TakeLabel"}));
  takes.forEach((t,i)=>shapes.push(box(emu(0.45),emu(5.86)+i*emu(0.36),emu(12.4),emu(0.34),"•  "+t,{color:INK,sz:1300,name:"Take"+i})));
  return {title:"Executive Summary & Profit Bridge",shapes};
}
const pattern=l=>l.pattern==="run-rate"?`run-rate ×${l.run}`:(l.pattern||"");
function slideVariances(lines,meta,per,page,pages){
  const shapes=header("Top Material Variances",per,page,pages);
  const material=lines.filter(l=>l.material).sort((a,b)=>Math.abs(b.variance)-Math.abs(a.variance)||(a.month<b.month?-1:a.month>b.month?1:0)||(a.department<b.department?-1:a.department>b.department?1:0)||(a.account<b.account?-1:a.account>b.account?1:0));
  const shown=material.slice(0,TOP_N), rr=meta.run_rate_items;
  shapes.push(box(emu(0.45),emu(1.12),emu(12.4),emu(0.36),`${material.length} material variance${material.length!==1?"s":""}   ·   ${rr} run-rate item${rr!==1?"s":""}   ·   ranked by absolute variance`,{color:NAVY,sz:1400,bold:true,anchor:"ctr",name:"Callout"}));
  if(!shown.length){shapes.push(box(emu(0.45),emu(2.4),emu(12.4),emu(0.6),"No material variances at the current thresholds.",{color:INK,sz:1800,name:"Empty"}));
    return {title:"Top Material Variances",shapes};}
  const cols=[emu(1.15),emu(3.55),emu(1.45),emu(1.45),emu(1.55),emu(1.25),emu(0.6),emu(1.45)];
  const rows=[hdrCells(["Month","Line item / department","Budget","Actual","Variance $","Variance %","F/U","Pattern"],["l","l","r","r","r","r","ctr","l"])];
  shown.forEach((l,i)=>{const fill=i%2?PAPER:WHITE, tone=l.favorable?GOOD:BAD;
    rows.push([cell(l.month,{fill,sz:1100}),cell(`${l.department}  ·  ${l.account}`,{fill,sz:1100}),
      cell(fmtMoney(l.budget),{fill,align:"r",sz:1100}),cell(fmtMoney(l.actual),{fill,align:"r",sz:1100}),
      cell(fmtSigned(l.variance),{fill,color:tone,bold:true,align:"r",sz:1100}),cell(fmtPct(l.variance_pct),{fill,color:tone,align:"r",sz:1100}),
      cell(fu(l.favorable),{fill:l.favorable?GOOD_BG:BAD_BG,color:tone,bold:true,align:"ctr",sz:1100}),cell(pattern(l),{fill,sz:1100})]);});
  const rh=emu(0.36);
  shapes.push(table(emu(0.45),emu(1.58),cols.reduce((a,b)=>a+b,0),rh*rows.length,cols,rows,"Variances"));
  const note=material.length>shown.length?`Showing the top ${shown.length} of ${material.length} material variances.`:`All ${material.length} material variance${material.length!==1?"s":""} are shown.`;
  shapes.push(box(emu(0.45),emu(6.72),emu(12.4),emu(0.28),note,{color:MUTED,sz:1100,name:"VarNote"}));
  return {title:"Top Material Variances",shapes};
}
function slidePvm(pvm,per,page,pages){
  const shapes=header("Price / Volume / Mix Bridge",pvm[0].period||per,page,pages);
  const sum=k=>pvm.reduce((a,g)=>a+g[k],0), price=sum("price_effect"), volume=sum("volume_effect"), mix=sum("mix_effect"), total=sum("variance");
  shapes.push(box(emu(0.45),emu(1.12),emu(12.4),emu(0.32),"Price + volume + mix = total revenue variance, for every product and group.",{color:MUTED,sz:1200,name:"PvmNote"}));
  const cards=[["Price",price],["Volume",volume],["Mix",mix],["Total revenue variance",total]], gap=emu(0.22), cardW=emu(2.95);
  cards.forEach(([label,value],i)=>{const x=emu(0.45)+i*(cardW+gap), good=value>=0, fill=i===3?NAVY:(good?GOOD_BG:BAD_BG);
    shapes.push(box(x,emu(1.52),cardW,emu(1.05),"",{fill,name:"PvmCard"+i}));
    shapes.push(box(x+emu(0.16),emu(1.58),cardW-emu(0.28),emu(0.30),label,{color:i===3?GOLD:MUTED,sz:1200,bold:true,name:"PvmL"+i}));
    shapes.push(box(x+emu(0.16),emu(1.90),cardW-emu(0.28),emu(0.48),fmtSigned(value),{color:i===3?WHITE:(good?GOOD:BAD),sz:2000,bold:true,name:"PvmV"+i}));});
  const cols=[emu(3.3),emu(1.5),emu(1.5),emu(1.5),emu(1.5),emu(1.5),emu(1.55)];
  const rows=[hdrCells(["Group / product","Budget","Price","Volume","Mix","Actual","Variance"],["l","r","r","r","r","r","r"])];
  const body=[]; pvm.forEach(g=>{body.push(["group",g]); g.products.forEach(p=>body.push(["product",p]));});
  const clipped=body.slice(0,PVM_ROWS);
  clipped.forEach(([kind,item])=>{const group=kind==="group", fill=group?BAND:WHITE, name=group?item.department:"    "+item.account, tone=item.variance>=0?GOOD:BAD;
    rows.push([cell(name,{fill,bold:group,sz:1100}),cell(fmtMoney(item.budget),{fill,bold:group,align:"r",sz:1100}),
      cell(fmtSigned(item.price_effect),{fill,bold:group,align:"r",sz:1100}),cell(fmtSigned(item.volume_effect),{fill,bold:group,align:"r",sz:1100}),
      cell(fmtSigned(item.mix_effect),{fill,bold:group,align:"r",sz:1100}),cell(fmtMoney(item.actual),{fill,bold:group,align:"r",sz:1100}),
      cell(fmtSigned(item.variance),{fill,color:tone,bold:true,align:"r",sz:1100})]);});
  shapes.push(table(emu(0.45),emu(2.74),cols.reduce((a,b)=>a+b,0),emu(0.32)*rows.length,cols,rows,"PVM"));
  if(body.length>clipped.length) shapes.push(box(emu(0.45),emu(6.72),emu(12.4),emu(0.28),`Showing ${clipped.length} of ${body.length} group and product rows.`,{color:MUTED,sz:1100,name:"PvmClip"}));
  return {title:"Price / Volume / Mix Bridge",shapes};
}
function outlookRow(label,budget,outlook,good,bold){const v=outlook-budget, fill=bold?BAND:WHITE, tone=good?GOOD:BAD;
  return [cell(label,{fill,bold,sz:1200}),cell(fmtMoney(budget),{fill,bold,align:"r",sz:1200}),cell(fmtMoney(outlook),{fill,bold,align:"r",sz:1200}),
    cell(fmtSigned(v),{fill,color:tone,bold:true,align:"r",sz:1200}),cell(fmtPct(pctOf(v,budget)),{fill,color:tone,align:"r",sz:1200}),
    cell(fu(good),{fill:good?GOOD_BG:BAD_BG,color:tone,bold:true,align:"ctr",sz:1200})];}
function basis(l,trailing){const n=Math.min(trailing,l.closed_months);
  if(l.basis==="trend"&&l.ratio!=null) return `trend ${fmtRatio(l.ratio)}, last ${n} mo`;
  if(l.basis==="budget") return "no actuals yet, at budget";
  return `run-rate, last ${n} mo`;}
function slideOutlook(o,per,page,pages){
  const shapes=header("Full-Year Outlook",per,page,pages), om=o.open_months, span=om.length===1?om[0]:`${om[0]} to ${om[om.length-1]}`;
  shapes.push(box(emu(0.45),emu(1.12),emu(12.4),emu(0.34),`${o.method} method  ·  trailing ${o.trailing_months} months  ·  actuals through ${o.through}  ·  forecast ${span}`,{color:MUTED,sz:1300,anchor:"ctr",name:"Method"}));
  const cols=[emu(2.5),emu(1.9),emu(1.9),emu(2.0),emu(1.7),emu(1.15)];
  shapes.push(table(emu(0.45),emu(1.54),cols.reduce((a,b)=>a+b,0),emu(1.72),cols,[
    hdrCells(["Full year","Budget","Outlook","Variance $","Variance %","F/U"],["l","r","r","r","r","ctr"]),
    outlookRow("Revenue",o.revenue_budget,o.revenue_outlook,o.revenue_outlook>=o.revenue_budget),
    outlookRow("Expenses",o.expense_budget,o.expense_outlook,o.expense_outlook<=o.expense_budget),
    outlookRow("Operating profit",o.profit_budget,o.profit_outlook,o.profit_variance>=0,true)],"OutlookKPI"));
  const rest=o.profit_variance-o.ytd_profit_variance;
  shapes.push(box(emu(0.45),emu(3.38),emu(12.4),emu(0.56),`Operating profit outlook ${fmtMoney(o.profit_outlook)} vs full-year budget ${fmtMoney(o.profit_budget)} (${fmtSigned(o.profit_variance)}): ${fmtSigned(o.ytd_profit_variance)} already in YTD actuals, ${fmtSigned(rest)} from the open months.`,{color:INK,sz:1300,name:"OutlookCallout"}));
  shapes.push(box(emu(0.45),emu(4.02),emu(12.4),emu(0.30),"Top outlook variance drivers",{color:NAVY,sz:1400,bold:true,name:"DriverLabel"}));
  const drivers=o.lines.filter(l=>roundAway(l.variance)!==0).slice(0,DRIVER_N);
  if(!drivers.length) shapes.push(box(emu(0.45),emu(4.40),emu(12.4),emu(0.40),"No line item has a full-year outlook variance.",{color:INK,sz:1400,name:"NoDrivers"}));
  else {const dcols=[emu(4.3),emu(1.6),emu(1.6),emu(1.7),emu(0.7),emu(2.45)];
    const drows=[hdrCells(["Line item","FY budget","FY outlook","Variance $","F/U","Basis"],["l","r","r","r","ctr","l"])];
    drivers.forEach((l,i)=>{const fill=i%2?PAPER:WHITE, tone=l.favorable?GOOD:BAD;
      drows.push([cell(`${l.department}  ·  ${l.account}`,{fill,sz:1100}),cell(fmtMoney(l.fy_budget),{fill,align:"r",sz:1100}),
        cell(fmtMoney(l.fy_outlook),{fill,align:"r",sz:1100}),cell(fmtSigned(l.variance),{fill,color:tone,bold:true,align:"r",sz:1100}),
        cell(fu(l.favorable),{fill:l.favorable?GOOD_BG:BAD_BG,color:tone,bold:true,align:"ctr",sz:1100}),cell(basis(l,o.trailing_months),{fill,sz:1100})]);});
    shapes.push(table(emu(0.45),emu(4.38),dcols.reduce((a,b)=>a+b,0),emu(0.34)*drows.length,dcols,drows,"Drivers"));}
  return {title:"Full-Year Outlook",shapes};
}
function slidePath(o,per,page,pages){
  const shapes=header("Monthly Operating Profit",per,page,pages);
  shapes.push(box(emu(0.45),emu(1.12),emu(12.4),emu(0.32),"Closed months show actual profit; open months show the forecast.",{color:MUTED,sz:1200,name:"PathNote"}));
  const cols=[emu(2.2),emu(2.4),emu(2.4),emu(2.4),emu(2.4)];
  const rows=[hdrCells(["Month","Budget profit","Actual profit","Forecast profit","Status"],["l","r","r","r","l"])];
  o.months.forEach((m,i)=>{const fill=i%2?PAPER:WHITE, opened=m.actual_profit===null||m.actual_profit===undefined;
    rows.push([cell(m.month,{fill,sz:1100}),cell(fmtMoney(m.budget_profit),{fill,align:"r",sz:1100}),
      cell(opened?"—":fmtMoney(m.actual_profit),{fill,align:"r",sz:1100}),
      cell(opened?fmtMoney(m.forecast_profit):"—",{fill,align:"r",sz:1100}),
      cell(opened?"Forecast":"Actual",{fill,color:MUTED,sz:1100})]);});
  const top=emu(1.52), bottom=emu(6.95), rh=Math.min(emu(0.34), Math.floor((bottom-top)/Math.max(rows.length,1)));
  shapes.push(table(emu(0.45),top,cols.reduce((a,b)=>a+b,0),rh*rows.length,cols,rows,"Path"));
  return {title:"Monthly Operating Profit",shapes};
}
function buildSlides(lines,pvm,outlook,commentary,meta){
  const months=[...new Set(lines.map(l=>l.month))].sort(), per=period(months);
  const kinds=["summary","variances"]; if(pvm&&pvm.length) kinds.push("pvm"); if(outlook) kinds.push("outlook","path");
  return kinds.map((kind,i)=>{const page=i+1, pages=kinds.length;
    if(kind==="summary") return slideSummary(lines,meta,per,page,pages);
    if(kind==="variances") return slideVariances(lines,meta,per,page,pages);
    if(kind==="pvm") return slidePvm(pvm,per,page,pages);
    if(kind==="outlook") return slideOutlook(outlook,per,page,pages);
    return slidePath(outlook,per,page,pages);});
}

// ---- PresentationML writer (same XML as pptx.py)
const xesc=s=>String(s).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const XML='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const NSA="http://schemas.openxmlformats.org/drawingml/2006/main", NSR="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const NSP="http://schemas.openxmlformats.org/presentationml/2006/main", NSREL="http://schemas.openxmlformats.org/package/2006/relationships";
function runs(text,sz,bold,color,align){const b=bold?' b="1"':"", algn=align&&align!=="l"?` algn="${align}"`:"";
  return String(text).split("\n").map(line=>{const run=line?`<a:r><a:rPr lang="en-US" sz="${sz}"${b} dirty="0"><a:solidFill><a:srgbClr val="${color}"/></a:solidFill><a:latin typeface="Calibri"/></a:rPr><a:t xml:space="preserve">${xesc(line)}</a:t></a:r>`:"";
    return algn?`<a:p><a:pPr${algn}/>${run}</a:p>`:`<a:p>${run}</a:p>`;}).join("")||"<a:p/>";}
function shapeXml(sid,sh){const fill=sh.fill?`<a:solidFill><a:srgbClr val="${sh.fill}"/></a:solidFill>`:"<a:noFill/>";
  return `<p:sp><p:nvSpPr><p:cNvPr id="${sid}" name="${xesc(sh.name)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>`+
    `<p:spPr><a:xfrm><a:off x="${sh.x}" y="${sh.y}"/><a:ext cx="${sh.w}" cy="${sh.h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>${fill}<a:ln><a:noFill/></a:ln></p:spPr>`+
    `<p:txBody><a:bodyPr wrap="square" lIns="45720" tIns="22860" rIns="45720" bIns="22860" anchor="${sh.anchor}"/><a:lstStyle/>${runs(sh.text,sh.sz,sh.b,sh.color,sh.align)}</p:txBody></p:sp>`;}
function tcXml(c){const borders=["lnL","lnR","lnT","lnB"].map(e=>`<a:${e} w="6350" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:srgbClr val="${LINE}"/></a:solidFill><a:prstDash val="solid"/></a:${e}>`).join("");
  return `<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>${runs(c.text,c.sz,c.b,c.color,c.align)}</a:txBody><a:tcPr marL="72000" marR="72000" marT="36000" marB="36000" anchor="ctr">${borders}<a:solidFill><a:srgbClr val="${c.fill}"/></a:solidFill></a:tcPr></a:tc>`;}
function tableXml(sid,sh){const rh=sh.rows.length?Math.floor(sh.h/sh.rows.length):sh.h;
  const grid=sh.cols.map(w=>`<a:gridCol w="${w}"/>`).join("");
  const body=sh.rows.map(row=>`<a:tr h="${rh}">`+row.map(tcXml).join("")+"</a:tr>").join("");
  return `<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="${sid}" name="${xesc(sh.name)}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>`+
    `<p:xfrm><a:off x="${sh.x}" y="${sh.y}"/><a:ext cx="${sh.w}" cy="${sh.h}"/></p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">`+
    `<a:tbl><a:tblPr/><a:tblGrid>${grid}</a:tblGrid>${body}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>`;}
function slideXml(slide){let sid=2, body="";
  slide.shapes.forEach(sh=>{body+=sh.t==="table"?tableXml(sid,sh):shapeXml(sid,sh); sid++;});
  return XML+`<p:sld xmlns:a="${NSA}" xmlns:r="${NSR}" xmlns:p="${NSP}"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="${WHITE}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>`+
    `<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>`+
    body+"</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>";}

const THEME_XML=XML+`<a:theme xmlns:a="${NSA}" name="Variance Analyst"><a:themeElements><a:clrScheme name="Office">`+
  '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'+
  '<a:dk2><a:srgbClr val="1F497D"/></a:dk2><a:lt2><a:srgbClr val="EEECE1"/></a:lt2>'+
  '<a:accent1><a:srgbClr val="1B3A5F"/></a:accent1><a:accent2><a:srgbClr val="0E7A45"/></a:accent2>'+
  '<a:accent3><a:srgbClr val="B42318"/></a:accent3><a:accent4><a:srgbClr val="C4A35A"/></a:accent4>'+
  '<a:accent5><a:srgbClr val="4BACC6"/></a:accent5><a:accent6><a:srgbClr val="F79646"/></a:accent6>'+
  '<a:hlink><a:srgbClr val="0000FF"/></a:hlink><a:folHlink><a:srgbClr val="800080"/></a:folHlink></a:clrScheme>'+
  '<a:fontScheme name="Office"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'+
  '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'+
  '<a:fmtScheme name="Office"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'+
  '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln><a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln><a:ln w="38100"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln></a:lnStyleLst>'+
  '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'+
  '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>';
const MASTER_XML=XML+`<p:sldMaster xmlns:a="${NSA}" xmlns:r="${NSR}" xmlns:p="${NSP}"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>`;
const LAYOUT_XML=XML+`<p:sldLayout xmlns:a="${NSA}" xmlns:r="${NSR}" xmlns:p="${NSP}" type="blank" preserve="1"><p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>`;
const PRES_PROPS=XML+`<p:presentationPr xmlns:a="${NSA}" xmlns:r="${NSR}" xmlns:p="${NSP}"/>`;
const VIEW_PROPS=XML+`<p:viewPr xmlns:a="${NSA}" xmlns:r="${NSR}" xmlns:p="${NSP}"/>`;
const TABLE_STYLES=XML+`<a:tblStyleLst xmlns:a="${NSA}" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>`;
const rels=pairs=>XML+`<Relationships xmlns="${NSREL}">`+pairs.map(([i,kind,target])=>`<Relationship Id="${i}" Type="${NSR}/${kind}" Target="${target}"/>`).join("")+"</Relationships>";

function pptxParts(slides){const n=slides.length;
  const overrides=[["/ppt/presentation.xml","presentationml.presentation.main+xml"],["/ppt/slideMasters/slideMaster1.xml","presentationml.slideMaster+xml"],
    ["/ppt/slideLayouts/slideLayout1.xml","presentationml.slideLayout+xml"],["/ppt/theme/theme1.xml","theme+xml"],
    ["/ppt/presProps.xml","presentationml.presProps+xml"],["/ppt/viewProps.xml","presentationml.viewProps+xml"],["/ppt/tableStyles.xml","presentationml.tableStyles+xml"]];
  let ct=XML+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>';
  overrides.forEach(([part,kind])=>{ct+=`<Override PartName="${part}" ContentType="application/vnd.openxmlformats-officedocument.${kind}"/>`;});
  for(let i=0;i<n;i++) ct+=`<Override PartName="/ppt/slides/slide${i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>`;
  ct+="</Types>";
  let sldIds=""; for(let i=0;i<n;i++) sldIds+=`<p:sldId id="${256+i}" r:id="rId${6+i}"/>`;
  const presentation=XML+`<p:presentation xmlns:a="${NSA}" xmlns:r="${NSR}" xmlns:p="${NSP}"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>${sldIds}</p:sldIdLst><p:sldSz cx="${SW}" cy="${SH}" type="screen16x9"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>`;
  const presRels=[["rId1","slideMaster","slideMasters/slideMaster1.xml"],["rId2","presProps","presProps.xml"],["rId3","viewProps","viewProps.xml"],["rId4","theme","theme/theme1.xml"],["rId5","tableStyles","tableStyles.xml"]];
  for(let i=0;i<n;i++) presRels.push([`rId${6+i}`,"slide",`slides/slide${i+1}.xml`]);
  const parts=[["[Content_Types].xml",ct],["_rels/.rels",XML+`<Relationships xmlns="${NSREL}"><Relationship Id="rId1" Type="${NSR}/officeDocument" Target="ppt/presentation.xml"/></Relationships>`],
    ["ppt/presentation.xml",presentation],["ppt/_rels/presentation.xml.rels",rels(presRels)],
    ["ppt/slideMasters/slideMaster1.xml",MASTER_XML],["ppt/slideMasters/_rels/slideMaster1.xml.rels",rels([["rId1","slideLayout","../slideLayouts/slideLayout1.xml"],["rId2","theme","../theme/theme1.xml"]])],
    ["ppt/slideLayouts/slideLayout1.xml",LAYOUT_XML],["ppt/slideLayouts/_rels/slideLayout1.xml.rels",rels([["rId1","slideMaster","../slideMasters/slideMaster1.xml"]])],
    ["ppt/theme/theme1.xml",THEME_XML],["ppt/presProps.xml",PRES_PROPS],["ppt/viewProps.xml",VIEW_PROPS],["ppt/tableStyles.xml",TABLE_STYLES]];
  slides.forEach((s,i)=>{parts.push([`ppt/slides/slide${i+1}.xml`,slideXml(s)]);
    parts.push([`ppt/slides/_rels/slide${i+1}.xml.rels`,rels([["rId1","slideLayout","../slideLayouts/slideLayout1.xml"]])]);});
  return parts;}

// ---- minimal zip (stored, no compression) with CRC-32, same writer as xlsx.js
const CRC=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xEDB88320^(c>>>1):c>>>1;t[n]=c>>>0;}return t;})();
const crc32=b=>{let c=0xFFFFFFFF;for(let i=0;i<b.length;i++)c=CRC[(c^b[i])&255]^(c>>>8);return (c^0xFFFFFFFF)>>>0;};
function zip(files){const enc=new TextEncoder(), chunks=[], central=[]; let off=0;
  const u16=(a,v)=>a.push(v&255,(v>>>8)&255), u32=(a,v)=>a.push(v&255,(v>>>8)&255,(v>>>16)&255,(v>>>24)&255);
  const DOS_DATE=(1<<5)|1;
  files.forEach(([name,text])=>{const nb=enc.encode(name), data=enc.encode(text), crc=crc32(data), h=[];
    u32(h,0x04034b50);u16(h,20);u16(h,0x0800);u16(h,0);u16(h,0);u16(h,DOS_DATE);u32(h,crc);u32(h,data.length);u32(h,data.length);u16(h,nb.length);u16(h,0);
    const cd=[];u32(cd,0x02014b50);u16(cd,20);u16(cd,20);u16(cd,0x0800);u16(cd,0);u16(cd,0);u16(cd,DOS_DATE);u32(cd,crc);u32(cd,data.length);u32(cd,data.length);
    u16(cd,nb.length);u16(cd,0);u16(cd,0);u16(cd,0);u16(cd,0);u32(cd,0);u32(cd,off);
    chunks.push(Uint8Array.from(h),nb,data); central.push(Uint8Array.from(cd),nb); off+=h.length+nb.length+data.length;});
  const cdSize=central.reduce((a,b)=>a+b.length,0), end=[];
  u32(end,0x06054b50);u16(end,0);u16(end,0);u16(end,files.length);u16(end,files.length);u32(end,cdSize);u32(end,off);u16(end,0);
  const all=chunks.concat(central,[Uint8Array.from(end)]), out=new Uint8Array(all.reduce((a,b)=>a+b.length,0)); let p=0;
  all.forEach(b=>{out.set(b,p);p+=b.length;}); return out;}
const pptxBytes=slides=>zip(pptxParts(slides));

const api={buildSlides,pptxParts,pptxBytes,MIME};
// Browser: do not overwrite xlsx.js's MIME. The download button reads PPTX_MIME.
if(typeof module!=="undefined"&&module.exports) module.exports=api;
else Object.assign(root,{buildSlides,pptxParts,pptxBytes,PPTX_MIME:MIME});
})(typeof window!=="undefined"?window:this);
