/* 首页顶上的“一年样带”：53 棵树是最近 53 周，推进得越多树越高，颜色和地面是那时的季节，天色跟着现在的时间走。
   树和卫星的模型来自 forest.js；数据由 app.js 给。 */
import { T, crown, trunk, merge, satellite, scanned, noise2, ss, clamp } from './forest.js';

const TAU = Math.PI * 2, C = x => new T.Color(x);
let sd = 5; const rnd = () => (sd = sd * 16807 % 2147483647) / 2147483647;
/* 一年里的颜色：[月份, 地面, 树冠, 叶量] */
const YEAR = [[0, '#dfe8ec', '#cfdbe0', .74], [1.7, '#d3dcdc', '#bcc6c4', .74], [2.6, '#93905f', '#b7a184', .78], [3.5, '#7f9c4c', '#e2a9bd', .86], [4.4, '#6c9a46', '#9cc65c', .95], [5.6, '#4b8440', '#4f9a48', 1], [7.6, '#477a3d', '#3b8544', 1], [8.7, '#8d9147', '#b9b04a', .98], [9.5, '#a98342', '#dd9a35', .94], [10.3, '#8f6e44', '#c75f32', .88], [11, '#9f9883', '#a97f62', .8], [11.6, '#d5dee1', '#c3d1d6', .75], [12, '#dfe8ec', '#cfdbe0', .74]].map(([m, g, t, l]) => [m, C(g), C(t), l]);
function season(m, k, out) { m = (m + 12) % 12; let i = 1; while (YEAR[i][0] < m) i++; const a = YEAR[i - 1], b = YEAR[i], t = (m - a[0]) / (b[0] - a[0]); return k === 3 ? a[3] + (b[3] - a[3]) * t : out.copy(a[k]).lerp(b[k], t); }
/* 天色：[钟点, 天顶, 中间, 地平线, 太阳光, 太阳强度, 环境光, 星星] */
const SKY = [[0, '#071026', '#13284c', '#2c4a66', '#b9ceff', 2.2, 1.7, 1], [5, '#0a1630', '#1d3358', '#54607a', '#a9c4ff', 1.4, 1.0, .9], [6.6, '#1b3560', '#6a6a8c', '#f0a878', '#ffb98a', 2.2, 1.3, .3], [8.5, '#2c6a94', '#6fa6bd', '#e6e2cf', '#ffe6c0', 3.0, 1.7, 0], [15.5, '#2a6d98', '#74abc0', '#dfe8dc', '#fff0d2', 3.1, 1.8, 0], [17.2, '#24406f', '#93709a', '#f7a767', '#ffab6a', 2.7, 1.4, .1], [18.8, '#101f44', '#38406f', '#a46a76', '#d9a3b4', 1.7, 1.1, .6], [20.5, '#071026', '#13284c', '#2c4a66', '#b9ceff', 2.2, 1.7, 1], [24, '#071026', '#13284c', '#2c4a66', '#b9ceff', 2.2, 1.7, 1]];
function sky(h) { let i = 1; while (i < SKY.length - 1 && SKY[i][0] < h) i++; const a = SKY[i - 1], b = SKY[i], t = clamp((h - a[0]) / (b[0] - a[0]), 0, 1); return a.map((x, k) => k === 0 ? h : typeof x === 'string' ? C(x).lerp(C(b[k]), t) : x + (b[k] - x) * t); }

