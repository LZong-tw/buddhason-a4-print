// node render_pdf.js output/MA100_A4.html output/MA100_A4.pdf "標題"
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const [html, pdf, title] = process.argv.slice(2);
  const b = await chromium.launch();
  const pg = await b.newPage();
  await pg.goto('file://' + path.resolve(html));
  await pg.pdf({
    path: pdf, format: 'A4', displayHeaderFooter: true,
    headerTemplate: '<span></span>',
    footerTemplate: `<div style="width:100%;font-size:8pt;color:#555;text-align:center;font-family:'Noto Sans CJK TC'">${title}　—　<span class="pageNumber"></span> / <span class="totalPages"></span></div>`,
    margin: { top: '16mm', bottom: '18mm', left: '18mm', right: '14mm' },
  });
  await b.close();
})();
