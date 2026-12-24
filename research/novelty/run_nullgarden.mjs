// node run_nullgarden.mjs PATH/nullgarden noise.csv
// Feeds nullgarden the noise data from compare.py. It fits its own classifier, so the leaky script never enters.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const [repo, csv] = process.argv.slice(2);
const at = (f) => import(pathToFileURL(`${repo}/src/${f}`).href);
const { runControls, verdict } = await at('core.mjs');
const { parseCsv } = await at('data.mjs');
const res = runControls(parseCsv(readFileSync(csv, 'utf8')), undefined, { perms: 99 });
const seen = res.results ?? res;
for (const [k, v] of Object.entries(seen)) console.log(k, JSON.stringify(v).slice(0, 260));
console.log(JSON.stringify(verdict(seen)));
