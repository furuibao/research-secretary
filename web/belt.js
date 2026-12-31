/* 首页顶上的图：季节跟本机日期，天色和月相跟本机时间，云、雨、雪、雾、风和积雪跟当地天气。只代表今天，树是风景。
   全部用矢量路径画，按屏幕的实际像素出图，放大窗口或高分屏都清晰。景物只在尺寸变化时画一次，卫星和雨雪在上面另一层。 */
const TAU = Math.PI * 2, clamp = (x, a, b) => Math.min(b, Math.max(a, x)), mixn = (a, b, t) => a + (b - a) * t;
const ease = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); }, rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), mix = (a, b, t) => a.map((x, i) => mixn(x, b[i], t)), mul = (a, k) => a.map(x => Math.min(255, x * k)), css = (c, a = 1) => `rgba(${c.map(Math.round).join()},${a})`;
let sd = 7; const rnd = () => (sd = sd * 16807 % 2147483647) / 2147483647, seed = n => { sd = n; };
const hash = (i, s) => { const x = Math.sin(i * 127.1 + s * 311.7) * 43758.5453; return x - Math.floor(x); }, noise = (x, s) => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return mixn(hash(i, s), hash(i + 1, s), u); };
const fbm = (x, s, n) => { let v = 0, k = .5; for (let i = 0; i < n; i++) { v += k * noise(x, s + i); x *= 2.07; k *= .5; } return v; };
const fbm2 = (x, s, n) => { let v = 0, k = .5; for (let i = 0; i < n; i++) { v += k * (1 - Math.abs(2 * noise(x, s + i) - 1)); x *= 2.07; k *= .47; } return v; };

/* 一年里的颜色：[月份, 地面, 阔叶树, 叶量]，叶量 0 是落光的 */
const YEAR = [[0, '#8f9478', '#8a7260', 0], [2.3, '#8f9160', '#a48c70', .05], [3.1, '#86a052', '#e7b3c4', .6], [4, '#76a058', '#a3c26a', .9], [5.6, '#588950', '#5f9a58', 1], [7.8, '#547f4c', '#4d8850', 1], [8.8, '#8c974a', '#c2b448', .95], [9.6, '#a98a46', '#d99a45', .9], [10.4, '#957648', '#bd6a42', .6], [11.2, '#8f8a66', '#95694c', .06], [12, '#8f9478', '#8a7260', 0]].map(([m, g, t, l]) => [m, rgb(g), rgb(t), l]);
const season = m => { m = (m % 12 + 12) % 12; let i = 1; while (YEAR[i][0] < m) i++; const a = YEAR[i - 1], b = YEAR[i], t = (m - a[0]) / (b[0] - a[0]); return { g: mix(a[1], b[1], t), t: mix(a[2], b[2], t), l: mixn(a[3], b[3], t) }; };
/* 天色：[钟点, 天顶, 中间, 地平线, 照在景物上的光, 亮度, 星星] */
const SKY = [[0, '#0c1a3a', '#1d4270', '#5d93ac', '#9cc4ee', .60, 1], [5, '#0d1a38', '#24406a', '#6d7f98', '#a9c0e4', .62, .8], [6.6, '#27477a', '#8a84a4', '#f6b98a', '#ffcfa6', .74, .15], [8.5, '#3f86b8', '#8fc3d8', '#ece8d4', '#fff0d6', 1, 0], [15.5, '#3b82b4', '#8cc2d6', '#e6ecde', '#fff4e0', 1, 0], [17.2, '#2f4f86', '#a07fa2', '#fbb078', '#ffc494', .8, .05], [18.8, '#14264f', '#46507f', '#c0808a', '#d2b4cc', .64, .5], [20.5, '#0c1a3a', '#1d4270', '#5d93ac', '#9cc4ee', .60, 1], [24, '#0c1a3a', '#1d4270', '#5d93ac', '#9cc4ee', .60, 1]].map(r => r.map(x => typeof x === 'string' ? rgb(x) : x));
const sky = h => { let i = 1; while (i < SKY.length - 1 && SKY[i][0] < h) i++; const a = SKY[i - 1], b = SKY[i], t = clamp((h - a[0]) / (b[0] - a[0]), 0, 1); return a.map((x, k) => Array.isArray(x) ? mix(x, b[k], t) : mixn(x, b[k], t)); };
const moonAge = () => ((Date.now() / 864e5 - 10962.76) / 29.530588 % 1 + 1) % 1;

