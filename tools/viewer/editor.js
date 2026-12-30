// 文字和代码的编辑器：CodeMirror 6。改完运行 sh tools/viewer/build.sh
import {EditorState, Compartment} from '@codemirror/state';
import {EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, highlightSpecialChars, drawSelection, dropCursor, rectangularSelection} from '@codemirror/view';
import {defaultKeymap, history, historyKeymap, indentWithTab} from '@codemirror/commands';
import {StreamLanguage, syntaxHighlighting, HighlightStyle, indentUnit, indentOnInput, bracketMatching, foldGutter, foldKeymap} from '@codemirror/language';
import {search, searchKeymap, highlightSelectionMatches} from '@codemirror/search';
import {tags as t} from '@lezer/highlight';
import {python} from '@codemirror/lang-python';
import {javascript} from '@codemirror/lang-javascript';
import {json} from '@codemirror/lang-json';
import {markdown, markdownLanguage} from '@codemirror/lang-markdown';
import {html} from '@codemirror/lang-html';
import {css} from '@codemirror/lang-css';
import {r} from '@codemirror/legacy-modes/mode/r';
import {stex} from '@codemirror/legacy-modes/mode/stex';
import {octave} from '@codemirror/legacy-modes/mode/octave';
import {julia} from '@codemirror/legacy-modes/mode/julia';
import {shell} from '@codemirror/legacy-modes/mode/shell';
import {powerShell} from '@codemirror/legacy-modes/mode/powershell';
import {yaml} from '@codemirror/legacy-modes/mode/yaml';
import {toml} from '@codemirror/legacy-modes/mode/toml';
import {properties} from '@codemirror/legacy-modes/mode/properties';
import {xml} from '@codemirror/legacy-modes/mode/xml';
import {standardSQL} from '@codemirror/legacy-modes/mode/sql';
import {c, cpp, java} from '@codemirror/legacy-modes/mode/clike';
import {fortran} from '@codemirror/legacy-modes/mode/fortran';

const S = m => () => StreamLanguage.define(m), js = o => () => javascript(o), L = {
  py: python, pyw: python, pyi: python, js: js(), mjs: js(), cjs: js(), jsx: js({jsx: true}), ts: js({typescript: true}), tsx: js({jsx: true, typescript: true}), json, geojson: json, ipynb: json,
  md: () => markdown({base: markdownLanguage}), markdown: () => markdown({base: markdownLanguage}), rmd: () => markdown({base: markdownLanguage}), qmd: () => markdown({base: markdownLanguage}),
  html, htm: html, css, scss: css, r: S(r), tex: S(stex), sty: S(stex), cls: S(stex), bib: S(stex), m: S(octave), jl: S(julia), sh: S(shell), bash: S(shell), ps1: S(powerShell),
  yaml: S(yaml), yml: S(yaml), toml: S(toml), ini: S(properties), cfg: S(properties), conf: S(properties), env: S(properties), properties: S(properties), xml: S(xml), svg: S(xml), sql: S(standardSQL),
  c: S(c), h: S(c), cpp: S(cpp), hpp: S(cpp), cc: S(cpp), java: S(java), f: S(fortran), f90: S(fortran), for: S(fortran)};
const hl = HighlightStyle.define([
  {tag: [t.keyword, t.modifier, t.controlKeyword, t.operatorKeyword], color: 'var(--ck)'}, {tag: [t.string, t.special(t.string), t.regexp], color: 'var(--cs)'},
  {tag: [t.comment, t.meta], color: 'var(--cc)'}, {tag: [t.number, t.bool, t.null, t.atom], color: 'var(--cn)'},
  {tag: [t.function(t.variableName), t.function(t.propertyName), t.definition(t.function(t.variableName))], color: 'var(--cf)'}, {tag: [t.typeName, t.className, t.tagName, t.namespace], color: 'var(--ct)'},
  {tag: [t.propertyName, t.attributeName], color: 'var(--cp)'}, {tag: t.heading, fontWeight: '700', color: 'var(--ck)'}, {tag: t.strong, fontWeight: '700'}, {tag: t.emphasis, fontStyle: 'italic'},
  {tag: [t.link, t.url], color: 'var(--cf)'}, {tag: t.invalid, color: 'var(--hot)'}]);
const zh = {Find: '查找', Replace: '替换为', next: '下一个', previous: '上一个', all: '全选', 'match case': '区分大小写', regexp: '正则', 'by word': '全词', replace: '替换', 'replace all': '全部替换', close: '关闭',
  'Go to line': '跳到行', go: '跳转', 'current match': '当前匹配', 'replaced $ matches': '已替换 $ 处', 'replaced match on line $': '已替换第 $ 行', 'on line': '所在行', 'Folded lines': '已折叠', 'Unfolded lines': '已展开', unfold: '展开', 'Fold line': '折叠', 'Unfold line': '展开', 'folded code': '已折叠的代码', to: '到'};

export function open(box, {text, ext, readOnly, wrap, change, save}) {
  const lang = L[ext], W = new Compartment(), tab = /^( {2,8}|\t)\S/m.exec(text)?.[1];
  const view = new EditorView({parent: box, state: EditorState.create({doc: text, extensions: [
    lineNumbers(), highlightActiveLineGutter(), highlightSpecialChars(), history(), foldGutter(), drawSelection(), dropCursor(), indentOnInput(), bracketMatching(), rectangularSelection(),
    highlightActiveLine(), highlightSelectionMatches(), search({top: true}), EditorState.phrases.of(zh), syntaxHighlighting(hl), W.of(wrap ? EditorView.lineWrapping : []),
    indentUnit.of(tab || (/^(py|m|jl|java|c|cpp)/.test(ext) ? '    ' : '  ')), EditorState.tabSize.of(4), EditorState.readOnly.of(!!readOnly), lang ? lang() : [],
    keymap.of([{key: 'Mod-s', preventDefault: true, run: () => (save?.(), true)}, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...foldKeymap, indentWithTab]),
    EditorView.contentAttributes.of({'aria-label': '文件内容', spellcheck: 'false'}), EditorView.updateListener.of(u => u.docChanged && change?.())]})});
  return {text: () => view.state.doc.toString(), wrap: v => view.dispatch({effects: W.reconfigure(v ? EditorView.lineWrapping : [])}), focus: () => view.focus(), close: () => view.destroy(),
    goto: n => {const l = view.state.doc.line(Math.min(Math.max(n, 1), view.state.doc.lines)); view.dispatch({selection: {anchor: l.from}, scrollIntoView: true})}};
}