export function belt(o) {
  sd = 5;
  const W53 = o.weeks, n = W53.length, STEP = .66, LEN = n * STEP, X = i => (i - (n - 1) / 2) * STEP, mAt = x => { const i = clamp(x / STEP + (n - 1) / 2, -12, n + 12); return W53[0].m + i * 12 / 52.18; };
  const re = new T.WebGLRenderer({ antialias: true }); re.toneMapping = T.ACESFilmicToneMapping; re.toneMappingExposure = 1.05; re.shadowMap.enabled = true; re.shadowMap.type = T.PCFSoftShadowMap; re.shadowMap.autoUpdate = false;
  const cv = re.domElement, top = document.createElement('canvas'), g2 = top.getContext('2d'); cv.className = 'fcv'; top.className = 'fcv'; top.setAttribute('role', 'img'); top.setAttribute('aria-label', '最近一年的样带，一棵树是一周');
  const sc = new T.Scene(), cam = new T.PerspectiveCamera(19, 4, .5, 200), K = sky(o.hour); sc.fog = new T.Fog(K[3], 24, 62);
  const U = { uTime: { value: 0 }, uWind: { value: o.still ? 0 : 1.1 }, uSat: { value: [new T.Vector4(), new T.Vector4(0, 0, 0, 0)] }, uDir: { value: [new T.Vector4(1, 0, 5, .5), new T.Vector4(1, 0, 1, 1)] } };
  sc.add(new T.HemisphereLight(K[2].clone().lerp(C('#fff'), .45), '#5d5a44', K[6] * 1.25)); const sun = new T.DirectionalLight(K[4], K[5]); sun.position.set(-14, 9, 9); sun.castShadow = true; sun.shadow.mapSize.set(4096, 1024); Object.assign(sun.shadow.camera, { left: -26, right: 26, top: 8, bottom: -8, near: 1, far: 60 }); sun.shadow.bias = -.0006; sun.shadow.normalBias = .03; sc.add(sun); sc.add(sun.target);

  /* 天空 */
  const dome = new T.Mesh(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({ depthTest: false, depthWrite: false, fog: false, uniforms: { a: { value: K[1] }, b: { value: K[2] }, c: { value: K[3] }, st: { value: K[7] }, uTime: U.uTime, asp: { value: 4 } },
    vertexShader: 'varying vec2 v;void main(){v=position.xy*.5+.5;gl_Position=vec4(position.xy,1.,1.);}',
    fragmentShader: `varying vec2 v;uniform vec3 a,b,c;uniform float st,uTime,asp;float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fb(vec2 p){float s=0.,k=.5;for(int i=0;i<5;i++){s+=k*n(p);p=p*2.03+7.;k*=.5;}return s;}
void main(){float y=clamp((v.y-.36)/.64,0.,1.);vec3 q=mix(c,b,smoothstep(0.,.42,y));q=mix(q,a,smoothstep(.3,1.,y));vec2 p=vec2(v.x*asp,v.y);
 float k=fb(vec2(p.x*1.6+uTime*.006,p.y*6.));q=mix(q,mix(c,vec3(1.),.25),smoothstep(.52,.82,k)*.38*(1.-st*.6)*smoothstep(1.05,.5,y+.1));
 float bd=p.y-.30-p.x*.13,mw=exp(-bd*bd*26.);q+=st*mw*(.10+.30*pow(fb(p*3.2),2.))*vec3(.62,.72,1.);
 vec2 g=p*46.,i=floor(g);float r=h(i),s=step(.93,r);vec2 o=fract(g)-.5-(vec2(h(i+3.),h(i+9.))-.5)*.6;q+=st*s*smoothstep(.16+.12*h(i+5.),0.,length(o))*(.45+.55*sin(uTime*(.5+r*2.)+r*90.))*smoothstep(0.,.35,y)*(.35+h(i+1.));
 gl_FragColor=vec4(q,1.);
 #include <colorspace_fragment>
 }` })); dome.frustumCulled = false; dome.renderOrder = -10; sc.add(dome);

  /* 远山，一层比一层淡 */
  [[-34, 5.2, .56, 3], [-25, 3.7, .3, 8]].forEach(([z, h, f, s]) => { const p = [], c = [], ix = [], q = new T.Color(); for (let i = 0; i <= 240; i++) { const x = (i / 240 - .5) * 130, y = h * (.35 + .75 * noise2(x * .09 + s, s) + .22 * noise2(x * .34, s + 4) + .05 * noise2(x * 1.7, s)) - 1; p.push(x, y, z, x, -4, z); q.set('#3f6260').lerp(K[3], f); c.push(q.r, q.g, q.b, q.r, q.g, q.b); if (i < 240) { const t = i * 2; ix.push(t, t + 1, t + 2, t + 1, t + 3, t + 2); } }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(p, 3)); g.setAttribute('color', new T.Float32BufferAttribute(c, 3)); g.setIndex(ix); sc.add(new T.Mesh(g, new T.MeshBasicMaterial({ vertexColors: true, fog: false, side: T.DoubleSide }))); });

  /* 地面，颜色从去年冬天走到今年冬天 */
  const high = (x, z) => .28 * noise2(x * .22 + 9, z * .3) + .1 * noise2(x * .8, z * .8 + 3) + (z < -2 ? (-z - 2) * .085 : 0) - .2;
  { const A = 260, B = 40, p = [], c = [], ix = [], q = new T.Color(), e = new T.Color(); for (let j = 0; j <= B; j++) for (let i = 0; i <= A; i++) { const x = (i / A - .5) * 96, z = 11 - Math.pow(j / B, 1.2) * 33; p.push(x, high(x, z), z); season(mAt(x + (noise2(x * .7, z * .7) - .5) * 2.6), 1, q); q.multiplyScalar(.74 + .36 * noise2(x * 1.6, z * 1.6)); c.push(q.r, q.g, q.b); if (j < B && i < A) { const t = j * (A + 1) + i; ix.push(t, t + 1, t + A + 1, t + 1, t + A + 2, t + A + 1); } }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(p, 3)); g.setAttribute('color', new T.Float32BufferAttribute(c, 3)); g.setIndex(ix); g.computeVertexNormals(); const m = new T.Mesh(g, scanned(new T.MeshStandardMaterial({ vertexColors: true, roughness: 1 }), U, '.3')); m.receiveShadow = true; sc.add(m); }

  const D = new T.Object3D(), q = new T.Color(), inst = (g, l, sway, sh, veg = '.9') => { const e = new T.InstancedMesh(g, scanned(new T.MeshStandardMaterial({ vertexColors: true, roughness: .85, flatShading: true }), U, veg, sway), Math.max(1, l)); e.count = l; e.frustumCulled = false; e.castShadow = sh; e.receiveShadow = true; sc.add(e); return e; };
  const set = (e, i, x, y, z, s, sx, r) => { D.position.set(x, y, z); D.rotation.set(0, r, 0); D.scale.set(s * sx, s, s * sx); D.updateMatrix(); e.setMatrixAt(i, D.matrix); };
  /* 背后的林子，只是风景 */
  { const L = [[], []]; for (let i = 0; i < 1500; i++) { const x = (rnd() - .5) * 90, z = -2.6 - Math.pow(rnd(), .8) * 18; if (noise2(x * .22 + 40, z * .3) > .3) L[rnd() < .55 ? 0 : 1].push([x, z]); }
    const cone = merge([[.2, .5, .26], [.42, .6, .2]].map(([y, h, r]) => { const c = new T.ConeGeometry(r, h, 7); c.translate(0, y + h / 2 - .08, 0); return [c, (x, Y) => .5 + Y * .55]; })), ball = merge([[0, .56, 0, .3], [.17, .42, .06, .22], [-.16, .44, -.05, .23]].map(([x, y, z, r]) => { const c = new T.IcosahedronGeometry(r, 1); c.translate(x, y, z); return [c, (a, Y) => .5 + Y * .62]; }));
    L.forEach((l, k) => { const e = inst(k ? ball : cone, l.length, 0, false); l.forEach(([x, z], i) => { const m = mAt(x) + (rnd() - .5) * .8, s = (.7 + rnd() * .75) * (k ? .95 : 1.15); set(e, i, x, high(x, z) - .04, z, s, k ? season(m, 3) : 1, rnd() * TAU); season(m, k ? 2 : 1, q); if (!k) q.lerp(C('#24503f'), .72); q.multiplyScalar(.72 + rnd() * .22); e.setColorAt(i, q); }); }); }
  /* 草 */
  { const g = merge([0, 1, 2, 3].map(i => { const c = new T.ConeGeometry(.1, .9, 3); c.translate(0, .42, 0); c.rotateZ(i ? .45 : 0); c.rotateY(i * 2.1); return [c, (x, y) => .6 + y * .5]; })), N = 900, e = inst(g, N, 1, false); for (let i = 0; i < N; i++) { const x = (rnd() - .5) * 60, z = 3.4 - rnd() * 5.4, m = mAt(x), s = (.1 + rnd() * .16) * (.45 + season(m, 3) * .55); set(e, i, x, high(x, z) - .01, z, s, 1, rnd() * TAU); season(m, 1, q); q.multiplyScalar(.95 + rnd() * .35); e.setColorAt(i, q); } }

  /* 主角：一周一棵 */
  const mx = Math.max(1, ...W53.map(w => w.n)), kinds = [0, 3, 5, 0, 3, 1], tr = W53.map((w, i) => { const k = kinds[(i * 7 + 3) % 6]; return { ...w, i, k, x: X(i) + (rnd() - .5) * .12, z: (i % 2 ? .75 : -.15) + (rnd() - .5) * .3, h: w.n ? .85 + 2.25 * Math.pow(Math.log1p(w.n) / Math.log1p(mx), 1.5) : .3, v: 0, r: rnd() * TAU }; });
  const C5 = [0, 1, 3, 5].map(k => { const l = tr.filter(t => t.k === k), e = inst(crown(k), l.length, 1, true); l.forEach((t, i) => { season(t.m, 2, q); if (k === 1) q.lerp(C('#2f6a55'), .62); q.offsetHSL((rnd() - .5) * .03, 0, (rnd() - .5) * .05); e.setColorAt(i, q); }); return [e, l]; }), tk = inst(trunk(), n, 1, true); for (let i = 0; i < n; i++) tk.setColorAt(i, C('#8a6e54'));
  tr.forEach(t => t.y = high(t.x, t.z) - .03);
  const born = performance.now(); let grow = true;
  function trees(now, dt) { if (!grow) return; let mv = 0; for (const t of tr) { const on = o.still || now - born > 200 + t.i * 26, d = (on ? 1 : 0) - t.v; if (!on || d > .002) mv = 1; t.v = o.still ? 1 : t.v + d * Math.min(1, dt * 3.4); } for (const [e, l] of C5) { l.forEach((t, i) => set(e, i, t.x, t.y, t.z, Math.max(1e-4, t.h * t.v), season(t.m, 3) * (t.k === 5 ? 1.15 : 1), t.r)); e.instanceMatrix.needsUpdate = true; } tr.forEach((t, i) => set(tk, i, t.x, t.y, t.z, Math.max(1e-4, t.h * t.v), 1, t.r)); tk.instanceMatrix.needsUpdate = true; re.shadowMap.needsUpdate = true; grow = !!mv; }

  /* 空中飘的：冬天的雪，春天的花瓣，夏天的萤光，秋天的叶子 */
  { const N = 620, p = new Float32Array(N * 3), a = new Float32Array(N * 3), c = new Float32Array(N * 3); for (let i = 0; i < N; i++) { const x = (rnd() - .5) * 56, m = (mAt(x) + 12) % 12, w = m < 2.3 || m > 11.2, su = m > 5 && m < 8.6; p.set([x, rnd() * 6, 3.5 - rnd() * 9], i * 3); a.set([w ? 1.9 + rnd() * 1.7 : su ? 1.6 + rnd() : 2.4 + rnd() * 1.6, w ? .32 + rnd() * .25 : su ? .015 : .2 + rnd() * .16, rnd() * TAU], i * 3); q.set(w ? '#f6fbff' : su ? '#e9ff9a' : m < 5 ? '#f7c3d3' : rnd() < .5 ? '#e08a35' : '#cf5f30'); if (!w && rnd() < .45) q.set('#000'); c.set([q.r, q.g, q.b], i * 3); }
    const g = new T.BufferGeometry(); for (const [k, v, s] of [['position', p, 3], ['a', a, 3], ['c', c, 3]]) g.setAttribute(k, new T.BufferAttribute(v, s));
    const m = new T.Points(g, new T.ShaderMaterial({ transparent: true, depthWrite: false, fog: false, uniforms: { uTime: U.uTime, px: o.px_ = { value: 1 } }, vertexShader: 'attribute vec3 a,c;varying vec4 v;uniform float uTime,px;void main(){vec3 p=position;float t=uTime;p.y=a.y<.05?.5+mod(p.y,2.)+.2*sin(t*.5+a.z):mod(p.y-t*a.y,6.);p.x+=sin(t*.6+a.z)*.35;p.z+=cos(t*.4+a.z)*.2;gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);gl_PointSize=a.x*px*1.35;v=vec4(c,(c.r+c.g+c.b<.01?0.:1.)*(a.y<.05?.5+.5*sin(t*1.7+a.z*3.):.85)*smoothstep(4.6,3.,p.y));}', fragmentShader: 'varying vec4 v;void main(){float d=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(v.rgb,v.a*(1.-smoothstep(.45,1.,d)));}' })); m.frustumCulled = false; sc.add(m); }

  /* 卫星 */
  const sat = satellite('#e2b14a'); sat.scale.setScalar(.95); sat.rotation.set(.5, Math.PI / 2 + .25, 0); sc.add(sat);
  const bg = new T.BufferGeometry(); bg.setAttribute('position', new T.BufferAttribute(new Float32Array(9), 3)); bg.setAttribute('k', new T.Float32BufferAttribute([1, 0, 0], 1)); const beam = new T.Mesh(bg, new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: {}, vertexShader: 'attribute float k;varying float v;void main(){v=k;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying float v;void main(){gl_FragColor=vec4(vec3(.35,1.,.78)*(.13+.34*v),1.);}' })); beam.frustumCulled = false; sc.add(beam);
  function fly(t) { const u = o.still ? .8 : (t / 46 + .56) % 1.12, x = (u - .06) * (LEN + 12) - LEN / 2 - 6; sat.position.set(x, 4.35 + Math.sin(u * Math.PI) * .35, -1); U.uSat.value[0].set(x, 0, 1, 0); const a = bg.attributes.position; a.setXYZ(0, x, sat.position.y - .2, -1); a.setXYZ(1, x, -.05, 2.6); a.setXYZ(2, x - .9, .15, -4.6); a.needsUpdate = true; }

  let W = 0, H = 0, px = Math.min(1.6, devicePixelRatio || 1), run = 0, last = 0, ts = 0, hov = -1, ft = 0, cnt = 0;
  const S = new T.Vector3(), P = (x, y, z) => { S.set(x, y, z).project(cam); return [(S.x + 1) / 2 * W, (1 - S.y) / 2 * H]; };
  function size(b) { W = Math.round(b.width); H = Math.round(b.height); re.setPixelRatio(px); re.setSize(W, H, false); o.px_.value = px; top.width = W * px; top.height = H * px; const a = W / H, vh = clamp((LEN + 2.4) / a, 6.6, 8.2), vw = vh * a, d = vh / 2 / Math.tan(cam.fov * Math.PI / 360); cam.aspect = a; cam.updateProjectionMatrix(); const cx = vw < LEN + 2 ? LEN / 2 + 1.2 - vw / 2 : 0; cam.position.set(cx, 3.6, d); cam.lookAt(cx, vh * .5 - 1.35, 0); cam.updateMatrixWorld(); dome.material.uniforms.asp.value = a; sun.target.position.set(0, 0, 0); }
  function words() { g2.setTransform(px, 0, 0, px, 0, 0); g2.clearRect(0, 0, W, H); g2.textBaseline = 'middle'; g2.font = '500 12px Inter,"Microsoft YaHei",sans-serif'; g2.textAlign = 'center'; let lx = -99; g2.shadowColor = 'rgba(8,24,30,.85)'; g2.shadowBlur = 5; g2.fillStyle = 'rgba(255,255,255,.93)'; for (const t of tr) if (t.first) { const a = P(X(t.i), high(X(t.i), 2.5), 2.5); if (a[0] < 14 || a[0] > W - 14 || a[0] - lx < 36) continue; lx = a[0]; g2.fillText(t.first, a[0], H - 13); }
    g2.shadowBlur = 0; const t = hov >= 0 ? tr[hov] : null; if (t) { const a = P(t.x, t.y + t.h + .12, t.z), l = t.tip; g2.font = '600 13px Inter,"Microsoft YaHei",sans-serif'; const w = Math.max(...l.map(x => g2.measureText(x).width)) + 24, x = clamp(a[0] - w / 2, 8, W - w - 8), y = Math.max(62, a[1] - 54); g2.fillStyle = 'rgba(9,28,34,.95)'; g2.beginPath(); g2.roundRect(x, y, w, 46, 8); g2.fill(); g2.textAlign = 'left'; g2.fillStyle = '#fff'; g2.fillText(l[0], x + 12, y + 15); g2.font = '12.5px Inter,"Microsoft YaHei",sans-serif'; g2.fillStyle = '#bcd5cd'; g2.fillText(l[1], x + 12, y + 32); } }
  const pick = e => { const b = top.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let k = -1, d = 15; for (const t of tr) { const a = P(t.x, t.y, t.z), c = P(t.x, t.y + t.h, t.z), q = Math.abs(a[0] - x); if (q < d && y > c[1] - 14 && y < a[1] + 14) { d = q; k = t.i; } } return k; };
  top.onpointermove = e => { hov = pick(e); top.style.cursor = hov >= 0 ? 'pointer' : ''; }; top.onpointerleave = () => { hov = -1; }; top.onclick = e => { const k = pick(e); if (k >= 0) o.onPick?.(W53[k]); };
  function frame(now) { if (!run) return; requestAnimationFrame(frame); if (document.hidden || now - last < 30) return; api.draw(now); }
  const api = { hour: o.hour, trees: tr, n: 0, cv, top, P,
    draw(now) { const b = top.parentElement?.getBoundingClientRect(); if (!b?.width) { run = 0; return; } const raw = last ? (now - last) / 1000 : .03, dt = Math.min(.08, raw); last = now; if (b.bottom < 0) return; if (Math.round(b.width) !== W || Math.round(b.height) !== H) size(b); ft = ft ? ft * .95 + raw * .05 : raw; if (++cnt > 80) { cnt = 0; if (ft > .055 && px > .75) { px = Math.max(.75, px - .35); W = 0; } }
      if (!o.still) ts += dt; U.uTime.value = ts; fly(ts); trees(now, dt); if (!api.quiet) re.render(sc, cam); if (W) words(); api.n++; if (o.still && !grow) { } },
    mount(box) { box.prepend(cv, top); W = 0; if (!run) { run = 1; last = 0; requestAnimationFrame(frame); } }, stop() { run = 0; }, kill() { run = 0; re.dispose(); re.forceContextLoss(); cv.remove(); top.remove(); } };
  cv.addEventListener('webglcontextlost', () => { run = 0; o.onLost?.(); });
  return api;
}
