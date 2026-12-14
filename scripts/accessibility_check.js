// Automated accessibility scan of the dashboard with axe-core (WCAG 2.0, 2.1 and 2.2, levels A and AA, plus axe best practices).
// Runs light and dark themes, desktop (1200px) and narrow (320px) widths, with every card and section opened.
// Usage: node accessibility_check.js <dashboard.html> <chrome path>
// Needs: npm i puppeteer-core@22 axe-core@4.10
const puppeteer = require('puppeteer-core');
const axe = require('axe-core');
const path = require('path');
(async () => {
  const [file, chrome] = process.argv.slice(2);
  const browser = await puppeteer.launch({ executablePath: chrome, args: ['--no-sandbox'] });
  let total = 0;
  for (const theme of ['light', 'dark']) for (const width of [1200, 320]) {
    const page = await browser.newPage();
    await page.setViewport({ width, height: 900 });
    await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: theme }]);
    await page.goto('file://' + path.resolve(file), { waitUntil: 'load' });
    await page.evaluate(() => {
      document.querySelectorAll('.more').forEach(b => b.click());
      document.querySelectorAll('details').forEach(d => d.open = true);
    });
    await page.addScriptTag({ content: axe.source });
    const r = await page.evaluate(() => axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] } }));
    total += r.violations.length;
    console.log(`${theme} theme, ${width}px: ${r.passes.length} rules passed, ${r.violations.length} violations, ${r.incomplete.length} need a human check`);
    for (const v of r.violations) console.log(`  VIOLATION ${v.id} (${v.impact}): ${v.help} [${v.nodes.length} elements] e.g. ${v.nodes[0].target.join(' ')}`);
    for (const v of r.incomplete) console.log(`  CHECK ${v.id}: ${v.help} [${v.nodes.length} elements]`);
    await page.close();
  }
  console.log(`RESULT: ${total === 0 ? 'no automated violations' : total + ' violations'}. Automated tools catch only part of WCAG; see the manual checklist.`);
  await browser.close();
})();
