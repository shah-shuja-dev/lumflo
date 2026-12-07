const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  for (const theme of ['dark', 'light']) {
    const p = await b.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
    await p.goto('file://' + path.join(__dirname, 'index.html'));
    await p.evaluate(t => document.documentElement.setAttribute('data-theme', t), theme);
    await p.waitForSelector('body[data-ready]');
    await p.waitForTimeout(400);
    await p.screenshot({ path: path.join(__dirname, `lumflo-editor-${theme}.png`) });
    await p.close();
  }
  await b.close();
})();
