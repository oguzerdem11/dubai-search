const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const url = process.argv[2];
  const browser = await chromium.launch({
    headless: true,
    args: ['--no-sandbox', '--disable-blink-features=AutomationControlled', '--disable-dev-shm-usage'],
  });
  const ctx = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
    viewport: { width: 1366, height: 900 },
    locale: 'en-US',
    timezoneId: 'Asia/Dubai',
  });
  await ctx.addInitScript(() => {
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3] });
  });
  const page = await ctx.newPage();
  let status = null;
  try {
    const resp = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
    status = resp && resp.status();
  } catch (e) { console.log('GOTO ERR', e.message); }
  await page.waitForTimeout(7000);
  const title = await page.title();
  const html = await page.content();
  const blocked = /Incapsula|Pardon Our Interruption|Request unsuccessful|_Incapsula_Resource|distil/i.test(html);
  let nextLen = 0;
  try { nextLen = (await page.$eval('#__NEXT_DATA__', el => el.textContent || '')).length; } catch (e) {}
  const linkCounts = {};
  for (const sel of ['a[href*="/motors/used-cars/"]', 'a[href*="/motors/"]', '[data-testid*="listing"]', 'article']) {
    linkCounts[sel] = await page.$$eval(sel, els => els.length).catch(() => 0);
  }
  fs.writeFileSync('/tmp/dz_rendered.html', html);
  console.log(JSON.stringify({ status, title, blocked, htmlLen: html.length, nextLen, linkCounts }, null, 2));
  await browser.close();
})();
