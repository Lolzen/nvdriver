// Renders <name>.html (pandoc output, mermaid blocks allowed) to <name>.pdf with Chromium: node render.js <name>
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const dir = __dirname;
  const name = process.argv[2];
  const html = fs.readFileSync(path.join(dir, `${name}.html`), 'utf8');
  const mermaidJs = fs.readFileSync(path.join(dir, 'node_modules/mermaid/dist/mermaid.min.js'), 'utf8');
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.setContent(html, { waitUntil: 'load' });
  await page.addScriptTag({ content: mermaidJs });
  await page.evaluate(async () => {
    // eslint-disable-next-line no-undef
    mermaid.initialize({ startOnLoad: false, theme: 'neutral', fontFamily: 'DejaVu Sans, sans-serif',
      flowchart: { useMaxWidth: true, htmlLabels: true }, timeline: { useMaxWidth: true } });
    // eslint-disable-next-line no-undef
    await mermaid.run({ querySelector: '.mermaid' });
  });
  const errors = await page.$$eval('.mermaid', els => els.filter(e => !e.querySelector('svg')).length);
  if (errors) { console.error('mermaid blocks not rendered:', errors); process.exit(1); }
  await page.pdf({ path: path.join(dir, `${name}.pdf`), format: 'A4', landscape: true, printBackground: true,
    margin: { top: '16mm', bottom: '16mm', left: '14mm', right: '14mm' } });
  await browser.close();
})();
