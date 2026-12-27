// Screenshots opening-chart.html, dot-chart.html and end-card.html at 1920x1080. How to run it: README.md here.
//   node cards.cjs <out folder>
const path = require('path');
const { pathToFileURL } = require('url');
const { chromium } = require('playwright-core');

(async () => {
  const out = path.resolve(process.argv[2]);
  const browser = await chromium.launch({
    executablePath: process.env.SCREENPLAY_CHROME,
    args: ['--allow-file-access-from-files'], // the pages load the app's fonts from disk
  });
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  for (const name of ['opening-chart', 'dot-chart', 'end-card']) {
    await page.goto(pathToFileURL(path.join(__dirname, `${name}.html`)).href);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(out, `${name}.png`) });
  }
  await browser.close();
})();