/* 云杉：一层层下垂的枝，左右不对称；迎光一侧亮一点，积雪落在枝上 */
function spruce(g, x, y, h, col, lit, snow, fine) {
  const n = Math.round(clamp(h / (fine ? 5 : 4.5), 5, 17)), w = h * (.17 + rnd() * .05), L = [], R = [], top = y - h;
  for (let i = 1; i <= n; i++) { const t = i / n, yy = top + h * (.05 + .87 * Math.pow(t, .94)), r = w * Math.pow(t, .82); for (const [A, s] of [[L, -1], [R, 1]]) { const o = r * (.8 + rnd() * .34); A.push([x + s * o, yy + h * .012 * (1 + rnd())], [x + s * o * (i < n ? .46 : .2), yy - h * .012]); } }
  const path = (A, B) => { g.beginPath(); g.moveTo(x, top); for (const p of A) g.lineTo(...p); if (B) for (const p of B.slice().reverse()) g.lineTo(...p); else g.lineTo(x, y - h * .07); g.closePath(); };
  g.fillStyle = css(mul(col, .62)); g.fillRect(x - Math.max(.5, h * .012), y - h * .1, Math.max(1, h * .024), h * .1);
  g.fillStyle = css(col); path(L, R); g.fill(); g.fillStyle = css(lit); path(L); g.fill();
  if (fine) { g.lineCap = 'round'; g.lineWidth = Math.max(.6, h * .006); g.strokeStyle = css(mul(col, .66), .75); g.beginPath(); for (const A of [L, R]) for (let i = 2; i < A.length; i += 2) { const [a, b] = A[i], s = a < x ? -1 : 1; g.moveTo(x + s * w * .06, b - h * .03); g.quadraticCurveTo(mixn(x, a, .5), b - h * .012, mixn(x, a, .9), b - h * .002); } g.stroke(); }
  if (snow > .08) { g.strokeStyle = g.fillStyle = css(mix(lit, [240, 246, 250], .82), clamp(.35 + snow, 0, .96)); g.lineCap = 'round'; g.lineWidth = Math.max(.7, h * .017 * (.6 + snow)); g.beginPath(); for (const A of [L, R]) for (let i = 0; i < A.length; i += 2) { const [a, b] = A[i]; g.moveTo(a, b - h * .008); g.quadraticCurveTo(mixn(a, x, .4), b - h * .034, mixn(a, x, .68), b - h * .036); } g.stroke(); }
}
/* 阔叶树：先长枝，再按叶量加叶；冬天就是清楚的枝条 */
function broad(g, x, y, h, bark, leaf, amt, depth, snow) {
  const tips = [], seg = []; const grow = (x, y, a, l, w, d) => { const X = x + Math.cos(a) * l, Y = y + Math.sin(a) * l; seg.push([x, y, X, Y, w, a]); if (d <= 0) { tips.push([X, Y]); return; } if (d < depth) tips.push([X, Y]); const k = d > 1 && rnd() < .55 ? 3 : 2, sp = .3 + rnd() * .2; for (let i = 0; i < k; i++) grow(X, Y, a + (i - (k - 1) / 2) * sp * 1.55 + (rnd() - .5) * .3 - Math.cos(a) * .1, l * (.68 + rnd() * .16), w * (k === 3 ? .56 : .66), d - 1); };
  grow(x, y, -Math.PI / 2 + (rnd() - .5) * .1, h * .3, h * .034, depth); g.lineCap = 'round'; g.strokeStyle = css(bark);
  for (const s of seg) { g.lineWidth = Math.max(.55, s[4]); g.beginPath(); g.moveTo(s[0], s[1]); g.lineTo(s[2], s[3]); g.stroke(); }
  if (snow > .15 && amt < .3) { g.strokeStyle = css([238, 245, 250], clamp(.3 + snow * .6, 0, .9)); for (const s of seg) if (Math.abs(Math.cos(s[5])) > .3 && s[4] > .6) { g.lineWidth = Math.max(.5, s[4] * .5); g.beginPath(); g.moveTo(s[0], s[1] - s[4] * .5); g.lineTo(s[2], s[3] - s[4] * .5); g.stroke(); } }
  if (amt > .15) { const N = Math.round((depth > 3 ? 210 : depth > 2 ? 90 : 34) * amt), E = [], rx = h * (.23 + rnd() * .06), ry = h * .33, cy = y - h * .62; for (let i = 0; i < N; i++) { const a = rnd() * TAU, d = Math.sqrt(rnd()), k = 1 + .16 * Math.sin(a * 3 + h) + .08 * Math.sin(a * 7 + x); E.push([x + Math.cos(a) * d * rx * k, cy + Math.sin(a) * d * ry * k, rnd()]); }
    const R = h * (depth > 3 ? .034 : depth > 2 ? .05 : .085); E.sort((p, q) => q[1] - q[0] * .5 - p[1] + p[0] * .5); const n = 5; for (let j = 0; j < n; j++) { const k = mixn(.62, 1.22, j / (n - 1)); g.fillStyle = css(mix(mul(leaf, k), [240, 246, 250], snow * (.2 + .12 * j))); g.beginPath(); for (let i = Math.floor(N * j / n); i < N * (j + 1) / n; i++) { const [X, Y, r] = E[i], z = R * (.6 + r * .8); g.moveTo(X + z, Y); g.arc(X, Y, z, 0, TAU); } g.fill(); } }
}

