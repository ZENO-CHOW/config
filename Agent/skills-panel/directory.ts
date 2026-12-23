interface Skill {
    id: string; name: string; category: string; icon: string; tags: string;
    brief: string; input: string; output: string; example: string;
    description: string; display: string; short: string;
}

function el<T extends HTMLElement = HTMLElement>(selector: string): T {
    const node = document.querySelector<T>(selector);
    if (!node) throw Error(selector);
    return node;
}
const select = (id: string) => el<HTMLSelectElement>("#" + id);
const button = (id: string) => el<HTMLButtonElement>("#" + id);
const input = (id: string) => el<HTMLInputElement>("#" + id);
const skills: Skill[] = JSON.parse(el("#catalog").textContent!);
const byId = new Map(skills.map(s => [s.id, s]));
const flows = ["html-flowchart", "business-flowchart-design"];
const compareEnabled = flows.every(id => byId.has(id));
const q = input("q"), agent = select("agent"), installed = select("installed");
const methodFilter = select("method");
const scopeFilter = select("scope");
const scopes = {user:"用户级",repo:"仓库级",unknown:"范围待核对"};
const category = select("category"), tag = select("tag");
const details = el<HTMLDialogElement>("dialog");
const stack: string[] = [];
const storageKey = "config.skills-panel.favorites.v1";
const stars = new Set<string>();
let only = false, persistent = true;

