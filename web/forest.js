/* 标签森林：一棵树是一个标签，一片林子是一个主题，树下的小苗是文献，两颗卫星从上空扫过。
   只管画和点选；数据、右边的列表和年份条在 app.js 里。three.min.js 是 Three.js r170（MIT）。 */
import * as T from './three.min.js';

const R = 30, TAU = Math.PI * 2;                       /* 地面是一颗半径 30 的星球的一小块 */
const LEAF = ['#5f9440', '#2c7f73', '#cf9a3e', '#c25a40', '#ab86c9', '#b9c25a', '#7fa07a', '#efdccb'];
let sd = 7;
const rnd = () => (sd = sd * 16807 % 2147483647) / 2147483647;
const C = x => new T.Color(x);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), ss = (a, b, x) => { x = clamp((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); };

function noise2(x, y) {
  const h = (i, j) => { const s = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return s - Math.floor(s); };
  const i = Math.floor(x), j = Math.floor(y), u = ss(0, 1, x - i), v = ss(0, 1, y - j);
  return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v;
}
const LAKE = 2.75, ISLE = 1.32;
function high(x, z) {
  const r = Math.hypot(x, z), w = r + (noise2(x * .9 + 9, z * .9) - .5) * .7;
  const hill = (noise2(x * .28 + 3, z * .28 + 5) - .35) * 1.1 + (noise2(x * .9, z * .9) - .5) * .22;
  return hill * ss(LAKE, LAKE + 2.6, r) - .3 * ss(ISLE - .12, ISLE + .3, r) * (1 - ss(LAKE - .5, LAKE + .15, w)) + .06 * (1 - ss(.6, ISLE, r));
}
const UP = new T.Vector3(0, 1, 0);
function place(x, z, up = 0, out = new T.Vector3()) {
  const r = Math.hypot(x, z), a = r / R, s = r ? Math.sin(a) / r : 0, k = R + high(x, z) + up;
  return out.set(x * s * k, Math.cos(a) * k - R, z * s * k);
}
const normalAt = (x, z) => { const r = Math.hypot(x, z), a = r / R, s = r ? Math.sin(a) / r : 0; return new T.Vector3(x * s, Math.cos(a), z * s); };

/* ---------- 树 ---------- */
function merge(list) {
  const p = [], n = [], c = [];
  for (const [g0, shade] of list) {
    const g = g0.index ? g0.toNonIndexed() : g0; g.computeVertexNormals();
    const a = g.attributes.position, m = g.attributes.normal;
    for (let i = 0; i < a.count; i++) {
      p.push(a.getX(i), a.getY(i), a.getZ(i)); n.push(m.getX(i), m.getY(i), m.getZ(i));
      const q = shade(a.getX(i), a.getY(i), a.getZ(i)) * (.93 + .14 * noise2(Math.floor(i / 3) * 1.7, 3)); c.push(q, q, q);
    }
  }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute(p, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(n, 3)); g.setAttribute('color', new T.Float32BufferAttribute(c, 3));
  return g;
}
function blob(x, y, z, r, sy = 1, d = 1) {
  const g = new T.IcosahedronGeometry(r, d), a = g.attributes.position;
  for (let i = 0; i < a.count; i++) {
    const X = a.getX(i), Y = a.getY(i), Z = a.getZ(i), k = .84 + .34 * noise2(X / r * 2.3 + x * 9 + 20, Y / r * 2.3 + Z / r * 1.9 + z * 9 + 20);
    a.setXYZ(i, X * k + x, Y * k * sy + y, Z * k + z);
  }
  return g;
}
/* 树高都归一成 1，底部在 0 */
const lit = (lo, hi) => (x, y) => .5 + .62 * ss(lo, hi, y);
function crown(kind) {
  const L = [];
  if (kind === 1) for (let i = 0; i < 6; i++) {                         /* 云杉 */
    const y = .2 + i * .125, r = .3 * (1 - i / 6.6), g = new T.ConeGeometry(r, .27, 11, 1, true), a = g.attributes.position;
    for (let k = 0; k < a.count; k++) if (a.getY(k) < 0) { const j = k % 2 ? 1.12 : .84; a.setXYZ(k, a.getX(k) * j, a.getY(k) - (k % 2 ? .03 : 0), a.getZ(k) * j); }
    g.translate(0, y + .13, 0); L.push([g, (x, Y) => .42 + .5 * ss(y - .03, y + .25, Y) + i * .04]);
  } else if (kind === 2) {                                             /* 伞形的金合欢 */
    for (let i = 0; i < 9; i++) { const a = i * 2.4, r = i ? .11 + .035 * i : 0; L.push([blob(Math.cos(a) * r, .8 + (i % 3) * .035 - r * .12, Math.sin(a) * r, .17 - i * .005, .52), lit(.66, .95)]); }
  } else if (kind === 5) {                                             /* 窄高的杨树 */
    for (let i = 0; i < 8; i++) { const a = i * 2.1; L.push([blob(Math.cos(a) * .035, .24 + i * .098, Math.sin(a) * .035, .135 - Math.abs(i - 2.6) * .013, 1.2), lit(.1, 1)]); }
  } else if (kind === 3 || kind === 6) {                                             /* 蛋形的枫树 */
    for (let i = 0; i < 13; i++) { const t = i / 12, y = .32 + t * .56, w = .25 * Math.sin(Math.PI * (.2 + t * .74)), a = i * 2.4; L.push([blob(Math.cos(a) * w * .72, y, Math.sin(a) * w * .72, .15 - t * .04), lit(.24, .95)]); }
  } else if (kind === 4) {                                             /* 分层的蓝花楹 */
    for (let i = 0; i < 14; i++) { const t = i % 3, a = i * 2.4, w = [.27, .19, .08][t] * (.75 + .35 * noise2(i, 4)); L.push([blob(Math.cos(a) * w, .5 + t * .17, Math.sin(a) * w, .12 + .02 * (i % 2), .75), lit(.38, .95)]); }
  } else for (let i = 0; i < 13; i++) {                                /* 圆冠的阔叶树 */
    const y = 1 - i / 12 * 1.3, r = Math.sqrt(Math.max(0, 1 - y * y)), a = i * 2.4; L.push([blob(Math.cos(a) * r * .24, .66 + y * .19, Math.sin(a) * r * .24, .155), lit(.36, .95)]);
  }
  return merge(L);
}
function trunk() {
  const L = [], g = new T.CylinderGeometry(.018, .042, .68, 7, 3); g.translate(0, .32, 0); L.push([g, (x, y) => .6 + y * .5]);
  for (let i = 0; i < 4; i++) { const b = new T.CylinderGeometry(.007, .016, .3, 5); b.translate(0, .15, 0); b.rotateZ(.75); b.rotateY(i * 1.7); b.translate(0, .38 + i * .05, 0); L.push([b, () => .8]); }
  return merge(L);
}

/* ---------- 排位置：六片林子围着湖，每片从最大的树向外排 ---------- */
function layout(N, groups) {
  sd = 7;
  const mx = Math.max(1, ...N.filter(o => !o.hand).map(o => o.n));
  for (const o of N) { o.size = o.hand ? 1.1 + .5 * Math.min(1, o.n / 60) : .62 + 2.05 * Math.pow(o.n / mx, .62); o.kind = o.hand ? 7 : o.c; if (o.kind === 6) o.size *= .72; o.rad = o.size * (o.kind === 5 ? .2 : o.kind === 6 ? .3 : .33); }
  const put = [], free = (x, z, r) => put.every(p => Math.hypot(p.x - x, p.z - z) > (p.rad + r) * .98 + .1);
  const spiral = (o, cx, cz, ok, a0 = 0) => { for (let t = 0; t < 4000; t++) { const a = a0 + t * 2.39996, r = .085 * Math.sqrt(t) * 1.7, x = cx + Math.cos(a) * r, z = cz + Math.sin(a) * r; if (ok(x, z) && free(x, z, o.rad)) { o.x = x; o.z = z; break; } } o.x ??= cx; o.z ??= cz; put.push(o); };
  N.filter(o => o.hand).forEach((o, i, l) => { const a = i / l.length * TAU + .5, r = l.length > 1 ? .62 : 0; o.x = Math.cos(a) * r; o.z = Math.sin(a) * r; put.push(o); });
  const w = groups.map(g => Math.sqrt(N.filter(o => o.g === g.g).reduce((s, o) => s + (o.rad + .1) ** 2, 0))), W = w.reduce((a, b) => a + b, 0) || 1;
  let at = -Math.PI * .5;
  groups.forEach((g, i) => {
    const arc = w[i] / W * TAU, a = at + arc / 2, r = LAKE + 1.0 + w[i] * 1.05; at += arc; g.x = Math.cos(a) * r; g.z = Math.sin(a) * r;
    for (const o of N.filter(o => o.g === g.g).sort((a, b) => b.n - a.n)) spiral(o, g.x, g.z, (x, z) => { const q = Math.hypot(x, z); let d = Math.atan2(z, x) - a; d = Math.atan2(Math.sin(d), Math.cos(d)); return q > LAKE + .35 + o.rad * .5 && q < 9 && Math.abs(d) * q < arc / 2 * q - .12; });
  });
  N.filter(o => o.x === undefined).forEach((o, i) => { const a = i * 2.39996, r = 7.6 + (i % 4) * .35; spiral(o, Math.cos(a) * r, Math.sin(a) * r, (x, z) => Math.hypot(x, z) > LAKE + .5); });
  for (const o of N) { o.turn = rnd() * TAU; o.nor = normalAt(o.x, o.z); o.q = new T.Quaternion().setFromUnitVectors(UP, o.nor).multiply(new T.Quaternion().setFromAxisAngle(UP, o.turn)); o.p = place(o.x, o.z, -.02); }
}

/* ---------- 卫星扫过时，地面和树变成一格一格的假彩色 ---------- */
const SCAN = `
uniform vec4 uSat[2];uniform vec4 uDir[2];uniform float uTime;
vec3 scan(vec3 col,vec3 w,float veg){float hit=0.,edge=0.;
 for(int i=0;i<2;i++){vec2 d=w.xz-uSat[i].xy;float s=dot(d,uDir[i].xy),c=dot(d,vec2(-uDir[i].y,uDir[i].x)),b=1.-smoothstep(uDir[i].z-.12,uDir[i].z,abs(c));
  hit=max(hit,b*(s<0.?exp(s*uDir[i].w):0.)*uSat[i].z);edge=max(edge,b*exp(-abs(s)*9.)*uSat[i].z);}
 vec2 g=w.xz/.34,f=abs(fract(g)-.5);float n=fract(sin(dot(floor(g),vec2(12.99,78.23)))*43758.5),ln=smoothstep(.46,.5,max(f.x,f.y));
 float v=clamp(veg+(n-.5)*.3,0.,1.);vec3 r=mix(mix(vec3(.55,.33,.1),vec3(.75,.8,.12),smoothstep(0.,.45,v)),vec3(.01,.52,.24),smoothstep(.4,1.,v));
 return mix(col,r*(.45+.75*dot(col,vec3(.4,.5,.3))+.25)*(1.-ln*.35*(1.-veg)),hit*.82)+vec3(.35,.9,.7)*edge*.55;}`;
function scanned(mat, U, veg, sway) {
  mat.onBeforeCompile = s => {
    Object.assign(s.uniforms, U);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWp;uniform float uTime;uniform float uWind;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
#ifdef USE_INSTANCING
${sway ? 'float ph=instanceMatrix[3].x*1.3+instanceMatrix[3].z*.9;float sw=uWind*transformed.y*transformed.y*.022;transformed.x+=sin(uTime*1.25+ph+transformed.y*2.)*sw;transformed.z+=cos(uTime*.95+ph)*sw;' : ''}
vWp=(modelMatrix*instanceMatrix*vec4(transformed,1.)).xyz;
#else
vWp=(modelMatrix*vec4(transformed,1.)).xyz;
#endif`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vWp;' + SCAN)
      .replace('#include <opaque_fragment>', `outgoingLight=scan(outgoingLight,vWp,${veg});\n#include <opaque_fragment>`);
  };
  return mat;
}

function satellite(gold) {
  const g = new T.Group(), M = (c, m, r, e) => new T.MeshStandardMaterial({ color: c, metalness: m, roughness: r, emissive: e || '#000', flatShading: true });
  const body = new T.Mesh(new T.BoxGeometry(.3, .26, .52), M(gold, .55, .42, '#3a2505')), bus = new T.Mesh(new T.BoxGeometry(.24, .2, .2), M('#d9dee6', .4, .5, '#22262e')); bus.position.z = .34; g.add(body, bus);
  const pan = M('#2b5fc0', .35, .35, '#0c2460'), line = M('#cfd8e8', .5, .5, '#333a48');
  for (const s of [-1, 1]) {
    const arm = new T.Mesh(new T.CylinderGeometry(.012, .012, .24, 6), line); arm.rotation.z = Math.PI / 2; arm.position.x = s * .26; g.add(arm);
    for (let i = 0; i < 3; i++) { const p = new T.Mesh(new T.BoxGeometry(.3, .012, .4), pan); p.position.x = s * (.53 + i * .32); g.add(p); for (const z of [-.1, .1]) { const l = new T.Mesh(new T.BoxGeometry(.3, .016, .008), line); l.position.set(p.position.x, 0, z); g.add(l); } }
  }
  const dish = new T.Mesh(new T.SphereGeometry(.15, 18, 8, 0, TAU, 0, 1.05), M('#eef2f8', .2, .5, '#30343c')); dish.material.side = T.DoubleSide; dish.rotation.x = Math.PI; dish.position.set(0, -.08, -.18); g.add(dish);
  const eye = new T.Mesh(new T.CylinderGeometry(.06, .08, .12, 14), M('#1a2233', .6, .3, '#1b7f6a')); eye.position.set(0, -.18, .12); g.add(eye);
  return g;
}

export function forest(o0) {
  const { groups, tags: N, papers: P, still, onPick, onHover } = o0;
  const re = new T.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  re.toneMapping = T.ACESFilmicToneMapping; re.toneMappingExposure = 1.0; re.shadowMap.enabled = true; re.shadowMap.type = T.PCFSoftShadowMap; re.shadowMap.autoUpdate = false;
  const cv = re.domElement, top = document.createElement('canvas'), c2 = top.getContext('2d'); cv.className = 'fcv'; top.className = 'fcv ftop'; top.id = 'sky'; top.setAttribute('role', 'img'); top.setAttribute('aria-label', '标签森林，右边的列表里有同样的标签');
  const sc = new T.Scene(), cam = new T.PerspectiveCamera(36, 1, .1, 400), haze = C('#5f8f9c'); sc.fog = new T.Fog(haze, 17, 44);
  const U = { uTime: { value: 0 }, uWind: { value: still ? 0 : 1 }, uSat: { value: [new T.Vector4(), new T.Vector4()] }, uDir: { value: [new T.Vector4(), new T.Vector4()] }, uGreen: { value: 1 } };
  layout(N, groups);

  /* 光 */
  sc.add(new T.HemisphereLight('#a9cdf2', '#4a5a38', 1.75));
  const sun = new T.DirectionalLight('#ffd9a0', 3.3); sun.position.set(-13, 13, -7); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 45 }); sun.shadow.bias = -.0006; sun.shadow.normalBias = .03; sun.shadow.radius = 3; sc.add(sun);
  const rim = new T.DirectionalLight('#7fb4ff', .8); rim.position.set(9, 6, 10); sc.add(rim);

  /* 天空、银河和地球边缘的一圈光 */
  const sky = new T.Mesh(new T.SphereGeometry(180, 48, 32), new T.ShaderMaterial({ side: T.BackSide, depthWrite: false, fog: false, uniforms: { uTime: U.uTime },
    vertexShader: 'varying vec3 d;void main(){d=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `varying vec3 d;uniform float uTime;float h(vec3 p){return fract(sin(dot(p,vec3(17.1,113.5,71.7)))*43758.5453);}
float n(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fb(vec3 p){float a=.5,s=0.;for(int i=0;i<4;i++){s+=a*n(p);p=p*2.1+3.;a*=.5;}return s;}
void main(){vec3 v=normalize(d);float y=v.y;vec3 c=mix(vec3(.050,.105,.210),vec3(.018,.034,.092),smoothstep(-.15,.55,y));
 float w=max(0.,dot(normalize(v.xz+1e-4),normalize(vec2(-13.,-7.))));c+=vec3(.95,.45,.20)*exp(-abs(y+.30)*8.)*(.05+.75*w*w);c+=vec3(.08,.30,.36)*exp(-abs(y+.28)*5.)*.75;
 float b=dot(v,normalize(vec3(.72,.55,-.30))),m=exp(-b*b*16.)*smoothstep(-.35,.1,y),q=fb(v*5.),k=fb(v*11.+7.);c+=m*(vec3(.26,.30,.48)*q*1.4+vec3(.5,.34,.3)*pow(q,3.))*(1.-.75*smoothstep(.45,.7,k)*exp(-b*b*70.));
 gl_FragColor=vec4(c,1.);}` })); sc.add(sky);
  { const n = 2600, p = new Float32Array(n * 3), a = new Float32Array(n * 2), col = new Float32Array(n * 3), ax = new T.Vector3(.72, .55, -.30).normalize(), v = new T.Vector3();
    for (let i = 0; i < n; i++) { do v.set(rnd() * 2 - 1, rnd() * 1.5 - .5, rnd() * 2 - 1); while (v.length() > 1 || v.length() < .05); v.normalize(); if (i % 5 < 2) v.addScaledVector(ax, -v.dot(ax) * .86).normalize(); v.multiplyScalar(170); p.set([v.x, v.y, v.z], i * 3); a.set([.9 + 5 * Math.pow(rnd(), 9) + rnd(), rnd() * TAU], i * 2); const k = rnd(), q = C(k < .2 ? '#ffd9b0' : k < .55 ? '#ffffff' : '#c4d8ff'); col.set([q.r, q.g, q.b], i * 3); }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(p, 3)); g.setAttribute('a', new T.BufferAttribute(a, 2)); g.setAttribute('c', new T.BufferAttribute(col, 3));
    sc.add(new T.Points(g, new T.ShaderMaterial({ transparent: true, depthWrite: false, fog: false, blending: T.AdditiveBlending, uniforms: { uTime: U.uTime, uPx: U.uPx = { value: 1 } },
      vertexShader: 'attribute vec2 a;attribute vec3 c;varying vec4 v;uniform float uTime,uPx;void main(){vec4 q=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*q;gl_PointSize=a.x*uPx*1.7;v=vec4(c,(.55+.4*sin(uTime*(.6+fract(a.y)*1.8)+a.y))*smoothstep(-70.,-10.,position.y));}',
      fragmentShader: 'varying vec4 v;void main(){float d=length(gl_PointCoord-.5)*2.;float k=exp(-d*d*4.)*(1.-smoothstep(.8,1.,d));gl_FragColor=vec4(v.rgb,k*v.a);}' }))); }
  const air = new T.Mesh(new T.SphereGeometry(R * 1.05, 96, 64), new T.ShaderMaterial({ side: T.BackSide, transparent: true, depthWrite: false, fog: false, blending: T.AdditiveBlending,
    vertexShader: 'varying vec3 n,e;void main(){vec4 q=modelViewMatrix*vec4(position,1.);n=normalize(normalMatrix*normal);e=normalize(q.xyz);gl_Position=projectionMatrix*q;}',
    fragmentShader: 'varying vec3 n,e;void main(){float k=clamp(dot(normalize(n),normalize(e))*3.2,0.,1.);gl_FragColor=vec4(mix(vec3(.10,.42,.75),vec3(.65,.85,.85),k)*pow(k,2.2)*.85,1.);}' })); air.position.y = -R; sc.add(air);

  /* 地面 */
  { const A = 150, B = 120, rr = j => 30 * Math.pow(j / B, 1.5), p = [], c = [], ix = [], v = new T.Vector3(), moss = C('#3f6330'), dark = C('#21432a'), dry = C('#7d7a45'), sand = C('#c0a672'), q = new T.Color();
    for (let j = 0; j <= B; j++) for (let i = 0; i <= A; i++) { const r = rr(j), a = i / A * TAU, x = Math.cos(a) * r, z = Math.sin(a) * r; place(x, z, 0, v); p.push(v.x, v.y, v.z); const k = noise2(x * .55 + 30, z * .55), m = noise2(x * 2.3, z * 2.3 + 8); q.copy(moss).lerp(dark, k * .75).lerp(dry, m * .28);
      let best = null, bd = 1e9; for (const g of groups) { const d = Math.hypot(g.x - x, g.z - z); if (d < bd) { bd = d; best = g; } } if (best) q.lerp(C(LEAF[best.c]), .2 * (1 - ss(.8, 3.1, bd)));
      const s = high(x, z); if (r < LAKE + .6) q.lerp(sand, 1 - ss(-.1, .015, s)); if (r > 10) q.lerp(C('#173a2c'), ss(10, 19, r) * .8); c.push(q.r, q.g, q.b); if (j < B && i < A) { const t = j * (A + 1) + i; ix.push(t, t + 1, t + A + 1, t + 1, t + A + 2, t + A + 1); } }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(p, 3)); g.setAttribute('color', new T.Float32BufferAttribute(c, 3)); g.setIndex(ix); g.computeVertexNormals();
    const m = scanned(new T.MeshStandardMaterial({ vertexColors: true, roughness: 1 }), U, '.22'), f = m.onBeforeCompile; m.onBeforeCompile = s => { f(s); s.uniforms.uGreen = U.uGreen; s.fragmentShader = s.fragmentShader.replace('varying vec3 vWp;', 'varying vec3 vWp;uniform float uGreen;').replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.rgb=mix(mix(vec3(dot(diffuseColor.rgb,vec3(.4)))*vec3(1.7,1.25,.7),vec3(.32,.22,.11),.45),diffuseColor.rgb,uGreen);'); };
    const e = new T.Mesh(g, m); e.receiveShadow = true; sc.add(e); }

  /* 湖 */
  { const g = new T.RingGeometry(ISLE - .35, LAKE + .5, 96, 6); g.rotateX(-Math.PI / 2); const m = new T.Mesh(g, new T.ShaderMaterial({ transparent: true, uniforms: { uTime: U.uTime },
      vertexShader: 'varying vec3 w;void main(){vec4 q=modelMatrix*vec4(position,1.);w=q.xyz;gl_Position=projectionMatrix*viewMatrix*q;}',
      fragmentShader: `varying vec3 w;uniform float uTime;float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5);}float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
void main(){vec2 p=w.xz*3.4;float t=uTime*.5,e=.12,a=n(p+t)+n(p*1.9-t*1.3)*.5,b=n(p+vec2(e,0)+t)+n((p+vec2(e,0))*1.9-t*1.3)*.5,c=n(p+vec2(0,e)+t)+n((p+vec2(0,e))*1.9-t*1.3)*.5;
 vec3 N=normalize(vec3((a-b)*.24,1.,(a-c)*.24)),V=normalize(cameraPosition-w),L=normalize(vec3(-13.,13.,-7.));float f=.06+.94*pow(1.-max(0.,dot(N,V)),4.);vec3 r=reflect(-V,N);
 vec3 s=mix(vec3(.35,.42,.42),vec3(.06,.13,.28),smoothstep(0.,.6,r.y));vec3 col=mix(vec3(.015,.14,.17),s,f)+vec3(1.,.8,.5)*pow(max(0.,dot(r,L)),140.)*1.6;gl_FragColor=vec4(col,.9);
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
 }` })); m.position.y = -.115; sc.add(m); }

  /* 主角：标签树 */
  const D = new T.Object3D(), Q = new T.Vector3(), white = C('#fff'), foliage = (col, sway = 1) => scanned(new T.MeshStandardMaterial({ color: col, vertexColors: true, roughness: .82, flatShading: true }), U, '.9', sway);
  const inst = (g, m, n, shadow = 1) => { const e = new T.InstancedMesh(g, m, Math.max(1, n)); e.frustumCulled = false; e.castShadow = !!shadow; e.receiveShadow = true; e.count = n; sc.add(e); return e; };
  const kinds = LEAF.map((_, k) => N.filter(o => o.kind === k)), crowns = kinds.map((l, k) => { const e = inst(crown(k), foliage('#fff'), l.length); l.forEach((o, i) => { e.setColorAt(i, C(LEAF[k]).offsetHSL((rnd() - .5) * .035, (rnd() - .5) * .08, (rnd() - .5) * .07)); }); return e; });
  const trunks = inst(trunk(), foliage('#8a6b4c'), N.length);
  /* 文献：长在它那棵树周围的小苗；读过的会开花 */
  for (const p of P) { const t = N[p.t], a = rnd() * TAU; let r, x, z, k = 0; do { r = t ? t.rad * .5 + .12 + rnd() * (.3 + t.rad * .9) + k * .03 : 7.2 + rnd() * 2.3; const b = a + k * .7; x = (t?.x || 0) + Math.cos(b) * r; z = (t?.z || 0) + Math.sin(b) * r; } while (++k < 40 && high(x, z) < -.06 && Math.hypot(x, z) < LAKE + .5); p.x = x; p.z = z; p.p = place(x, z, -.01); p.size = .24 + rnd() * .13; p.q = new T.Quaternion().setFromUnitVectors(UP, normalAt(x, z)).multiply(new T.Quaternion().setFromAxisAngle(UP, rnd() * TAU)); p.v = 0; }
  const sprig = merge([0, 1, 2, 3, 4].map(i => { const g = new T.ConeGeometry(.13, .95, 4); g.translate(0, .45, 0); g.rotateZ(i ? .5 : 0); g.rotateY(i * 1.57); return [g, (x, y) => .55 + y * .6]; }));
  const sprigs = inst(sprig, foliage('#fff'), P.length, 0); P.forEach((p, i) => sprigs.setColorAt(i, C(LEAF[p.c] || LEAF[6]).lerp(C('#a8dc72'), .3)));
  const bloom = P.filter(p => p.done), blooms = inst(new T.IcosahedronGeometry(.36, 1), new T.MeshStandardMaterial({ color: '#fff3f6', emissive: '#ff9fc0', emissiveIntensity: .75, roughness: .6 }), bloom.length, 0);
  /* 远处的背景林，不代表数据 */
  { const l = []; for (let i = 0; i < 2600; i++) { const a = rnd() * TAU, r = 9.9 + Math.pow(rnd(), .8) * 13; if (noise2(Math.cos(a) * r * .45 + 50, Math.sin(a) * r * .45) > .34) l.push([Math.cos(a) * r, Math.sin(a) * r]); }
    const g = merge([[.22, .62, .3], [.5, .55, .22]].map(([y, h, r]) => { const c = new T.ConeGeometry(r, h, 6); c.translate(0, y + h / 2 - .1, 0); return [c, (x, Y) => .5 + Y * .55]; })), e = inst(g, foliage('#fff', 0), l.length, 0);
    l.forEach(([x, z], i) => { place(x, z, -.03, D.position); D.quaternion.setFromUnitVectors(UP, normalAt(x, z)); const s = .32 + rnd() * .5; D.scale.set(s, s * (.9 + rnd() * .5), s); D.updateMatrix(); e.setMatrixAt(i, D.matrix); e.setColorAt(i, C('#2c5a3a').offsetHSL((rnd() - .5) * .06, 0, (rnd() - .5) * .07)); }); }
  /* 云 */
  const clouds = []; { const e = document.createElement('canvas'); e.width = e.height = 128; const c = e.getContext('2d'); for (let i = 0; i < 26; i++) { const x = 64 + (rnd() - .5) * 62, y = 70 + (rnd() - .5) * 26, r = 12 + rnd() * 20, g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, 'rgba(255,255,255,.20)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 128, 128); }
    const t = new T.CanvasTexture(e); for (let i = 0; i < 16; i++) { const s = new T.Sprite(new T.SpriteMaterial({ map: t, color: i % 3 ? '#cfe0ea' : '#ffd9b8', transparent: true, opacity: .55, depthWrite: false, fog: false })); s.userData = { a: rnd() * TAU, r: 11 + rnd() * 6, y: 1.6 + rnd() * 1.2 }; const w = 3 + rnd() * 3.5; s.scale.set(w, w * .5, 1); sc.add(s); clouds.push(s); } }
  /* 卫星：Terra 从北向南，Aqua 从南向北 */
  const sats = [['Terra', '#e2b14a', .32, 2.6, -1.9, 0], ['Aqua', '#d8dde6', Math.PI - .32, 2.1, 1.6, .5]].map(([name, col, an, wd, off, ph], i) => {
    const m = satellite(col); m.scale.setScalar(.82); sc.add(m); const d = new T.Vector2(Math.sin(an), Math.cos(an)); U.uDir.value[i].set(d.x, d.y, wd, .42);
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(33 * 3), 3)); const ix = []; for (let k = 1; k < 32; k++) ix.push(0, k, k + 1); g.setIndex(ix); g.setAttribute('k', new T.Float32BufferAttribute([1, ...Array(32).fill(0)], 1));
    const beam = new T.Mesh(g, new T.ShaderMaterial({ transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { a: { value: 0 } }, vertexShader: 'attribute float k;varying float v;void main(){v=k;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying float v;uniform float a;void main(){gl_FragColor=vec4(vec3(.35,1.,.78)*(.10+.30*v)*a,1.);}' })); beam.frustumCulled = false; sc.add(beam);
    return { name, m, beam, d, wd, off, ph, p: new T.Vector3() }; });
  const above = (x, z, k, out) => { const r = Math.hypot(x, z), a = r / R, s = r ? Math.sin(a) / r : 0; return out.set(x * s * (R + k), Math.cos(a) * (R + k) - R, z * s * (R + k)); };
  function fly(t) { sats.forEach((s, i) => { const u = ((t / 30 + s.ph) % 1) * 38 - 19, nx = -s.d.y, nz = s.d.x, x = s.d.x * u + nx * s.off, z = s.d.y * u + nz * s.off; above(x, z, 4.7, s.p); s.m.position.copy(s.p); above(s.d.x * (u + .5) + nx * s.off, s.d.y * (u + .5) + nz * s.off, 4.7, Q); s.m.up.copy(normalAt(x, z)); s.m.lookAt(Q);
      const g = place(x, z, 0, Q), on = 1 - ss(9.5, 13, Math.abs(u)); U.uSat.value[i].set(g.x, g.z, on, 0); s.beam.material.uniforms.a.value = on; const a = s.beam.geometry.attributes.position; a.setXYZ(0, s.p.x, s.p.y - .16, s.p.z); for (let k = 0; k < 32; k++) { const c = (k / 31 * 2 - 1) * s.wd; place(x + nx * c, z + nz * c, .03, Q); a.setXYZ(k + 1, Q.x, Q.y, Q.z); } a.needsUpdate = true; }); }
  /* 选中一棵树时，连到常一起出现的树 */
  let arcs = null; const arcM = new T.MeshBasicMaterial({ color: '#ffe9a8', transparent: true, opacity: .8, blending: T.AdditiveBlending, depthWrite: false, fog: false });
  function link(i, near) { if (arcs) { sc.remove(arcs); arcs.children.forEach(m => m.geometry.dispose()); arcs = null; } if (i < 0) return; arcs = new T.Group(); const A = tip3(N[i]).clone(); for (const [j, , w] of near.slice(0, 14)) { if (w < 2) continue; const B = tip3(N[j]).clone(), m = A.clone().lerp(B, .5); m.y += .5 + A.distanceTo(B) * .22; arcs.add(new T.Mesh(new T.TubeGeometry(new T.QuadraticBezierCurve3(A, m, B), 26, .008 + Math.min(.022, w * .002), 5), arcM)); } sc.add(arcs); }
  const tip3 = o => Q.copy(o.p).addScaledVector(o.nor, o.size * o.v * .98);

  /* 状态：每个标签和每篇文献各有一个目标大小，慢慢长过去 */
  const st = { sel: -1, hov: -1, q: '', paper: null, grow: 1 }; let moving = true;
  N.forEach(o => { o.v = 0; o.to = 1; o.al = 0; o.dim = 0; }); P.forEach(p => { p.to = 1; });
  function years(a, b) { const n = N.map(() => 0); let k = 0; for (const p of P) { const on = a === null || p.y >= a && p.y <= b; p.to = on ? 1 : 0; if (on) { k++; for (const i of p.ids) n[i]++; } } N.forEach((o, i) => { o.nn = n[i]; o.to = n[i] ? Math.max(.24, Math.pow(n[i] / o.n, .45)) : 0; }); st.green = a === null ? 1 : Math.min(1, .12 + Math.pow(k / Math.max(1, P.length), .7)); moving = true; }
  years(null); U.uGreen.value = .1;
  const born = performance.now();
  function grow(dt, now) {
    U.uGreen.value += (st.green - U.uGreen.value) * Math.min(1, dt * 1.6); if (!moving) return; let mv = 0; const at = LEAF.map(() => 0), k = still ? 1 : Math.min(1, dt * 3.2);
    N.forEach((o, i) => { const wait = !still && now - born < 300 + Math.hypot(o.x, o.z) * 110, to = wait ? 0 : o.to, d = to - o.v; if (wait || Math.abs(d) > .002) mv = 1; o.v = Math.abs(d) < .002 ? to : o.v + d * k; const s = Math.max(1e-4, o.size * o.v); D.position.copy(o.p); D.quaternion.copy(o.q); D.scale.setScalar(s); D.updateMatrix(); const e = crowns[o.kind]; e.setMatrixAt(at[o.kind]++, D.matrix); trunks.setMatrixAt(i, D.matrix); });
    let b = 0; P.forEach((p, i) => { const wait = !still && now - born < 900 + Math.hypot(p.x, p.z) * 110, to = wait ? 0 : p.to, d = to - p.v; if (wait || Math.abs(d) > .002) mv = 1; p.v = Math.abs(d) < .002 ? to : p.v + d * k; const s = Math.max(1e-4, p.size * p.v); D.position.copy(p.p); D.quaternion.copy(p.q); D.scale.setScalar(s); D.updateMatrix(); sprigs.setMatrixAt(i, D.matrix); if (p.done) { D.position.y += s * 1.05; D.scale.setScalar(s * .75); D.updateMatrix(); blooms.setMatrixAt(b++, D.matrix); } });
    for (const e of [...crowns, trunks, sprigs, blooms]) e.instanceMatrix.needsUpdate = true; re.shadowMap.needsUpdate = true; moving = !!mv; if (!mv && st.sel >= 0) link(st.sel, N[st.sel].nb);
  }

  /* 镜头 */
  const HOME = { yaw: 2.82, pit: .36, d: 19, x: 0, y: 1.5, z: 0 }, eye = { ...HOME, d: still ? HOME.d : 34, pit: still ? HOME.pit : .95 }, goal = { ...HOME }; let W = 0, H = 0, px = 1, idle = 0, slow = 0;
  function look(dt) { const k = still ? 1 : 1 - Math.exp(-dt * 3.6); for (const n in goal) eye[n] += (goal[n] - eye[n]) * k; const c = Math.cos(eye.pit), f = W < 620 ? 1.75 : W / H < 1.35 ? 1.18 : 1, d = eye.d * f; cam.position.set(eye.x + Math.sin(eye.yaw) * c * d, eye.y + Math.sin(eye.pit) * d, eye.z + Math.cos(eye.yaw) * c * d); cam.lookAt(eye.x, eye.y, eye.z); cam.updateMatrixWorld(); }
  const S = new T.Vector3(), proj = v => { S.copy(v).project(cam); return [(S.x + 1) / 2 * W, (1 - S.y) / 2 * H, S.z]; };
  function focus(i) { if (i < 0) return; const o = N[i]; Object.assign(goal, { x: o.p.x, y: o.p.y + o.size * .45, z: o.p.z, d: 8.5 + o.size * 1.3, pit: .5 }); }
  const home = () => { goal.yaw = eye.yaw + Math.atan2(Math.sin(HOME.yaw - eye.yaw), Math.cos(HOME.yaw - eye.yaw)); for (const k of ['pit', 'd', 'x', 'y', 'z']) goal[k] = HOME[k]; };

  /* 标签文字：大的先放，放不下的淡出；离得近的树显示得更多 */
  function words(dt) {
    const r = px; c2.setTransform(r, 0, 0, r, 0, 0); c2.clearRect(0, 0, W, H); c2.textAlign = 'center'; c2.textBaseline = 'middle'; const act = st.hov >= 0 ? st.hov : st.sel, near = act >= 0 ? new Map(N[act].nb.map(x => [x[0], x[2]])) : null, q = st.q, box = [[0, 0, W, 56]];
    for (const o of N) { const t = tip3(o), a = proj(t), b = proj(o.p); o.sx = a[0]; o.sy = a[1]; o.bx = b[0]; o.by = b[1]; o.zz = a[2]; o.pr = o.rad * o.v * H / (2 * Math.tan(cam.fov * Math.PI / 360) * cam.position.distanceTo(o.p)); }
    const hit = o => q ? o.t.toLowerCase().includes(q) : near ? o.i === act || near.get(o.i) > 1 : false, rank = o => o.i === act ? 1e6 : (hit(o) ? 1e4 : 0) + o.n * (o.hand ? .5 : 1);
    for (const o of [...N].sort((a, b) => rank(b) - rank(a))) {
      const h = hit(o), fs = Math.min(18, 11.8 + Math.sqrt(o.n) * .8) + (o.i === act ? 2 : 0), y = o.sy - fs * .8 - 2; c2.font = `${o.n > 14 || o.i === act ? 700 : 600} ${fs}px Inter,"Microsoft YaHei",sans-serif`; o.tw ||= c2.measureText(o.t).width / fs; const w = o.tw * fs, b = [o.sx - w / 2 - 5, y - fs * .62, o.sx + w / 2 + 5, y + fs * .62];
      let on = o.v > .1 && o.zz < 1 && b[0] > 0 && b[2] < W && b[1] > 0 && b[3] < H - 30 && ((!near && !q) || h); if (on && o.i !== act && box.some(p => p[0] < b[2] && p[2] > b[0] && p[1] < b[3] && p[3] > b[1])) on = false; if (on) box.push(b);
      o.al += ((on ? 1 : 0) - o.al) * (still ? 1 : Math.min(1, dt * 7)); if (o.al < .02) continue; c2.globalAlpha = o.al; c2.lineJoin = 'round'; c2.lineWidth = 3.4; c2.strokeStyle = 'rgba(6,20,22,.78)'; c2.strokeText(o.t, o.sx, y); c2.fillStyle = o.i === act ? '#ffe39a' : '#f3f8ef'; c2.fillText(o.t, o.sx, y); }
    c2.font = '600 12px Inter,sans-serif'; for (const s of sats) { const a = proj(s.p); if (a[2] < 1 && s.beam.material.uniforms.a.value > .15 && a[1] > 60) { c2.globalAlpha = .85 * s.beam.material.uniforms.a.value; c2.fillStyle = '#bff5e2'; c2.fillText(s.name, a[0], a[1] - 20 * HOME.d / eye.d - 4); } }
    if (st.paper) { const p = st.paper, a = proj(p.p), t = p.title.length > 46 ? p.title.slice(0, 45) + '…' : p.title, s = [p.by, p.y || ''].filter(Boolean).join('，'); c2.globalAlpha = 1; c2.font = '600 13px Inter,"Microsoft YaHei",sans-serif'; const w = Math.max(c2.measureText(t).width, c2.measureText(s).width) + 24, x = clamp(a[0] - w / 2, 8, W - w - 8), y = a[1] > 130 ? a[1] - 66 : a[1] + 16; c2.fillStyle = 'rgba(9,28,30,.94)'; c2.beginPath(); c2.roundRect(x, y, w, 50, 8); c2.fill(); c2.textAlign = 'left'; c2.fillStyle = '#fff'; c2.fillText(t, x + 12, y + 17); c2.font = '12.5px Inter,"Microsoft YaHei",sans-serif'; c2.fillStyle = '#b9d2c8'; c2.fillText(s, x + 12, y + 35); c2.beginPath(); c2.arc(a[0], a[1], 7, 0, TAU); c2.lineWidth = 2; c2.strokeStyle = '#ffe39a'; c2.stroke(); }
    c2.globalAlpha = 1;
  }

  /* 鼠标 */
  const seg = (x, y, o) => { const dx = o.sx - o.bx, dy = o.sy - o.by, l = dx * dx + dy * dy || 1, t = clamp(((x - o.bx) * dx + (y - o.by) * dy) / l, 0, 1); return Math.hypot(x - o.bx - dx * t, y - o.by - dy * t); };
  function pick(e) { const b = top.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let i = -1, z = 9; for (const o of N) if (o.v > .1 && o.zz < z && (seg(x, y, o) < Math.max(7, o.pr * .8) || o.al > .5 && Math.abs(x - o.sx) < o.tw * 8 && Math.abs(y - o.sy + 12) < 11)) { z = o.zz; i = o.i; } if (i >= 0) return { i };
    let d = 9, p = null; for (const k of P) { if (k.v < .5) continue; const a = proj(k.p), q = Math.hypot(a[0] - x, a[1] - 4 - y); if (q < d && a[2] < 1) { d = q; p = k; } } return { i: -1, p }; }
  let drag = null, mvd = 0; const pts = new Map(); let gap = 0;
  top.onpointerdown = e => { pts.set(e.pointerId, e); drag = [e.clientX, e.clientY]; mvd = 0; gap = 0; top.setPointerCapture(e.pointerId); idle = 9; };
  top.onpointermove = e => { if (pts.has(e.pointerId)) { pts.set(e.pointerId, e); idle = 9; if (pts.size > 1) { const [a, b] = [...pts.values()], g = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY); if (gap) zoom(gap / g); gap = g; mvd = 9; return; } const dx = e.clientX - drag[0], dy = e.clientY - drag[1]; mvd += Math.hypot(dx, dy); drag = [e.clientX, e.clientY]; if (mvd > 4) { goal.yaw -= dx * .006; eye.yaw -= dx * .003; goal.pit = clamp(goal.pit + dy * .005, .13, 1.4); top.style.cursor = 'grabbing'; } return; }
    const h = pick(e); st.hov = h.i; st.paper = h.i < 0 ? h.p : null; top.style.cursor = h.i >= 0 || h.p ? 'pointer' : 'grab'; if (h.i >= 0 || h.p) idle = Math.max(idle, 2); onHover?.(h); };
  top.onpointerup = top.onpointercancel = e => { pts.delete(e.pointerId); gap = 0; top.style.cursor = 'grab'; if (e.type === 'pointerup' && mvd <= 4) { const h = pick(e); onPick(h.i >= 0 ? N[h.i].t : '', h.p || null); } };
  top.onpointerleave = () => { st.hov = -1; st.paper = null; };
  const zoom = f => { goal.d = clamp(goal.d * f, 4, 27); idle = 6; };
  top.onwheel = e => { e.preventDefault(); zoom(Math.exp(clamp(e.deltaY, -120, 120) * .0016)); };

  let run = 0, last = 0, ft = 0, ts = still ? 9 : 0;
  function frame(now) { if (!run) return; requestAnimationFrame(frame); if (document.hidden) { last = now; return; } if (now - last < 15) return; draw(now); }
  function draw(now) { const raw = last ? (now - last) / 1000 : .016, dt = Math.min(.08, raw); last = now; const b = top.parentElement?.getBoundingClientRect(); if (!b?.width) { run = 0; return; }
    if (Math.round(b.width) !== W || Math.round(b.height) !== H || api.px !== px) { W = Math.round(b.width); H = Math.round(b.height); px = api.px; re.setPixelRatio(px); re.setSize(W, H, false); U.uPx.value = px; top.width = W * px; top.height = H * px; cam.aspect = W / H; cam.updateProjectionMatrix(); }
    /* 显卡慢就降一点清晰度，保证转得动 */
    ft = ft ? ft * .95 + raw * .05 : raw; if (++slow > 90) { slow = 0; if (ft > .034 && api.px > .75) api.px = Math.max(.75, api.px - .35); }
    if (!still) { ts += dt; idle -= dt; if (idle < 0 && st.sel < 0) goal.yaw += dt * .035; } U.uTime.value = ts; fly(still ? 11.5 : ts + 9); clouds.forEach(s => { const u = s.userData; above(Math.cos(u.a + ts * .004) * u.r, Math.sin(u.a + ts * .004) * u.r, u.y, s.position); });
    grow(dt, now); look(dt); if (!api.quiet) re.render(sc, cam); words(dt); api.n++; }
  const api = { px: Math.min(1.75, devicePixelRatio || 1), n: 0, tags: N, papers: P, eye, goal, st, cv, top, proj, home, zoom, draw,
    mount(box) { box.querySelectorAll('.skw8').forEach(x => x.remove()); box.prepend(cv, top); W = 0; if (!run) { run = 1; last = 0; requestAnimationFrame(frame); } }, stop() { run = 0; },
    select(i, go = true) { st.sel = i; st.hov = -1; link(i, i < 0 ? [] : N[i].nb); if (i >= 0 && go) focus(i); if (i < 0 && go) home(); }, find(q) { st.q = q; }, years, stand(g) { const o = groups.find(x => x.g === g); if (o) { place(o.x, o.z, .7, Q); Object.assign(goal, { x: Q.x, y: Q.y, z: Q.z, d: 11, pit: .5 }); idle = 8; } },
    kill() { run = 0; re.dispose(); re.forceContextLoss(); cv.remove(); top.remove(); } };
  cv.addEventListener('webglcontextlost', () => { run = 0; o0.onLost?.(); });
  return api;
}
export { T, LEAF, crown, trunk, merge, satellite, scanned, noise2, ss, clamp };
