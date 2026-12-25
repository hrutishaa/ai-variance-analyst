// node tests/grounding_parity.js report.json  -> prints docs/grounding.js verification as JSON
const {extractClaims,collectFacts,verifyGrounding}=require("../docs/grounding.js");
const report=JSON.parse(require("fs").readFileSync(process.argv[2],"utf8"));
const facts=collectFacts(report);
const result=verifyGrounding(report.text, facts);
console.log(JSON.stringify({facts, claims:extractClaims(report.text), result}));
