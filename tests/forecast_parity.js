// node tests/forecast_parity.js rows.json  -> prints docs/forecast.js outlooks as JSON (used by test_forecast.py)
const {forecastFullYear}=require("../docs/forecast.js");
const rows=JSON.parse(require("fs").readFileSync(process.argv[2],"utf8"));
console.log(JSON.stringify({trend:forecastFullYear(rows,"trend",3),runrate:forecastFullYear(rows,"run-rate",3),trend1:forecastFullYear(rows,"trend",1)}));
