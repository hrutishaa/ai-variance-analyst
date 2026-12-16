// Excel (.xlsx) export of the variance report. Mirrors variance_analyst/excel.py (tests/test_excel.py checks
// both write identical sheets). No library: the workbook is a few XML files in an uncompressed zip.
(function(root){
const STYLE={title:1,header:2,money:3,pct:4,wrap:5,bold:6,moneyBold:7,price:8,pctBold:9,units:10};
const MIME="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

// ---- workbook layout (same as build_sheets in excel.py)
const c=(v,s)=>v===null||v===undefined?(s?{s}:null):s?{v,s}:{v};
const fu=g=>g?"F":"U", pctOf=(v,b)=>b===0?null:v/Math.abs(b);
function bar(label,budget,actual,good,bold){const m=bold?"moneyBold":"money",p=bold?"pctBold":"pct";
  return [c(label,bold?"bold":null),c(budget,m),c(actual,m),c(actual-budget,m),c(pctOf(actual-budget,budget),p),c(fu(good))];}
const hdr=hs=>hs.map(h=>c(h,"header"));
// lines carry pattern and run; meta: run_rate_months, run_rate_items, pct_threshold, abs_threshold (optional)
function buildSheets(lines,pvm,outlook,commentary,meta){
  const months=[...new Set(lines.map(l=>l.month))].sort();
  const tot=(t,k)=>lines.filter(l=>l.account_type===t).reduce((a,l)=>a+l[k],0);
  const rb=tot("revenue","budget"),ra=tot("revenue","actual"),eb=tot("expense","budget"),ea=tot("expense","actual"),pb=rb-eb,pa=ra-ea;
  const summary=[[c("Budget vs actuals variance report","title")],[c("Months"),c(months.length===1?months[0]:`${months[0]} to ${months[months.length-1]}`)]];
  if(meta.pct_threshold!=null) summary.push([c("Materiality %"),c(meta.pct_threshold,"pct")]);
  if(meta.abs_threshold!=null) summary.push([c("Materiality $"),c(meta.abs_threshold,"money")]);
  summary.push([c("Run-rate months"),c(meta.run_rate_months)],[],hdr(["","Budget","Actual","Variance","Var %","F/U"]),
    bar("Revenue",rb,ra,ra>=rb),bar("Expenses",eb,ea,ea<=eb),bar("Operating profit",pb,pa,pa>=pb,true),[],
    [c("Lines analyzed"),c(lines.length)],[c("Material variances"),c(lines.filter(l=>l.material).length)],[c("Run-rate items"),c(meta.run_rate_items)]);
  const o=outlook;
  if(o) summary.push([],hdr(["Full year","Budget","Outlook","Variance","Var %","F/U"]),
    bar("Revenue",o.revenue_budget,o.revenue_outlook,o.revenue_outlook>=o.revenue_budget),
    bar("Expenses",o.expense_budget,o.expense_outlook,o.expense_outlook<=o.expense_budget),
    bar("Operating profit",o.profit_budget,o.profit_outlook,o.profit_variance>=0,true),
    [c("Actuals through"),c(o.through)],[c("Forecast method"),c(`${o.method}, last ${o.trailing_months} months`)]);
  summary.push([],[c("The Commentary sheet has the write-up; Variances has every line.")]);
  const sheets=[{name:"Summary",widths:[30,14,14,14,10,8],freeze:0,rows:summary}];
  sheets.push({name:"Commentary",widths:[120],freeze:0,rows:[[c("Variance commentary","title")],[]].concat(commentary.split("\n").map(t=>t.trim()?[c(t,"wrap")]:[]))});
  const v=[hdr(["Month","Department","Account","Type","Budget","Actual","Variance","Var %","F/U","Material","Pattern","Months running"])];
  lines.forEach(l=>v.push([c(l.month),c(l.department),c(l.account),c(l.account_type),c(l.budget,"money"),c(l.actual,"money"),c(l.variance,"money"),
    c(l.variance_pct,"pct"),c(fu(l.favorable)),c(l.material?"yes":null),c(l.pattern||null),c(l.material&&l.run?l.run:null)]));
  sheets.push({name:"Variances",widths:[10,16,26,10,13,13,13,9,6,10,10,15],freeze:1,filter:true,rows:v});
  const ks=["budget","price_effect","volume_effect","mix_effect","actual","variance"];
  if(pvm&&pvm.length){const rows=[[c(`Revenue price / volume / mix (${pvm[0].period})`,"title")],[c("Price + volume + mix = actual - budget, for every product and group.")],
      hdr(["Group / product","Budget units","Actual units","Budget price","Actual price","Budget","Price","Volume","Mix","Actual","Variance"])];
    pvm.forEach(g=>{rows.push([c(g.department,"bold"),c(g.budget_units,"units"),c(g.actual_units,"units"),null,null].concat(ks.map(k=>c(g[k],"moneyBold"))));
      g.products.forEach(p=>rows.push([c("  "+p.account),c(p.budget_units,"units"),c(p.actual_units,"units"),c(p.budget_price,"price"),c(p.actual_price,"price")].concat(ks.map(k=>c(p[k],"money")))));});
    sheets.push({name:"Price-volume-mix",widths:[26,13,13,13,13,13,13,13,13,13,13],freeze:3,rows});}
  if(o){const om=o.open_months, span=om.length===1?om[0]:`${om[0]} to ${om[om.length-1]}`;
    const rows=[[c(`Full-year outlook: ${o.method} method, actuals through ${o.through}`,"title")],
      [c(`Open months ${span}. Outlook = YTD actuals + forecast for the open months, based on the last ${o.trailing_months} closed months.`)],
      hdr(["Department","Account","Type","YTD budget","YTD actual","Remaining budget","Remaining forecast","FY budget","FY outlook","Variance","F/U","Basis","Trend ratio"])];
    o.lines.forEach(l=>rows.push([c(l.department),c(l.account),c(l.account_type)].concat(["ytd_budget","ytd_actual","remaining_budget","remaining_forecast","fy_budget","fy_outlook","variance"].map(k=>c(l[k],"money")),
      [c(fu(l.favorable)),c(l.basis),c(l.ratio,"pct")])));
    rows.push([c("Operating profit","bold"),null,null,null,null,null,null,c(o.profit_budget,"moneyBold"),c(o.profit_outlook,"moneyBold"),c(o.profit_variance,"moneyBold"),c(fu(o.profit_variance>=0))]);
    rows.push([],hdr(["Month","Budget profit","Actual profit","Forecast profit"]));
    o.months.forEach(m=>rows.push([c(m.month),c(m.budget_profit,"money"),c(m.actual_profit,"money"),c(m.forecast_profit,"money")]));
    sheets.push({name:"Full-year outlook",widths:[16,24,10,13,13,16,18,13,13,13,6,10,12],freeze:3,rows});}
  return sheets;
}

// ---- SpreadsheetML writer (same XML as excel.py)
const col=i=>{let s="";i+=1;while(i){const r=(i-1)%26;s=String.fromCharCode(65+r)+s;i=Math.floor((i-1)/26);}return s;};
const xesc=s=>String(s).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g,"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
function num(x){ if(!Number.isFinite(x)) throw new Error(`cannot write ${x} to a cell`); return String(x===0?0:x); }
function cell(ref,c){ if(!c) return ""; const s=c.s?` s="${STYLE[c.s]}"`:"";
  if(!("v" in c)) return s?`<c r="${ref}"${s}/>`:"";
  return typeof c.v==="string"?`<c r="${ref}"${s} t="inlineStr"><is><t xml:space="preserve">${xesc(c.v)}</t></is></c>`:`<c r="${ref}"${s}><v>${num(c.v)}</v></c>`;}
const XML='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', NS="http://schemas.openxmlformats.org/", REL=NS+"officeDocument/2006/relationships/";
function sheetXml(sh){const rows=sh.rows, ncol=Math.max(1,...rows.map(r=>r.length)), f=sh.freeze||0;
  const pane=f?`<pane ySplit="${f}" topLeftCell="A${f+1}" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft"/>`:"";
  let out=XML+`<worksheet xmlns="${NS}spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0">${pane}</sheetView></sheetViews>`+
    "<cols>"+sh.widths.map((w,i)=>`<col min="${i+1}" max="${i+1}" width="${w}" customWidth="1"/>`).join("")+"</cols><sheetData>";
  rows.forEach((r,i)=>{const cs=r.map((c,j)=>cell(col(j)+(i+1),c)).join(""); out+=cs?`<row r="${i+1}">${cs}</row>`:`<row r="${i+1}"/>`;});
  out+="</sheetData>"; if(sh.filter) out+=`<autoFilter ref="A1:${col(ncol-1)}${rows.length}"/>`;
  return out+"</worksheet>";}
const STYLES_XML=XML+`<styleSheet xmlns="${NS}spreadsheetml/2006/main">`+
  '<numFmts count="3"><numFmt numFmtId="164" formatCode="&quot;$&quot;#,##0;[Red]-&quot;$&quot;#,##0"/>'+
  '<numFmt numFmtId="165" formatCode="0.0%"/><numFmt numFmtId="166" formatCode="&quot;$&quot;#,##0.00"/></numFmts>'+
  '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font>'+
  '<font><b/><sz val="14"/><name val="Calibri"/></font></fonts>'+
  '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'+
  '<fill><patternFill patternType="solid"><fgColor rgb="FFDDE5F5"/><bgColor indexed="64"/></patternFill></fill></fills>'+
  '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'+
  '<border><left/><right/><top/><bottom style="thin"><color auto="1"/></bottom><diagonal/></border></borders>'+
  '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'+
  '<cellXfs count="11"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'+
  '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'+
  '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'+
  '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'+
  '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'+
  '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'+
  '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'+
  '<xf numFmtId="164" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'+
  '<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'+
  '<xf numFmtId="165" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'+
  '<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'+
  '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
function xlsxParts(sheets){const n=sheets.length, idx=[...Array(n).keys()], SML="application/vnd.openxmlformats-officedocument.spreadsheetml.";
  const ct=XML+`<Types xmlns="${NS}package/2006/content-types">`+
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+
    `<Override PartName="/xl/workbook.xml" ContentType="${SML}sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="${SML}styles+xml"/>`+
    idx.map(i=>`<Override PartName="/xl/worksheets/sheet${i+1}.xml" ContentType="${SML}worksheet+xml"/>`).join("")+"</Types>";
  const rels=XML+`<Relationships xmlns="${NS}package/2006/relationships"><Relationship Id="rId1" Type="${REL}officeDocument" Target="xl/workbook.xml"/></Relationships>`;
  const names=sheets.map((s,i)=>`<sheet name="${xesc(s.name).replace(/"/g,"&quot;")}" sheetId="${i+1}" r:id="rId${i+1}"/>`).join("");
  const defined=sheets.map((s,i)=>s.filter?`<definedName name="_xlnm._FilterDatabase" localSheetId="${i}" hidden="1">&apos;${xesc(s.name)}&apos;!$A$1:$${col(Math.max(...s.rows.map(r=>r.length))-1)}$${s.rows.length}</definedName>`:"").join("");
  const wb=XML+`<workbook xmlns="${NS}spreadsheetml/2006/main" xmlns:r="${REL.slice(0,-1)}"><sheets>${names}</sheets>`+(defined?`<definedNames>${defined}</definedNames>`:"")+"</workbook>";
  const wbRels=XML+`<Relationships xmlns="${NS}package/2006/relationships">`+idx.map(i=>`<Relationship Id="rId${i+1}" Type="${REL}worksheet" Target="worksheets/sheet${i+1}.xml"/>`).join("")+
    `<Relationship Id="rId${n+1}" Type="${REL}styles" Target="styles.xml"/></Relationships>`;
  return [["[Content_Types].xml",ct],["_rels/.rels",rels],["xl/workbook.xml",wb],["xl/_rels/workbook.xml.rels",wbRels],["xl/styles.xml",STYLES_XML]]
    .concat(sheets.map((s,i)=>[`xl/worksheets/sheet${i+1}.xml`,sheetXml(s)]));}

// ---- minimal zip (stored, no compression) with CRC-32
const CRC=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xEDB88320^(c>>>1):c>>>1;t[n]=c>>>0;}return t;})();
const crc32=b=>{let c=0xFFFFFFFF;for(let i=0;i<b.length;i++)c=CRC[(c^b[i])&255]^(c>>>8);return (c^0xFFFFFFFF)>>>0;};
function zip(files){const enc=new TextEncoder(), chunks=[], central=[]; let off=0;
  const u16=(a,v)=>a.push(v&255,(v>>>8)&255), u32=(a,v)=>a.push(v&255,(v>>>8)&255,(v>>>16)&255,(v>>>24)&255);
  const DOS_DATE=(1<<5)|1; // 1980-01-01, fixed like excel.py so the same input gives the same file
  files.forEach(([name,text])=>{const nb=enc.encode(name), data=enc.encode(text), crc=crc32(data), h=[];
    u32(h,0x04034b50);u16(h,20);u16(h,0x0800);u16(h,0);u16(h,0);u16(h,DOS_DATE);u32(h,crc);u32(h,data.length);u32(h,data.length);u16(h,nb.length);u16(h,0);
    const cd=[];u32(cd,0x02014b50);u16(cd,20);u16(cd,20);u16(cd,0x0800);u16(cd,0);u16(cd,0);u16(cd,DOS_DATE);u32(cd,crc);u32(cd,data.length);u32(cd,data.length);
    u16(cd,nb.length);u16(cd,0);u16(cd,0);u16(cd,0);u16(cd,0);u32(cd,0);u32(cd,off);
    chunks.push(Uint8Array.from(h),nb,data); central.push(Uint8Array.from(cd),nb); off+=h.length+nb.length+data.length;});
  const cdSize=central.reduce((a,b)=>a+b.length,0), end=[];
  u32(end,0x06054b50);u16(end,0);u16(end,0);u16(end,files.length);u16(end,files.length);u32(end,cdSize);u32(end,off);u16(end,0);
  const all=chunks.concat(central,[Uint8Array.from(end)]), out=new Uint8Array(all.reduce((a,b)=>a+b.length,0)); let p=0;
  all.forEach(b=>{out.set(b,p);p+=b.length;}); return out;}
const xlsxBytes=sheets=>zip(xlsxParts(sheets));

const api={buildSheets,xlsxParts,xlsxBytes,MIME};
if(typeof module!=="undefined"&&module.exports) module.exports=api; else Object.assign(root,api);
})(typeof window!=="undefined"?window:this);
