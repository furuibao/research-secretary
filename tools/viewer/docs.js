// Word 和 TIFF 的预览：docx-preview、UTIF
import {renderAsync} from 'docx-preview';
import UTIF from 'utif2';

export async function word(bytes, host) {
  const root = host.shadowRoot || host.attachShadow({mode: 'open'}), box = document.createElement('div'), css = document.createElement('div');
  await renderAsync(bytes, box, css, {className: 'docx', inWrapper: true, breakPages: true, useBase64URL: true, renderAltChunks: false, renderComments: false, renderChanges: false, ignoreLastRenderedPageBreak: true, experimental: false});
  // 文档里的内容只当文字和图片看：去掉能运行、能外连的东西
  for (const e of box.querySelectorAll('script,iframe,object,embed,link,meta,form,base')) e.remove();
  for (const e of box.querySelectorAll('*')) for (const a of [...e.attributes]) {
    const v = a.value.trim();
    if (/^on/i.test(a.name) || /^(src|srcset|xlink:href)$/i.test(a.name) && !/^data:image\//i.test(v) || a.name === 'href' && !/^(https?:|mailto:|#)/i.test(v)) e.removeAttribute(a.name);
  }
  for (const a of box.querySelectorAll('a[href]')) if (a.getAttribute('href')[0] === '#') {
    const id = a.getAttribute('href').slice(1);
    a.addEventListener('click', e => {e.preventDefault(); root.getElementById(id)?.scrollIntoView({block: 'start'})});
  } else {a.target = '_blank'; a.rel = 'noopener noreferrer'}
  const own = document.createElement('style');
  own.textContent = ':host{display:block}.docx-wrapper{background:none!important;padding:0!important;align-items:center}.docx-wrapper>section.docx{box-shadow:0 1px 4px #0003!important;margin-bottom:16px!important;color:#111;background:#fff;box-sizing:border-box;max-width:none}';
  root.replaceChildren(css, own, box);
  return {pages: box.querySelectorAll('section.docx').length, width: box.querySelector('section.docx')?.offsetWidth || 0};
}

export function tiff(buf) {
  const l = UTIF.decode(buf).filter(x => x.t256 && x.t257), big = l.sort((a, b) => b.t256[0] * b.t257[0] - a.t256[0] * a.t257[0])[0];
  if (!big || big.t256[0] * big.t257[0] > 120e6) throw Error('big');
  UTIF.decodeImage(buf, big);
  const w = big.width, h = big.height, d = UTIF.toRGBA8(big), c = document.createElement('canvas');
  c.width = w; c.height = h;
  c.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(d.buffer, d.byteOffset, w * h * 4), w, h), 0, 0);
  return c;
}
