// node tests/waterfall_parity.js data.json -> mirrors each requested waterfall in the browser code
const fs=require("fs"),vm=require("vm"),path=require("path");
const {buildWaterfall,waterfallSVG,formatWaterfall}=require("../docs/waterfall.js");
const cases=JSON.parse(fs.readFileSync(process.argv[2],"utf8"));
// Use the demo's own loader as well, so CSV -> chart is checked end to end.
function browserLines(csv){
  const context={window:{},document:{getElementById(){return {};},querySelectorAll(){return [];},addEventListener(){}},
    fetch(){return new Promise(()=>{});},console};
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(__dirname,"../docs/app.js"),"utf8")+
    "\nthis.__load=t=>compute(load(t),0.10,5000);",context);
  return context.__load(csv);
}
console.log(JSON.stringify(cases.map(c=>{
  const lines=c.csv!==undefined?browserLines(c.csv):c.lines;
  const w=buildWaterfall(lines,c.by,c.top,c.month);
  return {waterfall:w,text:formatWaterfall(w),svg:waterfallSVG(w,c.zoom,c.theme)};
})));
