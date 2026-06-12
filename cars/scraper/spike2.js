const { chromium } = require('playwright-extra');
const stealth = require('puppeteer-extra-plugin-stealth')();
chromium.use(stealth);
const fs = require('fs');

(async () => {
  const url = process.argv[2];
  const browser = await chromium.launch({
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  const ctx = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
    viewport: { width: 1366, height: 900 },
    locale: 'en-US',
    timezoneId: 'Asia/Dubai',
  });
  const page = await ctx.newPage();
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
  } catch (e) { console.log('GOTO ERR', e.message); }

  let result = null;
  for (let i = 0; i < 9; i++) {
    await page.waitForTimeout(3000);
    const html = await page.content();
    const blocked = /_Incapsula_Resource|Pardon Our Interruption|Request unsuccessful|distil/i.test(html);
    const links = await page.$$eval('a[href*="/motors/"]', els => els.length).catch(() => 0);
    let nextLen = 0;
    try { nextLen = (await page.$eval('#__NEXT_DATA__', el => el.textContent || '')).length; } catch (e) {}
    const title = await page.title();
    result = { iter: i, t: (i + 1) * 3, status_blocked: blocked, htmlLen: html.length, title, motorsLinks: links, nextLen };
    console.log(JSON.stringify(result));
    if (!blocked && (links > 0 || nextLen > 2000)) { fs.writeFileSync('/tmp/dz_ok.html', html); console.log('>>> PASSED, html saved'); break; }
  }
  await browser.close();
})();
