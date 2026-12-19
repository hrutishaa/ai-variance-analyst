// node tests/pptx_parity.js input.json out.pptx  -> builds the deck with docs/pptx.js (used by test_pptx.py)
const {buildSlides,pptxBytes}=require("../docs/pptx.js");
const d=JSON.parse(require("fs").readFileSync(process.argv[2],"utf8"));
const slides=buildSlides(d.lines,d.pvm,d.outlook,d.commentary,d.meta);
require("fs").writeFileSync(process.argv[3],pptxBytes(slides));
console.log(JSON.stringify(slides));
