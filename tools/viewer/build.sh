#!/bin/sh
# 重新生成 web/viewer/ 里的编辑器和文档预览。需要 node 和 npm；只有改了这个文件夹里的 .js 或升级组件时才用
set -e
cd "$(dirname "$0")"
npm ci --silent --ignore-scripts --no-audit --no-fund
npx esbuild editor.js docs.js --bundle --minify --format=esm --target=chrome120 --charset=utf8 --legal-comments=none --log-level=warning --outdir=../../web/viewer
node licenses.js