function escapeText(text: string): string {
    return text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function icon(key: string): string {
    return `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"
        stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`;
}
function tile(s: Skill): string {
    const colors = [["#087764","#def5ed"],["#3860b1","#e7efff"],["#6d50b2","#f0eaff"],["#a15b16","#fdf0de"]];
    const [a,b] = colors[skills.indexOf(s) % colors.length];
    return `<div class="tile" style="--ico:${a};--wash:${b}">${icon(s.icon)}</div>`;
}
function star(s: Skill): string {
    const on = stars.has(s.id);
    return `<button class="fav" data-star="${s.id}" aria-pressed="${on}" aria-label="${on?"取消收藏":"收藏"}${escapeText(s.name)}">${icon("star")}</button>`;
}
function toggleFavorite(id: string): void {
    if (stars.has(id)) stars.delete(id);
    else stars.add(id);
    try { localStorage.setItem(storageKey, JSON.stringify([...stars])); }
    catch { persistent = false; }
    render();
    if (details.open) {
        const b = el("dialog .fav");
        b.outerHTML = star(byId.get(id)!);
        el("dialog .fav").focus();
    } else document.querySelector<HTMLElement>(`article [data-star="${id}"]`)?.focus({preventScroll:true});
}
function normalize(text: string): string {
    return text.toLowerCase().replace(/[\s_\-，。？?、！“”]/g, "").replace(/^(?:请|帮我|我要|我想|想要|一下)+/, "");
}
function score(s: Skill, query: string): number {
    const term = normalize(query);
    if (!term) return 1;
    const names = [s.id,s.name,s.display].map(normalize);
    if (names.includes(term)) return 100;
    if (names.some(n => n.includes(term))) return 90;
    if ([s.tags,s.category,s.brief,s.short].some(t => normalize(t).includes(term))) return 75;
    if (normalize(s.description).includes(term)) return 45;
    if (term.includes("流程图") && flows.includes(s.id)) return 30;
    return 0;
}
function chart(s: Skill): string {
    return '<div class="chart">' + ids.map(id => {
        const v = stateOf(s,id);
        const action = v === "unknown" || settings.open ? "编辑记录" : "生成提示词";
        return `<button class="slot ${kind(v)} ${agent.value === id ? "mark":""}" data-cell="${s.id}" data-id="${id}"
            aria-label="${escapeText(s.name)} ${clients[id]} ${labels[v]}，${action}" title="${clients[id]} · ${labels[v]} · ${action}">
            <span class="client">${clients[id].replace("DeepSeek Harness","DeepSeek<br>Harness")}</span>
            <span class="plate">${icon(v)}${v === "installed" ? "方式不明" : labels[v]}</span></button>`;
    }).join("") + "</div>";
}
function count(s: Skill): number {
    return ids.filter(id => kind(stateOf(s,id)) === "ok").length;
}
function view(s: Skill, text: string): string {
    return `<button class="link open" data-view="${s.id}">${escapeText(text)}${icon("next")}</button>`;
}
function compare(s: Skill): string {
    return compareEnabled && flows.includes(s.id) ? '<button class="link" data-compare>对比流程图</button>' : "";
}
function card(s: Skill): string {
    return `<article><div class="top">${tile(s)}<div class="grow">
        <h3><button data-view="${s.id}">${escapeText(s.name)}</button></h3>
        <div class="id">${s.id}</div></div>${star(s)}</div>
        <p>${escapeText(s.brief)}</p>${chart(s)}
        <div class="bottom"><span class="total">已安装 <b>${count(s)} / 5</b></span>
        <span class="tag">${escapeText(s.category)}</span><div class="grow"></div>
        ${compare(s)}${view(s,"查看详情")}</div></article>`;
}
function matches(s: Skill): boolean {
    if ((only && !stars.has(s.id)) || (category.value && category.value !== s.category)
        || (tag.value && !s.tags.split(" ").includes(tag.value))) return false;
    // Mixed methods share a summary. Match both attributes on one installation.
    const scope = scopeFilter.value;
    if (scope || methodFilter.value) {
        return (!installed.value || installed.value === "ok") && current.installations.some(row =>
            row.skill === s.id && (!agent.value || row.agent === agent.value)
            && (!scope || row.scope === scope) && (!methodFilter.value || row.method === methodFilter.value));
    }
    return !installed.value || ids.some(id => (!agent.value || id === agent.value)
        && kind(stateOf(s,id)) === installed.value);
}
function render(): void {
    const list = skills.filter(matches).map(s => ({s, rank: score(s,q.value)}))
        .filter(item => item.rank).sort((a,b) => b.rank - a.rank);
    const filters = [category.value,tag.value].filter(Boolean).length;
    button("clear").hidden = !q.value;
    el("#slash").hidden = !!q.value;
    button("stars").classList.toggle("on",only);
    button("stars").setAttribute("aria-pressed", String(only));
    button("more").innerHTML = icon("tune") + "筛选" + (filters ? " "+filters : "");
    button("more").classList.toggle("on", !!filters || !el("#advanced").hidden);
    const installationFilter = installed.value || methodFilter.value || scopeFilter.value;
    button("clearAll").hidden = !(filters || only || q.value || installationFilter || agent.value);
    el("#title").textContent = `共 ${list.length} 项`;
    el("#context").textContent = [profiles.length > 1 ? "设备 " + currentLabel() : "",
        category.value,tag.value,agent.value ? clients[agent.value as Agent] :
        installationFilter ? "任一智能体" : "", installed.value && installed.selectedOptions[0].text,
        methodFilter.value && methodFilter.selectedOptions[0].text,
        scopeFilter.value && scopeFilter.selectedOptions[0].text].filter(Boolean).join(" · ");
    const summary = agent.value ? ["ok","no","unknown"].map((state,i) => {
        const total = skills.filter(s => kind(stateOf(s,agent.value as Agent)) === state).length;
        return ["已安装","未安装","未核对"][i] + " " + total;
    }).join(" / ") : "点击未核对填写记录，点击已核对状态生成提示词";
    el("#summary").textContent = (changed.has(current) ? "记录已修改，请导出 · " : "")
        + (agent.value ? "全目录 · " : "") + summary;
    document.querySelectorAll(".quick button").forEach(b => b.classList.toggle("on",q.value === b.textContent));
    el("#notice").textContent = persistent ? "" : "收藏仅在本次页面中有效。";
    el("#results").innerHTML = list.map(item => card(item.s)).join("") ||
        `<div class="empty"><h2>${only && !stars.size ? "还没有收藏" : "没有找到匹配的技能"}</h2>
        <button class="action" id="recover">清空筛选，查看全部</button></div>`;
}
function reset(text = ""): void {
    only = false;
    q.value = text;
    agent.value = installed.value = methodFilter.value = scopeFilter.value = category.value = tag.value = "";
    render();
}

function comparison(): string {
    const [tech,biz] = flows.map(id => byId.get(id)!);
    const rows = [
        ["读者","开发、测试人员","业务、运营人员"],
        ["问题","验证码过期后接口如何重试？","账号锁定后由谁审核解锁？"],
        ["输入",escapeText(tech.input),escapeText(biz.input)],
        ["输出",escapeText(tech.output),escapeText(biz.output)],
        ["侧重","调用顺序、异常分支","角色职责、交接条件"],
        ["详情",view(tech,tech.name),view(biz,biz.name)]
    ];
    return `<p>以登录为例，先确定读者想弄清哪件事。</p>
        <table><tr><th>比较项</th><th>技术流程图</th><th>业务流程图</th></tr>
        ${rows.map(([title,a,b]) => `<tr><th>${title}</th><td>${a}</td><td>${b}</td></tr>`).join("")}</table>`;
}
function installationDetails(s: Skill): string {
    const rows = ids.flatMap(id => current.installations.filter(row => row.agent === id && row.skill === s.id));
    if (!rows.length) return "";
    return `<ul class="installations">${rows.map(row =>
        `<li><b>${clients[row.agent]}</b> · ${scopes[row.scope]} · ${row.method === "unknown" ? "方式不明" : labels[row.method]}
        ${row.repoRoot ? `<bdi dir="ltr">仓库根目录　${escapeText(row.repoRoot)}</bdi>` : ""}</li>`
    ).join("")}</ul>`;
}

function information(s: Skill): string {
    const related = skills.filter(other => other !== s && other.category === s.category);
    return `<span class="tag">${escapeText(s.category)}</span> ${escapeText(s.tags)}
        <h3>何时选它</h3><p>${escapeText(s.brief)}</p>
        <div class="pair"><b>输入</b><span>${escapeText(s.input)}</span></div>
        <div class="pair"><b>输出</b><span>${escapeText(s.output)}</span></div>
        <h3>${escapeText(currentLabel())} · 已安装 ${count(s)} / 5</h3>${chart(s)}${installationDetails(s)}
        <div class="sample"><div class="row"><b class="grow">调用示例</b>
        <button class="action" id="copy">${icon("copy")}复制示例</button></div>
        <textarea readonly aria-label="调用示例" rows="3"></textarea><p class="feedback" role="status"></p>
        <p class="hint">仅复制文本。使用前请核对智能体的调用语法、安装情况和权限。</p></div>
        <div class="related">关联技能 ${related.map(other => view(other,other.name)).join(" ")} ${compare(s)}</div>
        <h3>原始说明</h3><p>${escapeText(s.description)}</p>
        <small>Agent/skills/${s.id}/SKILL.md</small>`;
}
function show(id: string, push = true): void {
    if (!details.open) stack.length = 0;
    if (push) stack.push(id);
    const s = byId.get(id);
    details.classList.toggle("wide",!s);
    details.innerHTML = `<div class="row head">
        ${stack.length>1 ? `<button id="back" class="close" aria-label="返回">${icon("back")}</button>` : ""}
        ${s ? tile(s) : ""}<div class="grow"><h2 id="heading">${s ? escapeText(s.name) : "流程图怎么选？"}</h2>
        <div class="id">${s?.id ?? ""}</div></div>${s ? star(s) : ""}
        <button class="close" aria-label="关闭" id="close">${icon("close")}</button></div>
        <div class="body">${s ? information(s) : comparison()}</div>`;
    if (s) el<HTMLTextAreaElement>("dialog textarea").value = "$"+s.id+" "+s.example;
    if (!details.open) details.showModal();
    details.scrollTop = 0;
    button("close").focus({preventScroll:true});
}

async function copyText(field: HTMLTextAreaElement, feedback: HTMLElement): Promise<void> {
    const text = field.value;
    try {
        await navigator.clipboard.writeText(text);
    } catch {
        if (!field.isConnected || !field.closest("dialog[open]") || field.value !== text) return;
        field.focus();
        field.select();
        feedback.textContent = "已选中，请按 Ctrl+C、⌘C 或长按复制。";
        try { if (!document.execCommand("copy")) return; }
        catch { return; }
    }
    if (field.value === text) feedback.textContent = "已复制到剪贴板。";
}
