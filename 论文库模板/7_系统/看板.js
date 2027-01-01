// 博士论文库的全部看板。用法：await dv.view("7_系统/看板", {看: "小节", 章: 4})
// 可用的“看”：节点 目录 小节 图 任务 提醒 数字 数字变更 图更新 文献 最近 体检
// 只读写本库文件；“图更新”另外只读取 [[设置]] 中写明的本地图片。

const SNAP = "7_系统/数字快照.json";
const STATES = ["未开始", "提纲", "素材齐", "初稿", "修改中", "定稿"];
const FIG = ["待制作", "待改编", "草稿", "已出图", "已定稿"];
const CHK = ["已核", "待核", "待结果"];
const META = new Set(["ci", "src", "chk", "used", "note"]);
const app = dv.app;
const mem = (window.__thesisView ??= {});
// 章的编号不变，次序会变；显示用的是笔记名里的“第 N 章”
const chNo = (c) => { const p = dv.pages('"2_章节"').where((p) => p.type === "章" && Number(p.chapter) === Number(c)).array()[0]; const m = p?.file.name.match(/^第(\d+)章/); return m ? Number(m[1]) : Number(c) ? 99 : 100; };
const chName = (c) => (chNo(c) < 99 ? `第 ${chNo(c)} 章` : "前置与附录");
const root = dv.container.createEl ? dv.container : dv.container;

// ---------- 小工具 ----------
const el = (tag, opt = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(opt)) {
    if (k === "cls") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== "") e.append(kid);
  return e;
};
const add = (...kids) => { for (const k of kids) root.append(k); };
const none = (t) => add(el("p", { cls: "tz-none", text: t }));
const link = (target, text, cls = "") => el("a", {
  cls: "internal-link " + cls, href: target, "data-href": target, text,
  onclick: (ev) => { ev.preventDefault(); ev.stopPropagation(); app.workspace.openLinkText(target, "", ev.ctrlKey || ev.metaKey); },
});
const table = (heads, rows, cls = "") => el("div", { cls: "tz-wrap" }, el("table", { cls: "tz-table " + cls },
  el("thead", {}, el("tr", {}, heads.map((h) => el("th", { text: h })))),
  el("tbody", {}, rows.map((r) => el("tr", { cls: r.cls ?? "" }, (r.cells ?? r).map((c) => el("td", {}, c ?? "")))))));

