// Operating-profit waterfall. Mirrors variance_analyst/waterfall.py (CI checks parity).
(function(root){
const THEMES={
  light:{bg:"#ffffff",ink:"#172033",mut:"#536079",line:"#dce2ec",budget:"#748198",actual:"#3568d4",increase:"#1f9d6b",decrease:"#d95353"},
  dark:{bg:"#131a2e",ink:"#e7ecf7",mut:"#93a0bd",line:"#24304d",budget:"#93a0bd",actual:"#5b8cff",increase:"#2ecc8f",decrease:"#ff6b6b"}
};
const GROUP_NAMES={line:"line item",department:"department",account:"account"};
const charsOf=s=>Array.from(String(s));
function cmpText(a,b){
  const x=charsOf(a),y=charsOf(b),n=Math.min(x.length,y.length);
  for(let i=0;i<n;i++){const p=x[i].codePointAt(0),q=y[i].codePointAt(0);if(p!==q)return p<q?-1:1;}
  return x.length===y.length?0:x.length<y.length?-1:1;
}
function cmpKey(a,b){for(let i=0;i<a.length;i++){const c=cmpText(a[i],b[i]);if(c)return c;}return 0;}

function buildWaterfall(lines,by="line",top=6,month=null){
  if(!["line","department","account"].includes(by)) throw new Error("waterfall grouping must be one of line, department, account");
  if(top!==null&&(!Number.isInteger(top)||top<1)) throw new Error("waterfall top must be a positive integer or None");
  let ls=Array.from(lines);
  if(month!==null){ls=ls.filter(l=>l.month===month);if(!ls.length)throw new Error("no closed actuals for month "+JSON.stringify(month));}
  if(!ls.length) throw new Error("no closed months: fill in actuals for at least one month");
  let budget=0,actual=0;
  const groups=new Map();
  for(const l of ls){
    const sign=l.account_type==="revenue"?1:-1;
    budget+=sign*l.budget; actual+=sign*l.actual;
    const impact=sign*(l.actual-l.budget);
    let key,label,detail="";
    if(by==="department"){key=[l.department];label=l.department;}
    else if(by==="account"){key=[l.account,l.account_type];label=l.account;}
    else{key=[l.department,l.account,l.account_type];label=l.account;detail=l.department;}
    const id=JSON.stringify(key);
    if(!groups.has(id)) groups.set(id,{key,label,detail,value:0});
    groups.get(id).value+=impact;
  }
  if(by!=="department"){
    const counts=new Map();
    for(const g of groups.values()){const p=JSON.stringify([g.label,g.detail]);counts.set(p,(counts.get(p)||0)+1);}
    for(const g of groups.values()){
      if(counts.get(JSON.stringify([g.label,g.detail]))>1){
        const kind=g.key[g.key.length-1];g.detail=g.detail?g.detail+" · "+kind:kind;
      }
    }
  }
  const items=[...groups.values()].filter(g=>Math.abs(g.value)>=1e-9);
  const ranked=[...items].sort((a,b)=>Math.abs(b.value)-Math.abs(a.value)||cmpKey(a.key,b.key));
  let shown=ranked,rest=[];
  if(top!==null&&ranked.length>top+1){shown=ranked.slice(0,top);rest=ranked.slice(top);}
  shown=shown.filter(g=>g.value>0).concat(shown.filter(g=>g.value<0));
  const steps=[{label:"Budget profit",detail:"",kind:"budget",value:budget,start:0,end:budget,count:1}];
  let running=budget;
  const add=(label,detail,kind,value,count)=>{const start=running;running+=value;steps.push({label,detail,kind,value,start,end:running,count});};
  for(const g of shown) add(g.label,g.detail,g.value>0?"increase":"decrease",g.value,1);
  if(rest.length){let other=0;for(const g of rest)other+=g.value;add("Other items",rest.length+" smaller items","other",other,rest.length);}
  steps.push({label:"Actual profit",detail:"",kind:"actual",value:actual,start:0,end:actual,count:1});
  let positive=0,negative=0;
  for(const g of items){if(g.value>0)positive+=g.value;else negative+=g.value;}
  const months=[...new Set(ls.map(l=>l.month))].sort(cmpText);
  return {by,period:months.length===1?months[0]:months[0]+" to "+months[months.length-1],
    profit_budget:budget,profit_actual:actual,profit_variance:actual-budget,
    favorable_total:positive,unfavorable_total:negative,steps};
}

const rnd=x=>Math.floor(x+0.5);
function fixed1(x){const n=rnd(x*10);return Math.floor(n/10)+"."+(n%10);}
function fixed2(x){const n=rnd(x*100);return Math.floor(n/100)+"."+String(n%100).padStart(2,"0");}
function formatMoney(x){
  const a=Math.abs(x);
  if(rnd(a)===0)return "$0";
  let body;
  if(a>=999950000000)body="$"+fixed1(a/1e12)+"T";
  else if(a>=999950000)body="$"+fixed1(a/1e9)+"B";
  else if(a>=999950)body="$"+fixed2(a/1e6)+"M";
  else if(a>=999.5)body="$"+fixed1(a/1000)+"K";
  else body="$"+rnd(a);
  return (x<0?"-":"")+body;
}
const signed=x=>{const s=formatMoney(x);return rnd(Math.abs(x))!==0&&x>0?"+"+s:s;};
const name=s=>(s.kind==="increase"||s.kind==="decrease")&&s.detail?s.detail+" / "+s.label:s.label;
const value=s=>s.kind==="budget"||s.kind==="actual"?formatMoney(s.value):signed(s.value);

function formatWaterfall(w){
  const out=["Operating profit waterfall ("+w.period+", by "+GROUP_NAMES[w.by]+"):"];
  for(const s of w.steps){
    let nm=name(s);if(s.kind==="other")nm+=" ("+s.detail+")";
    out.push("- "+nm+": "+value(s)+" (running profit "+formatMoney(s.end)+")");
  }
  out.push("Favorable drivers "+signed(w.favorable_total)+"; unfavorable drivers "+signed(w.unfavorable_total)+"; net "+signed(w.profit_variance)+".");
  return out.join("\n");
}
function xml(s){
  return charsOf(s).filter(ch=>{const c=ch.codePointAt(0);return c===9||c===10||c===13||(c>=32&&c<=0xD7FF)||(c>=0xE000&&c<=0xFFFD)||(c>=0x10000&&c<=0x10FFFF);})
    .map(ch=>["\t","\n","\r"].includes(ch)?" ":ch).join("")
    .replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}
function n(x){const v=rnd(Math.abs(x)*10);return (x<0&&v?"-":"")+Math.floor(v/10)+"."+(v%10);}
function short(s,limit){const a=charsOf(s);return a.length<=limit?s:a.slice(0,Math.max(1,limit-1)).join("")+"…";}
const len=s=>charsOf(s).length;
function wrap(s,limit,maxLines=3){
  let lines=[],cur="";
  for(const word of s.split(" ")){
    if(!word)continue;
    if(!cur)cur=word;
    else if(len(cur)+1+len(word)<=limit)cur+=" "+word;
    else{lines.push(cur);cur=word;}
  }
  if(cur)lines.push(cur);
  if(!lines.length)return [""];
  if(lines.length>maxLines)lines=lines.slice(0,maxLines-1).concat([lines.slice(maxLines-1).join(" ")]);
  return lines.map(l=>short(l,limit));
}
function scale(w,zoom){
  const steps=w.steps;
  const values=[steps[0].end,...steps.slice(1,-1).map(s=>s.end),steps[steps.length-1].end];
  if(!zoom)values.push(0);
  let lo=Math.min(...values),hi=Math.max(...values);
  if(hi-lo<1e-9){
    const spread=hi!==0?Math.abs(hi)*0.1:1;
    lo-=lo<0?spread:0;hi+=spread;
    if(lo>0&&!zoom)lo=0;
  }
  const raw=(hi-lo)/5,power=Math.pow(10,Math.floor(Math.log10(raw))),frac=raw/power;
  const tick=power*(frac<=1?1:frac<=2?2:frac<=2.5?2.5:frac<=5?5:10);
  let lower=Math.floor(lo/tick)*tick,upper=Math.ceil(hi/tick)*tick;
  if(zoom){
    if(lo>0&&lower>=lo)lower-=tick;
    if(hi<0&&upper<=hi)upper+=tick;
  }
  if(upper-hi<(upper-lower)*0.08)upper+=tick;
  if(lower===upper)upper+=tick;
  return [lower,upper,tick];
}

function waterfallSVG(w,zoom=true,theme="light"){
  if(!Object.prototype.hasOwnProperty.call(THEMES,theme))throw new Error("theme must be one of light, dark");
  const c=THEMES[theme],steps=w.steps;
  const width=Math.max(1000,110+steps.length*110),height=512;
  const left=90,right=width-24,top=112,bottom=386;
  const [lower,upper,tick]=scale(w,zoom);
  const clamp=v=>Math.min(upper,Math.max(lower,v));
  const y=v=>bottom-(clamp(v)-lower)/(upper-lower)*(bottom-top);
  const slot=(right-left)/steps.length,bar=Math.min(76,slot*0.62);
  const chars=Math.max(10,Math.min(22,Math.floor(slot/7.2)));
  const subtitle=w.period+" · by "+GROUP_NAMES[w.by]+" · net change "+signed(w.profit_variance);
  const axisNote=lower<=0&&upper>=0?"Axis includes zero":lower>0?"Axis starts at "+formatMoney(lower):"Axis ends at "+formatMoney(upper);
  const out=[
    '<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+' '+height+'" role="img" aria-labelledby="wf-title wf-desc" font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
    '<title id="wf-title">Operating profit waterfall</title>',
    '<desc id="wf-desc">'+xml(formatWaterfall(w))+'</desc>',
    '<rect x="0" y="0" width="'+width+'" height="'+height+'" rx="8" fill="'+c.bg+'"/>',
    '<text x="24" y="32" font-size="21" font-weight="700" fill="'+c.ink+'">Operating profit: budget to actual</text>',
    '<text x="24" y="55" font-size="13" fill="'+c.mut+'">'+xml(subtitle)+'</text>'
  ];
  let lx=24;
  for(const [kind,label] of [["budget","Budget"],["increase","Favorable"],["decrease","Unfavorable"],["actual","Actual"]]){
    out.push('<rect x="'+lx+'" y="70" width="11" height="11" rx="2" fill="'+c[kind]+'"/>');
    out.push('<text x="'+(lx+17)+'" y="80" font-size="12" fill="'+c.mut+'">'+label+'</text>');
    lx+=100;
  }
  out.push('<text x="'+right+'" y="80" text-anchor="end" font-size="12" fill="'+c.mut+'">'+xml(axisNote)+'</text>');
  const count=rnd((upper-lower)/tick);
  for(let i=0;i<=count;i++){
    const v=lower+i*tick,yy=n(y(v));
    const color=Math.abs(v)<tick*1e-6?c.mut:c.line;
    out.push('<line x1="'+left+'" y1="'+yy+'" x2="'+right+'" y2="'+yy+'" stroke="'+color+'" stroke-width="1"/>');
    out.push('<text x="'+(left-10)+'" y="'+n(y(v)+4)+'" text-anchor="end" font-size="11" fill="'+c.mut+'">'+formatMoney(v)+'</text>');
  }
  steps.forEach((s,i)=>{
    const cx=left+slot*(i+0.5),x=cx-bar/2,kind=s.kind;
    const color=["budget","actual","increase","decrease"].includes(kind)?c[kind]:s.value>0?c.increase:s.value<0?c.decrease:c.mut;
    const y1=y(s.start),y2=y(s.end),upperY=Math.min(y1,y2),h=Math.abs(y2-y1);
    const tip=kind==="other"?"Other items ("+s.detail+"): "+value(s)+"; running profit "+formatMoney(s.end):
      name(s)+": "+value(s)+"; running profit "+formatMoney(s.end);
    out.push("<g><title>"+xml(tip)+"</title>");
    out.push('<rect x="'+n(x)+'" y="'+n(upperY)+'" width="'+n(bar)+'" height="'+n(h)+'" rx="2" fill="'+color+'"'+(kind==="other"?' fill-opacity="0.65"':'')+'/>');
    const labelSize=steps.length>8?11:12;
    out.push('<text x="'+n(cx)+'" y="'+n(Math.max(96,upperY-7))+'" text-anchor="middle" font-size="'+labelSize+'" font-weight="600" fill="'+c.ink+'">'+value(s)+'</text></g>');
    if(i<steps.length-1){
      const nxt=left+slot*(i+1.5)-bar/2,cy=n(y(s.end));
      out.push('<line x1="'+n(x+bar)+'" y1="'+cy+'" x2="'+n(nxt)+'" y2="'+cy+'" stroke="'+c.mut+'" stroke-width="1" stroke-dasharray="3 3"/>');
    }
    const wrapped=wrap(s.label,chars);
    wrapped.forEach((text,j)=>out.push('<text x="'+n(cx)+'" y="'+(bottom+22+j*15)+'" text-anchor="middle" font-size="12" fill="'+c.ink+'">'+xml(text)+'</text>'));
    if(s.detail)out.push('<text x="'+n(cx)+'" y="'+(bottom+22+wrapped.length*15)+'" text-anchor="middle" font-size="11" fill="'+c.mut+'">'+xml(short(s.detail,chars+2))+'</text>');
  });
  out.push('<text x="24" y="492" font-size="12" fill="'+c.mut+'">Favorable '+signed(w.favorable_total)+' · Unfavorable '+signed(w.unfavorable_total)+' · Closed months only; all lines included regardless of materiality.</text>');
  out.push("</svg>");
  return out.join("\n")+"\n";
}

const api={buildWaterfall,waterfallSVG,formatWaterfall};
if(typeof module!=="undefined"&&module.exports){module.exports=api;return;}
Object.assign(root,api);

// Page controls. Kept separate from app.js so the rest of the report renders as before.
let currentLines=[],currentWaterfall=null,currentZoom=true;
const el=id=>document.getElementById(id);
function fillOptions(select,options,fallback){
  const prev=select.value;
  select.replaceChildren(...options.map(([v,label])=>{const o=document.createElement("option");o.value=v;o.textContent=label;return o;}));
  select.value=options.some(([v])=>v===prev)?prev:fallback;
}
function renderWaterfall(lines){
  currentLines=lines;
  const card=el("wfCard");
  card.hidden=!lines.length;
  if(!lines.length){currentWaterfall=null;el("wfChart").replaceChildren();return;}
  const months=[...new Set(lines.map(l=>l.month))].sort(cmpText);
  fillOptions(el("wfMonth"),[["","All closed months"],...months.map(m=>[m,m])],"");
  const top=el("wfTop").value,month=el("wfMonth").value;
  currentZoom=el("wfAxis").value==="detail";
  currentWaterfall=buildWaterfall(lines,el("wfBy").value,top==="all"?null:Number(top),month||null);
  const w=currentWaterfall;
  el("wfChart").innerHTML=waterfallSVG(w,currentZoom,"dark");
  const svg=el("wfChart").querySelector("svg");
  svg.style.minWidth=Math.max(720,w.steps.length*88)+"px";
  el("wfSummary").textContent="Favorable drivers added "+formatMoney(w.favorable_total)+" and unfavorable drivers took away "+
    formatMoney(Math.abs(w.unfavorable_total))+". Net change: "+signed(w.profit_variance)+".";
  const body=el("wfTbl").querySelector("tbody");
  body.replaceChildren(...w.steps.map(s=>{
    const tr=document.createElement("tr");
    if(s.kind==="budget"||s.kind==="actual")tr.className="grp";
    const label=name(s)+(s.kind==="other"?" ("+s.detail+")":"");
    [label,value(s),formatMoney(s.end)].forEach((text,i)=>{
      const td=document.createElement("td");td.textContent=text;
      if(i>0)td.className="num";
      if(i===1&&s.kind!=="budget"&&s.kind!=="actual"&&s.value!==0)td.classList.add(s.value>0?"good":"bad");
      tr.appendChild(td);
    });
    return tr;
  }));
}
root.renderWaterfall=renderWaterfall;
document.addEventListener("DOMContentLoaded",()=>{
  ["wfBy","wfTop","wfMonth","wfAxis"].forEach(id=>el(id).addEventListener("change",()=>renderWaterfall(currentLines)));
  el("wfDownload").addEventListener("click",()=>{
    if(!currentWaterfall)return;
    const blob=new Blob([waterfallSVG(currentWaterfall,currentZoom,"light")],{type:"image/svg+xml;charset=utf-8"});
    const a=document.createElement("a");a.href=URL.createObjectURL(blob);
    const period=currentWaterfall.period.replace(/[^A-Za-z0-9-]+/g,"_");
    a.download="profit-waterfall_"+period+"_"+currentWaterfall.by+".svg";
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  });
});
})(this);
