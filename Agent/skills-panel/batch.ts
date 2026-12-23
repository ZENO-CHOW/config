type Operation = "install" | "remove";
interface Pair { skill: Skill; agent: Agent; }
const batch = el<HTMLDialogElement>("#batch");
const bq = input("bq"), bc = select("bc"), how = select("how"), method = select("whichMethod");
const grid = el("#pickgrid"), promptText = el<HTMLTextAreaElement>("#promptText");
const pairs: Pair[] = skills.flatMap(skill => ids.map(agent => ({skill, agent})));
const selections = {install: new Set<Pair>(), remove: new Set<Pair>()};
let operation: Operation = "install";
let reviewing = false;
let groups: Pair[][] = [];
let visible: Pair[] = [];
const chosen = () => selections[operation];
const install = () => operation === "install";
const action = () => install() ? "安装" : "卸载";
const value = (p: Pair) => stateOf(p.skill,p.agent);

function eligible(p: Pair): boolean {
    return install() ? value(p) === "not_installed" : kind(value(p)) === "ok";
}
function check(mark: string): string {
    return `<span class="markBox" aria-hidden="true">${mark ? icon(mark === "partial" ? "minus":"tick") : ""}</span>`;
}
function group(list: Pair[], name: string, title: string, cls: string): string {
    const count = list.filter(p => chosen().has(p)).length;
    const mark = count === 0 ? "" : count === list.length ? "picked" : "partial";
    return `<button class="${cls} ${mark}" data-group="${groups.push(list)-1}"
        aria-label="${escapeText(title)}，可选 ${list.length} 项" aria-pressed="${mark==="partial"?"mixed":!!mark}"
        ${list.length ? "":"disabled"}>${check(mark)}${name}</button>`;
}
function cell(p: Pair): string {
    const state = value(p), yes = chosen().has(p), can = visible.includes(p);
    return `<button class="pickCell ${yes ? "picked":""}" data-pair="${pairs.indexOf(p)}"
        aria-pressed="${yes}" aria-label="${escapeText(p.skill.name)} ${clients[p.agent]} ${labels[state]}"
        ${can ? "":"disabled"}><small>${clients[p.agent].replace("DeepSeek Harness","DeepSeek<br>Harness")}</small>
        <span class="val">${can || yes ? check(yes?"picked":"") : icon(state)}${state === "installed" ? "方式不明" : labels[state]}</span></button>`;
}
function drawGrid(): void {
    groups = [];
    const list = skills.filter(s => score(s,bq.value));
    visible = pairs.filter(p => list.includes(p.skill) && eligible(p) && (!bc.value || p.agent === bc.value)
        && (install() || !method.value || method.value === value(p)));
    const all = visible.length && visible.every(p => chosen().has(p));
    button("pickall").disabled = !visible.length;
    button("pickall").textContent = all ? "取消当前全选" : `全选可选项 (${visible.length})`;
    const head = ids.map(id => group(visible.filter(p => p.agent === id),clients[id],clients[id],"colName"));
    grid.innerHTML = list.length ? `<div class="pickRow pickHead"><b>技能名称</b>${head.join("")}</div>` +
        list.map(s => {
            const title = `<div><b>${escapeText(s.name)}</b><small>${s.id}</small></div>`;
            const row = group(visible.filter(p => p.skill === s), title, s.name, "rowName");
            return `<div class="pickRow">${row}${pairs.filter(p => p.skill === s).map(cell).join("")}</div>`;
        }).join("") : '<p class="pickEmpty">没有找到技能，请换个关键词。</p>';
}
function makePrompt(): string {
    const lines = [
        `请先在当前设备只读核实以下 ${chosen().size} 项技能的${action()}计划，列出真实路径、依赖、方式和影响范围，等我逐项确认后再操作。`,
        install() ? `安装方式为${labels[how.value as State]}。从本机 config 仓库 Agent/skills/<技能标识>/ 核对 SKILL.md。目标已存在时禁止覆盖，不支持所选方式时停止。`
            : "软链接只解除目标链接，禁止沿链接删除源目录。文件副本只移除已确认归属且无本地修改的副本。方式不明时先停止并向我确认。"
    ];
    for (const id of ids) {
        const tasks = [...chosen()].filter(p => p.agent === id);
        if (tasks.length) lines.push("", clients[id], ...tasks.map(p => `- ${p.skill.id}（记录为${labels[value(p)]}）`));
    }
    lines.push("", "仅处理列出的组合。记录未经自动检测，路径不明、共享目录、同名冲突或实际状态不符时跳过并向我确认。",
        "保持源仓库、其他技能和其他智能体不变，不修改同步或自动化配置，不提交 Git。操作后逐项验证并报告结果。");
    return lines.join("\n");
}
function drawBatch(): void {
    const n = chosen().size;
    if (!n) reviewing = false;
    batch.classList.toggle("removing",!install());
    el("#btitle").textContent = (reviewing ? "核对"+action()+"清单" : "批量管理") + " · " + (current.device || "未命名设备");
    el("#methodLabel").hidden = !install();
    el("#removeLabel").hidden = install();
    el("#choose").hidden = reviewing;
    el("#review").hidden = !reviewing;
    button("preview").hidden = reviewing;
    button("copybatch").hidden = !reviewing;
    button("preview").disabled = button("clearbatch").disabled = !n;
    batch.querySelectorAll<HTMLButtonElement>("[data-op]").forEach(b => {
        b.setAttribute("aria-pressed",String(b.dataset.op === operation));
    });
    el("#btips").textContent = install() ? "仅可选已确认未安装项。请在矩阵中核对未知状态。" : "仅可选已安装项。请先核对实际安装方式。";
    el("#bstatus").textContent = reviewing ? "请核对全部项目。仅复制提示词，不执行操作。" : "可按技能、智能体或单格选择，未核对不可选。";
    promptText.value = "";
    if (reviewing) {
        el("#methodText").textContent = install() ? "安装 · "+labels[how.value as State] : "卸载 · 逐项核实";
        el("#chosenList").innerHTML = [...chosen()].map(p => `<div class="chosenRow">
            <div class="grow"><b>${escapeText(p.skill.name)}</b><span class="id">${p.skill.id}</span></div>
            <span>${clients[p.agent]}</span><span>${labels[install()?how.value as State:value(p)]}</span>
            <button data-drop="${pairs.indexOf(p)}" aria-label="移除 ${escapeText(p.skill.name)} ${clients[p.agent]}">${icon("close")}</button></div>`).join("");
        promptText.value = makePrompt();
    } else drawGrid();
    const hidden = [...chosen()].filter(p => !visible.includes(p)).length;
    el("#tally").textContent = `已选 ${n} 项` + (hidden && !reviewing ? `（含筛选外 ${hidden} 项）` : "");
}
function launchBatch(skill?: Skill, id?: Agent): void {
    selections.install.clear();
    selections.remove.clear();
    operation = "install";
    reviewing = false;
    bq.value = method.value = "";
    bc.value = id ? "" : agent.value;
    const pair = pairs.find(p => p.skill === skill && p.agent === id);
    if (pair) {
        operation = kind(value(pair)) === "ok" ? "remove" : "install";
        if (eligible(pair)) chosen().add(pair);
    }
    drawBatch();
    batch.showModal();
    grid.scrollTop = 0;
    if (pair) el(`[data-pair="${pairs.indexOf(pair)}"]`).focus();
}
function togglePairs(list: Pair[]): void {
    const remove = list.every(p => chosen().has(p));
    for (const pair of list) {
        if (remove) chosen().delete(pair);
        else if (visible.includes(pair)) chosen().add(pair);
    }
}
function setupBatch(): void {
    for (const id of ids) bc.add(new Option(clients[id],id));
    bq.oninput = bc.onchange = how.onchange = () => { drawBatch(); grid.scrollTop = 0; };
    method.onchange = () => {
        for (const p of selections.remove) if (method.value && method.value !== value(p)) selections.remove.delete(p);
        drawBatch();
    };
    button("copybatch").innerHTML = icon("copy")+"复制提示词";
    batch.onclick = event => {
        const b = (event.target as Element).closest("button");
        if (!b || b.disabled) return;
        const {op, pair, group, drop} = b.dataset;
        if (op) operation = op as Operation;
        if (pair) togglePairs([pairs[+pair]]);
        if (group) togglePairs(groups[+group]);
        if (drop) chosen().delete(pairs[+drop]);
        switch (b.id) {
            case "bclose": batch.close(); return;
            case "pickall": togglePairs(visible); break;
            case "clearbatch": chosen().clear(); break;
            case "preview": reviewing = true; el("#review").scrollTop = 0; break;
            case "bback": reviewing = false; break;
            case "copybatch": if (reviewing) void copyText(promptText,el("#bstatus")); return;
        }
        drawBatch();
        if (pair) el(`[data-pair="${pair}"]`).focus({preventScroll:true});
        if (group) el(`[data-group="${group}"]`).focus({preventScroll:true});
        if (b.id === "preview") button("bback").focus();
    };
}