const field = (text, key) => {
  const m = text.match(new RegExp("[\\[(]" + key + "::[ \\t]*((?:[^()\\[\\]]|\\([^()]*\\)|\\[[^\\[\\]]*\\])*)[\\])]"));
  return m ? m[1].trim() : "";
};
const allFields = (text) => [...text.matchAll(/[\[(]([^\[\]():：\s]+)::[ \t]*((?:[^()\[\]]|\([^()]*\)|\[[^\[\]]*\])*)[\])]/g)].map((m) => [m[1], m[2].trim()]);
const plain = (t) => t.replace(/!?\[\[([^\]|]*)(?:\\?\|([^\]]*))?\]\]/g, (_, a, b) => b ?? a).replace(/\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)/g, "$1").replace(/[*`]/g, "").trim();
const stripFields = (t) => t.replace(/[\[(][^\[\]():：\s]+::[ \t]*(?:[^()\[\]]|\([^()]*\)|\[[^\[\]]*\])*[\])]/g, "").replace(/[ \t]+/g, " ").trim();

const today = (() => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); })();
const dueOf = (text) => {
  const m = text.match(/(?:due::\s*|📅\s*)(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (!m) return null;
  const t = Date.UTC(+m[1], m[2] - 1, +m[3]);
  return Number.isNaN(t) ? null : { t, days: Math.round((t - today) / 864e5), s: `${m[1]}-${m[2].padStart(2, "0")}-${m[3].padStart(2, "0")}` };
};
const dayText = (d) => (d.days < 0 ? `逾期 ${-d.days} 天` : d.days === 0 ? "今天" : `还有 ${d.days} 天`);

const live = (p) => !/^(6_存档|7_系统)\//.test(p.file.path);
const pages = () => dv.pages().where(live).array();
const inCh = (p, c) => c === undefined || Number(p.chapter) === Number(c);
// 所在标题取原文，保留“4-1”“3.3.2”这类编号
const headOf = (it) => {
  const hs = app.metadataCache.getCache?.(it.path)?.headings ?? [];
  let h = ""; for (const x of hs) if (x.position.start.line <= it.line) h = x.heading;
  return h || (it.section?.subpath ?? "");
};

// 把改动写回原来那一行。先核对原文，行号变了就在全文里找，找不到就不写。
async function rewrite(path, item, edit) {
  const file = app.vault.getAbstractFileByPath(path);
  if (!file) throw new Error("找不到文件 " + path);
  const first = item.text.split("\n")[0].trim();
  let done = false;
  await app.vault.process(file, (data) => {
    const lines = data.split("\n");
    let i = (lines[item.line] ?? "").includes(first) ? item.line : -1;
    if (i < 0) {
      const hit = lines.map((l, n) => (l.includes(first) ? n : -1)).filter((n) => n >= 0);
      if (hit.length === 1) i = hit[0];
    }
    if (i < 0) return data;
    const next = edit(lines[i]);
    if (next === lines[i]) return data;
    lines[i] = next; done = true;
    return lines.join("\n");
  });
  if (!done) throw new Error("原文已变动，没有写入。请切换页面后再试");
}
const setField = (key, value) => (line) => line.replace(new RegExp("([\\[(]" + key + "::[ \\t]*)[^()\\[\\]]*([\\])])"), (_, a, b) => a + value + b);

function picker(options, value, save) {
  const bad = !options.includes(value);
  const s = el("select", { cls: "dropdown tz-pick" + (bad ? " tz-bad" : "") },
    (bad ? [value || "（空）", ...options] : options).map((o) => { const e = el("option", { text: o, value: o }); if (o === (value || "（空）")) e.selected = true; return e; }));
  s.dataset.state = value;
  s.addEventListener("change", async () => {
    const old = s.dataset.state; s.disabled = true;
    try { await save(s.value); s.dataset.state = s.value; s.classList.remove("tz-bad"); s.title = "已保存"; }
    catch (e) { s.value = old; s.title = e.message; s.after(el("span", { cls: "tz-err", text: " " + e.message })); }
    s.disabled = false;
  });
  return s;
}

// ---------- 读取内容 ----------
const val0 = (t) => t.replace(/`=\s*\[\[([^\]|]+)\]\]\.([^\s`]+)`/g, (_, a, b) => String(dv.page(a)?.[b] ?? "？"));
const sections = (c) => pages().filter((p) => p.type === "章" && inCh(p, c)).flatMap((p) => {
  const l = p.file.lists.array().filter((l) => field(l.text, "sec")).sort((a, b) => a.line - b.line).map((l) => {
    const [name, ...rest] = stripFields(l.text.split("\n")[0]).split(" — "), sec = field(l.text, "sec");
    return { p, item: l, sec, sub: sec.split(".").length > 2, state: field(l.text, "state"), name: plain(val0(name)), note: plain(val0(rest.join(" — "))) };
  });
  for (const s of l) s.kids = l.filter((x) => x.sub && x.sec.startsWith(s.sec + "."));
  return l;
});
const figures = (c) => pages().filter((p) => ["章", "图表"].includes(p.type) && inCh(p, c)).flatMap((p) =>
  p.file.lists.array().filter((l) => field(l.text, "fig")).map((l) => {
    const id = field(l.text, "fig"), h = headOf(l);
    const name = p.type === "图表" && h.startsWith(id) ? h.replace(id, "").trim() : plain(stripFields(l.text.split("\n")[0])).replace(/[，。；：\s]+$/, "");
    return { p, item: l, id, name, head: h, state: field(l.text, "state"), pub: field(l.text, "pub"), img: field(l.text, "img"), local: field(l.text, "local"), script: field(l.text, "script") };
  })).sort((a, b) => chNo(a.p.chapter) - chNo(b.p.chapter) || /附图$/.test(a.p.file.name) - /附图$/.test(b.p.file.name) || a.item.line - b.item.line);
const numbers = () => pages().filter((p) => ["章", "数字"].includes(p.type)).flatMap((p) =>
  p.file.lists.array().filter((l) => /[\[(]chk::/.test(l.text)).map((l) => {
    const t = l.text.split("\n")[0], main = allFields(t).find(([k]) => !META.has(k)) ?? ["", ""];
    return { p, item: l, key: main[0], value: main[1], id: p.file.name + "#" + main[0], name: plain(t.split(/[：:]?\s*[\[(][^\[\]():：\s]+::/)[0]), group: headOf(l),
      ci: field(t, "ci"), src: field(t, "src"), chk: field(t, "chk"), used: field(t, "used") };
  }));
const tasks = () => pages().flatMap((p) => p.file.tasks.array().filter((t) => !t.completed && t.status !== "-").map((t) => ({
  p, item: t, due: dueOf(t.text), key: /key::\s*true/.test(t.text), name: plain(stripFields(t.text.split("\n")[0])).replace(/📅.*$/, "").trim(), head: headOf(t),
}))).filter((t) => t.name);
const imgFile = (name) => app.metadataCache.getFirstLinkpathDest(name, "");
const goto = (p, head) => p.file.path + (head ? "#" + head.replace(/[#|^:%\[\]\\]/g, " ") : "");
const readSnap = async () => { try { return JSON.parse(await app.vault.adapter.read(SNAP)); } catch { return {}; } };
const changedNumbers = async () => {
  const s = await readSnap();
  return numbers().filter((n) => n.key && n.value && !n.value.includes("【待")).filter((n) => !s[n.id] || s[n.id].值 !== n.value || (s[n.id].区间 ?? "") !== n.ci).map((n) => ({ ...n, old: s[n.id] }));
};
const byDue = (a, b) => (a.due?.t ?? 9e15) - (b.due?.t ?? 9e15);

// ---------- 各个看板 ----------
const V = {
  节点() {
    const list = tasks().filter((t) => t.key && t.due).sort(byDue).slice(0, 4);
    if (!list.length) return none("没有未完成的里程碑。");
    add(el("div", { cls: "tz-cards" }, list.map((t) => el("div", { cls: "tz-card" + (t.due.days < 0 ? " tz-late" : t.due.days <= 14 ? " tz-soon" : "") },
      el("div", { cls: "tz-days", text: t.due.days < 0 ? `逾期 ${-t.due.days} 天` : t.due.days === 0 ? "今天" : `${t.due.days} 天` }),
      link(goto(t.p, t.head), t.name), el("div", { cls: "tz-sub", text: t.due.s })))));
  },

  // 目录：章 → 节
  目录() {
    const CHS = [...new Set(pages().filter((p) => p.type === "章").map((p) => Number(p.chapter)))].sort((a, b) => chNo(a) - chNo(b)), PART = [["正文", CHS.filter((c) => c)], ["前置与附录", CHS.filter((c) => !c)]];
    const val = (s) => (s.kids.length ? s.kids.reduce((a, k) => a + val(k), 0) / s.kids.length : Math.max(0, STATES.indexOf(s.state)));
    const score = (all) => { const ss = all.filter((s) => !s.sub); return ss.length ? Math.round((ss.reduce((a, s) => a + val(s), 0) / ss.length / (STATES.length - 1)) * 100) : 0; };
    const bar = (v) => el("div", { cls: "tz-bar", title: v + "%" }, el("div", { style: `width:${v}%` }), el("span", { text: v + "%" }));
    const chs = pages().filter((p) => p.type === "章");
    add(el("div", { cls: "tz-tree" }, PART.map(([name, list]) => el("div", { cls: "tz-part" }, el("div", { cls: "tz-partname", text: name }),
      list.map((c) => chs.find((p) => Number(p.chapter) === c)).filter(Boolean).map((p) => {
        const ss = sections(p.chapter), id = "dir" + p.chapter;
        const more = pages().filter((q) => ["数字", "图表"].includes(q.type) && q.chapter === p.chapter).sort((a, b) => a.file.name.localeCompare(b.file.name, "zh-CN"));
        const d = el("details", { cls: "tz-ch" }, el("summary", {}, el("span", { cls: "tz-chname" }, link(p.file.path, p.file.name)), bar(score(ss))),
          el("ul", { cls: "tz-secs" }, ss.map((s) => el("li", { style: s.sub ? "padding-left:1.6em" : undefined }, el("span", { text: `${s.sec}　${s.name}` }), el("span", { cls: "tz-tag", "data-state": s.state, text: s.state })))),
          more.length ? el("div", { cls: "tz-more" }, more.map((q) => link(q.file.path, q.file.name.replace(/^第\d+章\s*/, "")))) : "");
        d.open = !!mem[id]; d.addEventListener("toggle", () => { mem[id] = d.open; });
        return d;
      })))));
  },

  小节() {
    const list = sections(input.章);
    if (!list.length) return none("本章还没有登记小节。");
    add(table(["节", "标题与要点", "状态"], list.map((s) => [s.sec, el("div", { style: s.sub ? "padding-left:1.6em" : undefined }, el(s.sub ? "span" : "strong", { text: s.name }), s.note ? el("div", { cls: "tz-sub", text: s.note }) : ""),
      s.kids.length ? el("span", { cls: "tz-tag", text: s.state, title: "由三级小节决定" }) : picker(STATES, s.state, (v) => rewrite(s.p.file.path, s.item, setField("state", v)))])));
  },

  图() {
    const here = dv.current()?.file?.path, all = input.章 === undefined;
    const list = figures(input.章).filter((f) => all || f.p.file.path === here);
    if (!list.length) return none("还没有登记图表。");
    if (all) add(el("p", { text: FIG.map((s) => `${s} ${list.filter((f) => f.state === s).length}`).join("　") }));
    const block = (fs) => table(["编号", "标题", "期刊图号", "状态"], fs.map((f) => [link(goto(f.p, f.p.type === "图表" ? f.head : f.head), f.id), f.name, f.pub || "—", picker(FIG, f.state, (v) => rewrite(f.p.file.path, f.item, setField("state", v)))]));
    if (!all) return add(block(list));
    for (const c of [...new Set(list.map((f) => f.p.chapter))].sort((a, b) => chNo(a) - chNo(b))) {
      const fs = list.filter((f) => f.p.chapter === c), main = fs.filter((f) => !f.id.startsWith("附")), sup = fs.filter((f) => f.id.startsWith("附"));
      add(fold("fig" + c, `${chName(c)}（${fs.length}）`, () => (sup.length ? el("div", { cls: "tz-in" }, fold("figm" + c, `正文图（${main.length}）`, () => block(main)), fold("figs" + c, `附图（${sup.length}）`, () => block(sup))) : block(main))));
    }
  },

  任务() {
    const limit = input.天 ?? 21, every = limit >= 9999;
    let list = tasks().filter((t) => (every ? !t.p.file.path.startsWith("5_收集箱/") : t.due && t.due.days <= limit)).sort(byDue);
    if (!list.length) return none(`未来 ${limit} 天没有到期任务。`);
    const row = (t) => {
      const box = el("input", { type: "checkbox", cls: "task-list-item-checkbox", "aria-label": "完成" });
      box.addEventListener("change", async () => {
        try { await rewrite(t.p.file.path, t.item, (l) => l.replace(/^(\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+)\[.\]/, "$1[x]")); box.disabled = true; box.closest("tr").classList.add("tz-done"); }
        catch (e) { box.checked = false; box.after(el("span", { cls: "tz-err", text: e.message })); }
      });
      return { cls: t.due?.days < 0 ? "tz-lateRow" : "", cells: [box, t.key ? el("strong", { text: t.name }) : t.name, t.due ? el("span", { cls: t.due.days < 0 ? "tz-err" : "", text: `${t.due.s}　${dayText(t.due)}` }) : "未定日期", link(goto(t.p, t.head), t.p.file.name)] };
    };
    const tab = (l) => table(["", "任务", "日期", "在哪一页"], l.map(row));
    if (!every) return add(tab(list));
    const G = [["已逾期", (d) => d < 0], ["两周内", (d) => d >= 0 && d <= 14], ["两个月内", (d) => d > 14 && d <= 60], ["更晚", (d) => d > 60]];
    for (const [n, f] of G) { const l = list.filter((t) => t.due && f(t.due.days)); if (l.length) add(fold("task" + n, `${n}（${l.length}）`, () => tab(l), n === "已逾期" || n === "两周内")); }
    const l = list.filter((t) => !t.due); if (l.length) add(fold("task0", `未定日期（${l.length}）`, () => tab(l)));
  },

  async 提醒() {
    const out = [], ns = numbers(), ch = await changedNumbers();
    const inbox = pages().filter((p) => p.file.path.startsWith("5_收集箱/")).flatMap((p) => p.file.tasks.array().filter((t) => !t.completed && !t.text.includes("示例")));
    const todo = pages().filter((p) => ["导师意见", "审稿意见"].includes(p.type) && p.status === "未处理");
    const wait = ns.filter((n) => n.chk === "待核").length, issues = (await check()).flatMap((g) => (g.info ? [] : g.items)).length;
    if (ch.length) out.push([`${ch.length} 个数字改过，还没同步到 Word`, link("3_资料/全部数字与同步.md", "去处理")]);
    if (wait) out.push([`${wait} 个数字待核`, link("3_资料/全部数字与同步.md", "查看")]);
    if (todo.length) out.push([`${todo.length} 份意见未处理`, link(todo[0].file.path, "打开")]);
    if (inbox.length) out.push([`收集箱有 ${inbox.length} 条未整理`, link("5_收集箱/收集箱.md", "整理")]);
    if (issues) out.push([`库体检发现 ${issues} 处问题`, link("7_系统/库体检.md", "查看")]);
    if (!out.length) return none("没有需要处理的事项。");
    add(el("ul", { cls: "tz-list" }, out.map(([t, a]) => el("li", {}, t + "　", a))));
  },

  数字() {
    let list = numbers().filter((n) => inCh(n.p, input.章) && (!input.组 || n.group === input.组)); const todoOnly = input.只看 === "待处理";
    if (todoOnly) list = list.filter((n) => n.chk !== "已核");
    if (!list.length) return none("全部数字都已核对。");
    const rows = (ns) => table(["内容", "数值", "区间", "来源", "用在", "核对"], ns.map((n) => [link(goto(n.p, n.group), n.name), el("strong", { text: n.value, title: "代号 " + n.key }), n.ci || "", n.src, n.used, picker(CHK, n.chk, (v) => rewrite(n.p.file.path, n.item, setField("chk", v)))]));
    if (todoOnly || input.组) return add(rows(list));
    const box = el("div");
    const draw = (q) => {
      const hit = list.filter((n) => !q || [n.name, n.value, n.src, n.used, n.key].join(" ").toLowerCase().includes(q.toLowerCase()));
      box.replaceChildren(...[...new Set(hit.map((n) => n.p.chapter))].sort((a, b) => chNo(a) - chNo(b)).map((c) => {
        const cs = hit.filter((n) => n.p.chapter === c);
        return fold("num" + c, `${chName(c)}（${cs.length}）`, () => el("div", { cls: "tz-in" }, [...new Set(cs.map((n) => n.group))].map((g) => {
          const ns = cs.filter((n) => n.group === g);
          return fold("num" + c + g, `${g}（${ns.length}）`, () => rows(ns), !!q);
        })), !!q);
      }));
      if (!hit.length) box.append(el("p", { cls: "tz-none", text: "没有找到。" }));
    };
    add(search("num", "按内容、数值、来源或使用位置筛选", draw), box);
  },

  async 数字变更() {
    const list = await changedNumbers(), snap = await readSnap();
    const gone = Object.keys(snap).filter((k) => !numbers().some((n) => n.id === k));
    const save = async (ns, tr) => {
      const s = await readSnap(), d = new Date();
      const day = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      for (const n of ns) s[n.id] = { 值: n.value, 区间: n.ci, 日期: day };
      await app.vault.adapter.write(SNAP, JSON.stringify(s, null, 1));
      tr.forEach((r) => r.remove());
    };
    if (!list.length) none("数字与上次同步时一致。");
    else {
      const t = table(["内容", "原来", "现在", "Word 中的位置", ""], list.map((n) => [link(goto(n.p, n.group), n.name), n.old ? n.old.值 + (n.old.区间 ? `（${n.old.区间}）` : "") : "新增", el("strong", { text: n.value + (n.ci ? `（${n.ci}）` : "") }), n.used || "未填",
        el("button", { text: "已同步到 Word", onclick: (e) => save([n], [e.target.closest("tr")]) })]));
      add(t); if (list.length > 1) add(el("button", { text: "全部标为已同步", onclick: (e) => { save(list, [...t.querySelectorAll("tbody tr")]); e.target.remove(); } }));
    }
    if (gone.length) add(el("p", { cls: "tz-err", text: "以下数字的代号被删除或改名，引用它的地方会断开：" + gone.join("，") }));
  },

  async 图更新() {
    const req = window.require, base = String(dv.page("7_系统/设置")?.项目路径 ?? "").trim();
    let fs, path;
    try { fs = req("fs"); path = req("path"); } catch { return none("这一功能只在电脑版 Obsidian 中可用。"); }
    if (!base || !fs.existsSync(base)) return add(el("p", {}, `找不到本地项目文件夹 ${base || "（未填写）"}。请到 `, link("7_系统/设置.md", "设置"), " 修改。"));
    const list = figures().filter((f) => f.local && f.img), st = { new: [], miss: [], same: 0 };
    for (const f of list) {
      const src = path.join(base, ...f.local.split(/[\\/]/)), dst = imgFile(f.img)?.path;
      if (!dst || !fs.existsSync(src)) { st.miss.push({ ...f, src }); continue; }
      const a = fs.statSync(src), b = await app.vault.adapter.stat(dst);
      let same = b && a.size === b.size;
      if (same && a.mtimeMs > b.mtime) same = Buffer.compare(fs.readFileSync(src), Buffer.from(await app.vault.adapter.readBinary(dst))) === 0;
      if (same) st.same++; else st.new.push({ ...f, src, dst, when: new Date(a.mtimeMs) });
    }
    const copy = async (f) => { const b = fs.readFileSync(f.src); await app.vault.adapter.writeBinary(f.dst, b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); };
    add(el("p", { text: `与本地一致 ${st.same} 张，有新版本 ${st.new.length} 张，本地没找到 ${st.miss.length} 张。` }));
    if (st.new.length) {
      const btns = [];
      const run = (f, b) => async () => { b.disabled = true; try { await copy(f); b.textContent = "已更新"; } catch (e) { b.textContent = "失败"; b.title = e.message; b.disabled = false; } };
      add(table(["图", "标题", "本地修改时间", ""], st.new.map((f) => { const b = el("button", { text: "更新" }); const go = run(f, b); b.addEventListener("click", go); btns.push(go); return [link(goto(f.p, f.head), f.id), f.name, f.when.toLocaleString("zh-CN", { hour12: false }), b]; })));
      add(el("button", { text: "全部更新", onclick: async (e) => { e.target.disabled = true; for (const go of btns) await go(); e.target.textContent = "已全部更新"; } }));
    }
    if (st.miss.length) add(fold("figmiss", `本地没找到的 ${st.miss.length} 张`, () => el("ul", {}, st.miss.map((f) => el("li", { text: `${f.id}　${f.src}` })))));
  },

  文献() {
    const list = pages().filter((p) => p.type === "文献").sort((a, b) => a.file.name.localeCompare(b.file.name));
    const names = [...[...new Set(pages().filter((p) => p.type === "章" && Number(p.chapter)).map((p) => Number(p.chapter)))].sort((a, b) => chNo(a) - chNo(b)).map((c) => [c, chName(c)]), ["旧方案", "只在旧框架中用到"]];
    const inC = (p, c) => [p.chapters ?? []].flat().flatMap((x) => (x?.array ? x.array() : [x])).some((x) => String(x) === String(c));
    const rows = (ps) => table(["文献", "题目", "年", "阅读"], ps.map((p) => [link(p.file.path, (p.core ? "★ " : "") + p.file.name), el("span", {}, p.title ?? "", /待/.test(p.status ?? "") ? el("span", { cls: "tz-err", text: "　" + p.status }) : ""), String(p.year ?? ""),
      picker(["未读", "在读", "已读"], p.read ?? "未读", (v) => app.fileManager.processFrontMatter(app.vault.getAbstractFileByPath(p.file.path), (fm) => { fm.read = v; }))]));
    const box = el("div");
    const draw = (q) => {
      const hit = list.filter((p) => !q || [p.file.name, p.title, p.authors, p.journal, p.year].join(" ").toLowerCase().includes(q.toLowerCase()));
      if (q) return box.replaceChildren(hit.length ? rows(hit) : el("p", { cls: "tz-none", text: "没有找到。" }));
      box.replaceChildren(...names.map(([c, n]) => { const ps = hit.filter((p) => inC(p, c)); return ps.length ? fold("lit" + c, `${n}（${ps.length}）`, () => rows(ps)) : ""; }).filter(Boolean));
    };
    add(el("p", { cls: "tz-sub", text: `共 ${list.length} 篇，★ 为核心文献。` }), search("lit", "按作者、题目、期刊、年份搜索", draw), box);
  },

  最近() {
    const list = pages().filter((p) => p.type !== "文献" && !["首页", "使用说明", "旧内容去向"].includes(p.file.name)).sort((a, b) => b.file.mtime - a.file.mtime).slice(0, input.数 ?? 8);
    add(table(["笔记", "修改时间"], list.map((p) => [link(p.file.path, p.file.name), p.file.mtime.toFormat("MM-dd HH:mm")])));
  },

  async 体检() {
    for (const g of await check()) {
      add(el("h3", { text: `${g.name}（${g.items.length}）` }));
      if (!g.items.length) add(el("p", { cls: "tz-none", text: "没有问题。" }));
      else add(el("ul", { cls: "tz-list" }, g.items.map(([p, t]) => el("li", {}, link(p, p.split("/").pop().replace(/\.md$/, "")), "　" + t))));
    }
  },
};

function fold(id, title, body, open = false) {
  const d = el("details", { cls: "tz-fold" }, el("summary", { text: title }));
  let drawn = false; const draw = () => { if (!drawn) { d.append(body()); drawn = true; } };
  if (mem["f_" + id] ?? open) { d.open = true; draw(); }
  d.addEventListener("toggle", () => { mem["f_" + id] = d.open; if (d.open) draw(); });
  return d;
}
function search(id, hint, draw) {
  const i = el("input", { type: "search", placeholder: hint, cls: "tz-search" });
  i.value = mem["s_" + id] ?? ""; i.addEventListener("input", () => { mem["s_" + id] = i.value; draw(i.value.trim()); });
  draw(i.value.trim()); return i;
}

async function check() {
  const ps = pages(), G = [], g = (name, items, info) => G.push({ name, items, info });
  const un = app.metadataCache.unresolvedLinks ?? {};
  g("断开的链接", Object.entries(un).filter(([p]) => !/^(6_存档|7_系统)\//.test(p)).flatMap(([p, l]) => Object.keys(l).map((t) => [p, "链接到不存在的“" + t + "”"])));
  const refs = [], hold = [];
  for (const p of ps.filter((p) => p.type !== "文献")) {
    const t = await dv.io.load(p.file.path);
    if (t && p.file.name !== "使用说明") for (const m of t.matchAll(/`=\s*\[\[([^\]|]+)\]\]\.([^\s`]+)`/g)) { const q = dv.page(m[1]); if (!q || q[m[2]] === undefined) refs.push([p.file.path, `引用的“${m[1]}”中没有 ${m[2]}`]); }
    const k = (t?.match(/【待[^】]*】/g) ?? []).length; if (k) hold.push([p.file.path, k + " 处待填"]);
  }
  g("断开的数字引用", refs);
  const ns = numbers(), bad = [];
  for (const n of ns) {
    if (!n.key || !n.value) bad.push([n.p.file.path, `“${n.name}”没有代号或数值`]);
    if (!CHK.includes(n.chk)) bad.push([n.p.file.path, `“${n.name}”的核对状态写成了“${n.chk}”`]);
    if (n.chk !== "待结果" && !n.src) bad.push([n.p.file.path, `“${n.name}”没有来源`]);
    if (n.key && ns.filter((m) => m.id === n.id).length > 1) bad.push([n.p.file.path, `代号 ${n.key} 重复`]);
  }
  for (const s of sections()) if (!STATES.includes(s.state)) bad.push([s.p.file.path, `${s.sec} 的状态写成了“${s.state}”`]);
  for (const f of figures()) {
    if (!FIG.includes(f.state)) bad.push([f.p.file.path, `${f.id} 的状态写成了“${f.state}”`]);
    if (f.img && !imgFile(f.img)) bad.push([f.p.file.path, `${f.id} 的图片 ${f.img} 不存在`]);
  }
  for (const t of tasks()) if (/due::/.test(t.item.text) && !t.due) bad.push([t.p.file.path, `任务“${t.name}”的日期写法不对，应为 2027-01-15`]);
  g("写错或缺少的字段", bad);
  g("文献信息不全", ps.filter((p) => p.type === "文献" && /待/.test(p.status ?? "")).map((p) => [p.file.path, p.status]), true);
  g("待填的占位", hold, true);
  return G;
}

try {
  const f = V[input?.看];
  if (f) await f(); else none("没有这个看板：" + (input?.看 ?? "（未填写）"));
} catch (e) { add(el("p", { cls: "tz-err", text: "看板出错：" + e.message })); console.error(e); }