export function belt(o) {
  const wx = { cloud: .25, rain: 0, snow: 0, fog: 0, thunder: 0, wind: 8, cover: 0, ...o.wx }, wet = Math.max(wx.rain, wx.snow), S = season(o.month), K = sky(o.hour), WHITE = [238, 244, 248];
  /* 云多了天色发灰、星星看不见 */
  { const k = clamp(wx.cloud, 0, 1) ** 2 * .72, l = c => .3 * c[0] + .55 * c[1] + .15 * c[2]; for (const [i, s] of [[1, .9], [2, .96], [3, 1]]) { const v = l(K[i]) * s * (1 - .16 * wx.rain); K[i] = mix(K[i], [v * .95, v, v * 1.06], Math.max(k, wx.fog * .7)); } K[5] *= 1 - .2 * k - .1 * wx.rain; K[6] *= Math.max(0, 1 - 1.2 * Math.max(wx.cloud ** 1.6, wx.fog)); }
  const night = clamp((.82 - K[5]) / .22, 0, 1), haze = mix(K[3], K[2], .25);
  /* 物体的颜色：先照上现在的光，再按远近混入空气的颜色 */
  const tone = (c, far = 0, k = 1) => mix(mul(c.map((x, i) => x * mixn(1, K[4][i] / 255, .5 + .4 * night)), K[5] * k), haze, clamp(far + .4 * wx.fog * (far + .25) + .12 * wet * far, 0, .95));
  const cv = document.createElement('canvas'), fx = document.createElement('canvas'), el = document.createElement('div'); el.className = 'blt'; el.setAttribute('role', 'img'); el.setAttribute('aria-label', o.label || '今天的天气'); el.append(cv, fx);
  const g = cv.getContext('2d'), f = fx.getContext('2d'); let W = 0, H = 0, px = 1, run = 0, last = 0, ts = o.still ? 34 : 12, stars = [], fall = [], air = '';

  function ridge(y0, amp, wave, s, oct) { const P = []; for (let x = -4; x <= W + 4; x += 2) P.push([x, y0 - amp * (oct > 4 ? mixn(.42, 1, ease((x - 210) / 260)) : 1) * ((oct > 4 ? 1.75 * fbm2(x / wave + s * 9, s, oct) - .55 : fbm(x / wave + s * 9, s, oct) * 2 - .95))]); return P; }
  const at = (P, x) => P[clamp(Math.round((x + 4) / 2), 0, P.length - 1)][1];
  function fillR(P, top, bot, yb) { g.beginPath(); g.moveTo(-4, H + 4); for (const p of P) g.lineTo(...p); g.lineTo(W + 4, H + 4); g.closePath(); const y = Math.min(...P.map(p => p[1])), q = g.createLinearGradient(0, y, 0, yb); q.addColorStop(0, css(top)); q.addColorStop(1, css(bot)); g.fillStyle = q; g.fill(); }

  function paint() {
    const u = H / 380; seed(11); g.setTransform(px, 0, 0, px, 0, 0);
    /* 天空 */
    { const q = g.createLinearGradient(0, 0, 0, H * .62); q.addColorStop(0, css(K[1])); q.addColorStop(.55, css(K[2])); q.addColorStop(1, css(K[3])); g.fillStyle = q; g.fillRect(0, 0, W, H); }
    stars = []; if (K[6] > .05) { const N = Math.round(W * H * .42 / 1500); for (let i = 0; i < N; i++) { const y = Math.pow(rnd(), 1.3) * H * .42, r = .35 + Math.pow(rnd(), 5) * 1.05, a = K[6] * (.35 + rnd() * .6) * (1 - y / (H * .5)); if (r > .8) stars.push([rnd() * W, y, r, a, rnd() * TAU]); else { g.fillStyle = css([226, 236, 255], a); g.beginPath(); g.arc(rnd() * W, y, r, 0, TAU); g.fill(); } } }
    /* 月亮按当天的月相画；太阳跟着钟点走 */
    const day = clamp((o.hour - 6.2) / 12, 0, 1), clear = clamp(1.25 - wx.cloud * 1.1 - wx.fog, 0, 1);
    if (K[6] > .3 && clear > .15) { const p = moonAge(), x = W * .7, y = H * .24, r = 13 * u, c = Math.cos(p * TAU), d = p < .5 ? 1 : -1; if ((1 - c) / 2 > .04) { g.save(); g.translate(x, y); g.rotate(-.35); g.fillStyle = css([246, 240, 222], .95 * clear); g.beginPath(); g.arc(0, 0, r, -Math.PI / 2, Math.PI / 2, d < 0); g.ellipse(0, 0, r * Math.abs(c), r, 0, Math.PI / 2, -Math.PI / 2, d > 0 ? c > 0 : c < 0); g.fill(); g.restore(); } }
    else if (o.hour > 6.2 && o.hour < 18.2 && clear > .2) { const x = W * (.3 + .5 * day), y = H * (.40 - .26 * Math.sin(day * Math.PI)), r = 13 * u, q = g.createRadialGradient(x, y, r, x, y, r * 9); q.addColorStop(0, css([255, 246, 220], .42 * clear)); q.addColorStop(1, css([255, 246, 220], 0)); g.fillStyle = q; g.fillRect(x - r * 9, y - r * 9, r * 18, r * 18); g.fillStyle = css([255, 250, 234], clear); g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); }
    /* 云：一缕缕细长的层云，云量大时连成片 */
    if (wx.cloud > .12) { const N = Math.round(W / 210 * (.5 + wx.cloud * 3.4)), top = mix(mul(mix([255, 255, 255], K[3], .3), mixn(1, .62, night) * (1 - .16 * wx.rain)), K[2], .12); for (let i = 0; i < N; i++) { const x = rnd() * W, y = H * (.04 + .33 * rnd()), n = 2 + Math.round(rnd() * 2), al = (.13 + .24 * wx.cloud) * (1 - .35 * night); for (let k = 0; k < n; k++) { const w = (90 + rnd() * 210) * u * (1 + wx.cloud * .8), h = (2.2 + rnd() * 3.6) * u * (1 + wx.cloud * 1.5), X = x + (rnd() - .5) * w * .7, Y = y + k * h * .85, l = X - w / 2, q = g.createLinearGradient(l, 0, l + w, 0); q.addColorStop(0, css(top, 0)); q.addColorStop(.3, css(top, al)); q.addColorStop(.65, css(top, al)); q.addColorStop(1, css(top, 0)); g.fillStyle = q; g.beginPath(); g.moveTo(l, Y); g.bezierCurveTo(l + w * .25, Y - h * 1.1, l + w * .6, Y - h * .9, l + w, Y); g.bezierCurveTo(l + w * .7, Y + h * .55, l + w * .3, Y + h * .45, l, Y); g.fill(); } } }

    /* 远山三层，近的一层有明暗面和雪线 */
    const rock = mix([74, 108, 120], S.g, .18), sn = Math.max(wx.cover, o.month < 2.6 || o.month > 10.6 ? .35 : 0);
    [[.50, .25, 300, 3, .74], [.535, .19, 210, 6, .54], [.56, .11, 150, 8, .34]].forEach(([y, a, w, s, far], i) => { const P = ridge(H * y, H * a, w * u, s, 6), c = tone(rock, far); fillR(P, c, mix(c, haze, .55), H * .6);
      if (i < 2) { g.fillStyle = css(mix(c, tone(WHITE, far * .6, 1.05), .3 + .6 * sn), .85); const pk = []; for (let k = 12; k < P.length - 12; k++) if (P[k][1] < H * (y - a * .12) && P.slice(k - 12, k + 13).every(p => p[1] >= P[k][1])) pk.push(k); if (sn > .05) for (const k of pk) { const D = H * a * (.16 + .3 * sn); g.beginPath(); let l = k, r = k; while (l > 1 && P[l][1] < P[k][1] + D) l--; while (r < P.length - 2 && P[r][1] < P[k][1] + D) r++; g.moveTo(...P[l]); for (let j = l; j <= r; j++) g.lineTo(...P[j]); const z = 7; for (let j = 1; j < z; j++) g.lineTo(mixn(P[r][0], P[l][0], j / z), P[k][1] + D * (j % 2 ? .55 : 1) + (rnd() - .5) * 3); g.closePath(); g.fill(); } } });

    /* 四层林子，越近越高越清楚 */
    const ever = [44, 100, 80], bark = [104, 84, 72], ground = S.g, cover = wx.cover;
    [[.585, .035, 260, 21, .46, 15, 3.4, 0], [.645, .04, 330, 22, .28, 25, 6, 1], [.735, .045, 420, 23, .13, 44, 9, 2], [.87, .04, 520, 24, 0, 88, 27, 3]].forEach(([y, a, w, s, far, hT, gap, lv]) => { const P = ridge(H * y, H * a, w * u, s, 3), gr = mix(mul(ground, .92), WHITE, cover * .9), c = tone(gr, far * .9); 
      const T = []; for (let x = -20; x < W + 20; x += gap * u * (.55 + rnd() * .9)) { const dn = noise(x / (90 * u) + s, s + 3); if (lv > 1 && dn < (lv === 3 ? .46 : .26)) continue; T.push([x, rnd(), rnd(), rnd(), dn]); }
      fillR(P, c, tone(mul(gr, .78), far * .6), H * (y + .2));
      T.sort((p, q) => p[1] - q[1]);
      for (const [x, d, r, k, dn] of T) { const b = at(P, x) + d * (lv ? 9 + lv * 5 : 4) * u, h = hT * u * (.55 + r * .75) * (lv === 3 ? .75 + dn * .35 : 1); seed(1 + Math.round(x * 97 + s * 1000 + 4000));
        if (k < .7) { const v = .84 + rnd() * .3, e = mix(ever, [66, 112, 74], rnd() * .55); spruce(g, x, b, h, tone(mix(mul(e, v * .8), WHITE, cover * .12), far), tone(mix(mul(e, v * 1.22), WHITE, cover * .2), far, 1.08), cover * (lv ? 1 : .8), lv > 1); }
        else { const z = season(o.month + (rnd() - .5) * .7); broad(g, x, b, h * .92, tone(mix(bark, WHITE, cover * .15), far), tone(mul(z.t, .88 + rnd() * .24), far), z.l, [2, 3, 4, 5][lv], cover); } }
      if (wx.fog > .1 && lv < 3) { g.fillStyle = css(haze, wx.fog * .3); g.fillRect(0, 0, W, H); } });
    /* 近处的草 */
    seed(77); const G = tone(mix(mul(ground, .7), WHITE, cover * .5)), G2 = tone(mix(mul(ground, 1.12), WHITE, cover * .7)); g.lineCap = 'round'; for (let i = 0; i < W / 3; i++) { const x = rnd() * W, y = H * (.86 + rnd() * .13), h = (3 + rnd() * 6) * u; g.strokeStyle = css(i % 2 ? G : G2); g.lineWidth = .9; g.beginPath(); for (const k of [-.5, 0, .55]) { g.moveTo(x, y); g.quadraticCurveTo(x + k * h * .3, y - h * .6, x + k * h, y - h * (1 - Math.abs(k) * .3)); } g.stroke(); }

    /* 会动的：雪、雨，或者当季的花瓣、萤火、落叶 */
    seed(5); const M = (o.month + 12) % 12; air = wx.snow ? 'w' : wx.rain ? 'r' : wx.fog > .5 ? '' : M > 2.8 && M < 3.9 ? 'p' : M > 5 && M < 8.4 && K[6] > .3 ? 'f' : M > 9 && M < 10.9 ? 'l' : '';
    const N = Math.round(W / 1000 * ({ w: 130 + 380 * wx.snow, r: 120 + 420 * wx.rain, p: 26, f: 26, l: 24 }[air] || 0)); fall = Array.from({ length: N }, () => [rnd(), rnd(), rnd(), rnd() * TAU]);
  }

  function sat(x, y, a, u) { f.save(); f.globalAlpha = a; f.translate(x, y); f.rotate(-.22); f.scale(u * 1.05, u * 1.05);
    const v = f.createLinearGradient(0, -8, 0, 8); v.addColorStop(0, '#4f86c6'); v.addColorStop(1, '#1f4a86');
    for (const s of [-1, 1]) { f.fillStyle = '#c9d3da'; f.fillRect(s > 0 ? 8 : -12, -.8, 4, 1.6); f.fillStyle = v; f.fillRect(s > 0 ? 12 : -40, -6.5, 28, 13); f.strokeStyle = '#d6e4f2'; f.lineWidth = .7; f.strokeRect(s > 0 ? 12 : -40, -6.5, 28, 13); f.lineWidth = .4; f.beginPath(); for (let i = 1; i < 4; i++) { const X = (s > 0 ? 12 : -40) + i * 7; f.moveTo(X, -6.5); f.lineTo(X, 6.5); } f.moveTo(s > 0 ? 12 : -40, 0); f.lineTo(s > 0 ? 40 : -12, 0); f.stroke(); }
    f.fillStyle = '#e7b856'; f.fillRect(-8, -8, 16, 15); f.fillStyle = '#b98528'; f.fillRect(2, -8, 6, 15); f.fillStyle = '#f7dc98'; f.fillRect(-8, -8, 10, 2.4); f.fillStyle = '#e9eef2'; f.beginPath(); f.moveTo(-5, 7); f.lineTo(5, 7); f.lineTo(3, 11.5); f.lineTo(-3, 11.5); f.closePath(); f.fill(); f.strokeStyle = '#e9eef2'; f.lineWidth = .9; f.beginPath(); f.moveTo(-4, -8); f.lineTo(-6, -14); f.stroke(); f.beginPath(); f.arc(-6, -15, 1.3, 0, TAU); f.fill(); f.restore(); }

  function live(dt) { const u = H / 380; f.setTransform(px, 0, 0, px, 0, 0); f.clearRect(0, 0, W, H);
    for (const [x, y, r, a, p] of stars) { f.fillStyle = css([235, 242, 255], a * (.72 + .28 * Math.sin(ts * .8 + p))); f.beginPath(); f.arc(x, y, r, 0, TAU); f.fill(); }
    /* 卫星只在日期和“AI 助手”之间飞，两头淡出 */
    const A = Math.min(400, W * .42), B = W - 170; if (B - A > 160) { const T = 34 + (B - A) / 24, t = ts / T % 1, x = mixn(A, B, t), y = H * (.215 - .06 * Math.sin(t * Math.PI)), a = clamp(Math.min(t, 1 - t) * 11, 0, 1), y1 = Math.min(H * .77, H - 98), w = 44 * u;
      const lit = clamp(1 - .7 * wx.fog, 0, 1) * a, q = f.createLinearGradient(0, y, 0, y1); q.addColorStop(0, `rgba(150,255,225,${.24 * lit})`); q.addColorStop(1, `rgba(150,255,225,${.04 * lit})`); f.fillStyle = q; f.beginPath(); f.moveTo(x - 2, y + 10 * u); f.lineTo(x + 2, y + 10 * u); f.lineTo(x + w, y1); f.lineTo(x - w, y1); f.closePath(); f.fill();
      f.strokeStyle = `rgba(190,255,236,${.34 * lit})`; f.lineWidth = .8; f.beginPath(); f.moveTo(x - 2, y + 10 * u); f.lineTo(x - w, y1); f.moveTo(x + 2, y + 10 * u); f.lineTo(x + w, y1); f.stroke(); f.lineWidth = 1.1; f.strokeStyle = `rgba(205,255,240,${.7 * lit})`; f.beginPath(); f.ellipse(x, y1, w, w * .13, 0, 0, TAU); f.stroke();
      const k = ts * .35 % 1, yy = mixn(H * .56, y1, k), ww = w * (yy - y) / (y1 - y); f.strokeStyle = `rgba(205,255,240,${.55 * lit * Math.sin(k * Math.PI)})`; f.beginPath(); f.moveTo(x - ww, yy); f.lineTo(x + ww, yy); f.stroke(); sat(x, y, a, u); }
    const wd = clamp(wx.wind / 40, .05, 1);
    if (air === 'r') { f.strokeStyle = css(mix(K[3], [255, 255, 255], .55), .42); f.lineWidth = 1; f.beginPath(); for (const [a, b, c] of fall) { const l = (9 + c * 10) * u, y = (b + ts * (1.5 + c * .8)) % 1 * (H + 30) - 20, x = ((a + y / H * wd * .12) % 1) * (W + 40) - 20; f.moveTo(x, y); f.lineTo(x - l * wd * .5, y - l); } f.stroke(); }
    else for (const [a, b, c, p] of fall) { if (air === 'f') { f.fillStyle = css([232, 255, 150], .25 + .65 * Math.max(0, Math.sin(ts * 1.4 + p))); f.beginPath(); f.arc(a * W + Math.sin(ts * .3 + p) * 18, H * (.62 + b * .26) + Math.cos(ts * .4 + p) * 8, 1.3 * u + .3, 0, TAU); f.fill(); continue; }
      const w = air === 'w', y = (b + ts * (w ? .045 + c * .05 : .035 + c * .02)) % 1 * (H + 20) - 10, x = ((a + Math.sin(ts * .5 + p) * .008 + ts * wd * .02) % 1) * (W + 20) - 10; if (w) { f.fillStyle = `rgba(248,252,255,${.6 + .38 * c})`; f.beginPath(); f.arc(x, y, (.8 + c * 1.5) * u, 0, TAU); f.fill(); } else { f.save(); f.translate(x, y); f.rotate(p + ts * (.5 + c)); f.fillStyle = air === 'p' ? '#f6c5d3' : c < .5 ? '#e39a3c' : '#cf6233'; f.beginPath(); f.ellipse(0, 0, 3.4 * u, 1.7 * u * (.4 + .6 * Math.abs(Math.sin(ts + p))), 0, 0, TAU); f.fill(); f.restore(); } }
    if (wx.thunder && !o.still) { const t = ts % 13; if (t < .7) { f.fillStyle = `rgba(214,226,255,${.32 * Math.sin(t / .7 * Math.PI)})`; f.fillRect(0, 0, W, H); } }
  }

  /* 按实际像素出图：窗口大小或系统缩放变了就重画 */
  function size(w, h) { W = w; H = h; px = clamp(devicePixelRatio || 1, 1, 3); for (const c of [cv, fx]) { c.width = Math.round(W * px); c.height = Math.round(H * px); } paint(); }
  function frame(now) { if (!run) return; requestAnimationFrame(frame); if (document.hidden || now - last < 32) return; api.draw(now); }
  const api = { hour: o.hour, n: 0, cv,
    draw(now) { const b = el.parentElement; if (!b?.clientWidth) { run = 0; return; } const dt = last ? Math.min(.08, (now - last) / 1000) : .03; last = now; const w = b.clientWidth, h = b.clientHeight, rs = w !== W || h !== H || px !== clamp(devicePixelRatio || 1, 1, 3); if (rs) size(w, h); if (api.quiet && !rs || o.still && !rs && api.n) return; if (!o.still) ts += dt; live(dt); api.n++; },
    mount(box) { if (el.parentElement !== box) box.replaceChildren(el); if (!run) { run = 1; last = 0; requestAnimationFrame(frame); } }, stop() { run = 0; }, kill() { run = 0; el.remove(); } };
  return api;
}
