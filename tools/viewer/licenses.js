// 把打包进去的组件许可合成一份
const fs = require('fs'), path = require('path'), out = ['web/viewer/ 由以下组件打包而成（tools/viewer/build.sh）。各组件的许可：'];
for (const k of Object.keys(require('./package-lock.json').packages).filter(k => k && !/esbuild/.test(k)).sort()) {
  const d = path.join(__dirname, k), j = require(path.join(d, 'package.json')), f = fs.readdirSync(d).find(x => /^licen/i.test(x));
  out.push('\n' + '='.repeat(50) + `\n${j.name} ${j.version}，${j.license}\n`, f ? fs.readFileSync(path.join(d, f), 'utf8') : 'MIT License, Copyright (c) Julian Gruber');
}
fs.writeFileSync(path.join(__dirname, '../../web/viewer/LICENSES.txt'), out.join('\n'));
