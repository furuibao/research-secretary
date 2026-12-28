/* 只画了高亮或下划线、没写字的批注，PDF 里只存了位置。这里用 pdf.js 把那几行原文取出来。 */
import * as pdfjs from './pdfjs/pdf.min.mjs';
pdfjs.GlobalWorkerOptions.workerSrc = '/pdfjs/pdf.worker.min.mjs';
const KIND = { Highlight: 1, Underline: 1, Squiggly: 1, StrikeOut: 1 };

/* 一行标记盖住了哪些字：按横向位置截取，再补齐到完整的单词 */
function inBox(items, [x0, y0, x1, y1]) {
  const hit = [];
  for (const t of items) {
    if (!t.str.trim() || !t.width) continue;
    const x = t.transform[4], y = t.transform[5] + t.height * 0.3;
    if (y < y0 || y > y1 || x >= x1 || x + t.width <= x0) continue;
    const n = t.str.length, w = t.width / n;
    let a = Math.max(0, Math.round((x0 - x) / w)), b = Math.min(n, Math.round((x1 - x) / w));
    if (b <= a) continue;
    const word = c => /[A-Za-z0-9À-ɏ'’-]/.test(c || '');
    for (let k = 0; k < 3 && a > 0 && word(t.str[a - 1]) && word(t.str[a]); k++) a--;
    for (let k = 0; k < 3 && b < n && word(t.str[b - 1]) && word(t.str[b]); k++) b++;
    hit.push({ x, end: x + t.width, h: t.height, s: t.str.slice(a, b) });
  }
  hit.sort((p, q) => p.x - q.x);
  return hit.reduce((s, h, i) => s + (i && h.x - hit[i - 1].end > h.h * 0.15 && !/\s$/.test(s) ? ' ' : '') + h.s, '').trim();
}

/* list 是服务端读到的批注清单；返回 {序号: 原文} */
export async function quotes(data, list) {
  const task = pdfjs.getDocument({ data, isEvalSupported: false, disableFontFace: true, verbosity: 0 }), doc = await task.promise, out = {}, pages = {};
  try {
    list.forEach((a, i) => a.mark && (pages[a.page] = pages[a.page] || []).push(i));
    for (const [no, idx] of Object.entries(pages)) {
      idx.forEach(i => out[i] = '');
      const page = await doc.getPage(+no), marks = (await page.getAnnotations()).filter(a => KIND[a.subtype]);
      if (marks.length !== idx.length) continue;                       // 对不上号就不猜
      const items = (await page.getTextContent()).items;
      marks.forEach((m, k) => {
        const q = m.quadPoints || [], boxes = [];
        for (let j = 0; j + 7 < q.length; j += 8) {
          const xs = [q[j], q[j + 2], q[j + 4], q[j + 6]], ys = [q[j + 1], q[j + 3], q[j + 5], q[j + 7]];
          boxes.push([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]);
        }
        out[idx[k]] = boxes.map(b => inBox(items, b)).filter(Boolean).reduce((s, l) => !s ? l : /[A-Za-z]-$/.test(s) ? s.slice(0, -1) + l : /[\u3400-\u9fff，。]$/.test(s) && /^[\u3400-\u9fff]/.test(l) ? s + l : s + ' ' + l, '').slice(0, 1500);
      });
      page.cleanup();
    }
  } finally { await task.destroy(); }
  return out;
}

/* 对话里上传的 PDF：读出每页的文字；扫描件没有文字，就把前 12 页画成图 */
export async function pdfText(data, paint) {
  const task = pdfjs.getDocument({ data, isEvalSupported: false, disableFontFace: true, verbosity: 0, cMapUrl: '/pdfjs/cmaps/', cMapPacked: true }), doc = await task.promise;
  try {
    let text = '', chars = 0;
    for (let n = 1; n <= doc.numPages; n++) {
      const page = await doc.getPage(n), t = (await page.getTextContent()).items.map(i => i.str + (i.hasEOL ? '\n' : '')).join('');
      chars += t.trim().length; text += `【第 ${n} 页】\n${t}\n`; page.cleanup();
    }
    if (chars >= 20 * doc.numPages) return { text, pages: doc.numPages, shots: 0 };
    const shots = Math.min(12, doc.numPages);
    for (let n = 1; n <= shots; n++) {
      const page = await doc.getPage(n), v = page.getViewport({ scale: 1 }), viewport = page.getViewport({ scale: 1500 / Math.max(v.width, v.height) }), c = document.createElement('canvas');
      c.width = viewport.width; c.height = viewport.height;
      await page.render({ canvasContext: c.getContext('2d'), viewport }).promise;
      await paint(n, await new Promise(f => c.toBlob(f, 'image/jpeg', 0.85))); page.cleanup();
    }
    return { text: '', pages: doc.numPages, shots };
  } finally { await task.destroy(); }
}
