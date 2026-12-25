#!/usr/bin/env node
/*
 * Weekly batch: render each Shariah-compliant company's Sarmaaya page and
 * extract fundamentals (dividend yield, EPS, P/E, price/book, 52-week range)
 * into data/fundamentals.json.
 *
 * Fundamentals change quarterly, so this runs weekly (not daily). The daily
 * Python pipeline just reads the cached JSON. Values that can't be read are
 * left null — the scorer degrades gracefully.
 *
 * Usage: node scripts/build_fundamentals.js
 */
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const UNIVERSE = path.join(ROOT, 'data', 'shariah_universe.json');
const OUT = path.join(ROOT, 'data', 'fundamentals.json');
const CONCURRENCY = 4;

function numAfter(txt, label) {
  const i = txt.indexOf(label);
  if (i < 0) return null;
  const seg = txt.slice(i + label.length, i + label.length + 30);
  const m = seg.match(/-?\d[\d,]*\.?\d*/);
  return m ? parseFloat(m[0].replace(/,/g, '')) : null;
}

function extract(txt, sym) {
  return {
    dividend_yield: numAfter(txt, 'Dividend Yield (%)'),
    eps: numAfter(txt, 'Earnings Per Share'),
    pe: numAfter(txt, 'Price To Earnings'),
    price_to_book: numAfter(txt, 'Book Value'),   // Sarmaaya labels the P/B ratio here
    high_52w: numAfter(txt, '52 Week High Price'),
    low_52w: numAfter(txt, '52 Week Low Price'),
  };
}

async function grabOne(context, sym) {
  for (let attempt = 1; attempt <= 2; attempt++) {
    const page = await context.newPage();
    try {
      await page.goto('https://sarmaaya.pk/stocks/' + sym,
        { waitUntil: 'networkidle', timeout: 60000 });
      await page.waitForTimeout(attempt === 1 ? 2000 : 4500);
      const txt = await page.evaluate(() => document.body.innerText);
      const f = extract(txt, sym);
      await page.close();
      // retry once if the key fields are missing
      if (f.pe === null && f.dividend_yield === null && attempt === 1) continue;
      return f;
    } catch (e) {
      await page.close().catch(() => {});
      if (attempt === 2) return { error: String(e.message).slice(0, 80) };
    }
  }
  return {};
}

async function worker(context, queue, results, progress) {
  while (queue.length) {
    const sym = queue.shift();
    results[sym] = await grabOne(context, sym);
    progress.done++;
    if (progress.done % 20 === 0 || progress.done === progress.total) {
      const withData = Object.values(results).filter(v => v && v.pe != null).length;
      console.log(`  [${progress.done}/${progress.total}] rendered — ${withData} with P/E`);
    }
  }
}

(async () => {
  const uni = JSON.parse(fs.readFileSync(UNIVERSE, 'utf8'));
  const compliant = Object.entries(uni.stocks)
    .filter(([, v]) => v.compliant === true)
    .map(([s]) => s)
    .sort();
  console.log(`Fetching fundamentals for ${compliant.length} Shariah-compliant companies...`);

  const browser = await chromium.launch();
  const context = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
               '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
  });
  const queue = compliant.slice();
  const results = {};
  const progress = { done: 0, total: compliant.length };
  await Promise.all(
    Array.from({ length: CONCURRENCY }, () => worker(context, queue, results, progress))
  );
  await browser.close();

  const withData = Object.values(results).filter(v => v && v.pe != null).length;
  const payload = {
    generated_utc: new Date().toISOString(),
    count: compliant.length,
    count_with_data: withData,
    stocks: results,
  };
  fs.writeFileSync(OUT, JSON.stringify(payload, null, 2));
  console.log(`\nDone. ${withData}/${compliant.length} have fundamentals. Saved -> ${OUT}`);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
