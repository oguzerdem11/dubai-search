const { chromium } = require('playwright');
(async () => {
  const url = process.argv[2];
  const b = await chromium.launch({ headless: true, args: ['--no-sandbox','--disable-dev-shm-usage'] });
  const p = await b.newContext({ userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36', viewport:{width:1366,height:1000} }).then(c=>c.newPage());
  await p.goto(url, { waitUntil:'domcontentloaded', timeout:45000 });
  // galeriyi tetiklemek için kaydır + bekle
  for (let y=0; y<4000; y+=600){ await p.evaluate(s=>scrollTo(0,s), y); await p.waitForTimeout(400); }
  await p.waitForTimeout(1500);
  const urls = await p.evaluate(() => {
    const set = new Set();
    document.querySelectorAll('img').forEach(i => { const s=i.currentSrc||i.src||''; if(/dubicars\.com\/images\//.test(s)) set.add(s); });
    return [...set];
  });
  // uuid bazında benzersiz, w_960x540 boyutuna normalize
  const byUuid = {};
  for (const u of urls){ const m=u.match(/([0-9a-f-]{36})\.(jpe?g|webp)/); if(m) byUuid[m[1]] = u; }
  console.log(JSON.stringify(Object.values(byUuid), null, 1));
  await b.close();
})();
