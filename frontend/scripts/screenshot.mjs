// Screenshots of the journal page: crisis + stress examples, then one live check-in.
import {chromium} from 'playwright';
import {join} from 'node:path';
const exe = join(process.env.LOCALAPPDATA ?? '', 'ms-playwright', 'chromium-1234', 'chrome-win64', 'chrome.exe');
const b = await chromium.launch({executablePath: exe});
const p = await b.newPage({viewport: {width: 1440, height: 900}});
const errs = [];
p.on('pageerror', e => errs.push(e.message));
const url = 'http://127.0.0.1:5173/';
for (const [q, name] of [['', 'journal'], ['?example=stress', 'journal-stress']]) {
  await p.goto(url + q, {waitUntil: 'networkidle'});
  await p.waitForTimeout(800);
  await p.screenshot({path: `design-demos/${name}.png`});
  await p.screenshot({path: `design-demos/${name}-full.png`, fullPage: true});
}
if (process.env.LIVE !== "1") { console.log(errs.length ? errs : "no page errors"); await b.close(); process.exit(0); }
// Live check-in through the page (adds one real entry to the design-demo history).
await p.goto(url + '?example=stress', {waitUntil: 'networkidle'});
await p.getByRole('textbox').first().fill('Exams start next week and I keep putting off revision. I feel tense and I sleep badly.');
const t0 = Date.now();
await p.keyboard.press('Control+Enter');
await p.waitForResponse(r => r.url().includes('/api/analyze'), {timeout: 120000});
await p.waitForTimeout(1500);
console.log('live check-in took', ((Date.now() - t0) / 1000).toFixed(1), 's');
const body = await p.textContent('body');
const hist = await (await fetch('http://127.0.0.1:8010/history/design-demo')).json(); const last = hist.entries.at(-1); console.log('API excerpt:', JSON.stringify(last.excerpt)); console.log('excerpt shown in journal:', body.includes('Exams start next week'));
await p.screenshot({path: 'design-demos/journal-live-full.png', fullPage: true});
console.log(errs.length ? errs : 'no page errors');
await b.close();
