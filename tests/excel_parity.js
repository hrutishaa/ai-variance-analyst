// node tests/excel_parity.js input.json out.xlsx  -> builds the workbook with docs/xlsx.js (used by test_excel.py)
const {buildSheets,xlsxBytes}=require("../docs/xlsx.js");
const d=JSON.parse(require("fs").readFileSync(process.argv[2],"utf8"));
const sheets=buildSheets(d.lines,d.pvm,d.outlook,d.commentary,d.meta);
require("fs").writeFileSync(process.argv[3],xlsxBytes(sheets));
console.log(JSON.stringify(sheets));
