const settings = el<HTMLDialogElement>("#settings"), editor = el<HTMLDialogElement>("#editor");
const device = select("device"), profile = select("profile"), alias = input("alias"), picker = input("picker");
const report = el("#report"), which = select("which");
const matrix = el(".scroll");
let editing: Skill;

function syncProfiles(): void {
    for (const dropdown of [device,profile]) {
        dropdown.replaceChildren();
        profiles.forEach((f,i) => dropdown.add(new Option(
            `${i+1} · ${f === registered ? "登记 · " : ""}${f.device || "未命名设备"}${changed.has(f)?" *":""}`,String(i))));
        dropdown.selectedIndex = profiles.indexOf(current);
    }
}
function previewConfig(): void {
    el<HTMLTextAreaElement>("#peek textarea").value = serialize(!!which.selectedIndex);
}
function message(text = "", warning = false): void {
    report.classList.toggle("warn", warning);
    report.textContent = text || (changed.has(current) ? "记录已修改。离开前请导出当前配置。" :
        current === registered ? "服务端登记快照，修改只影响本页。" : "手动配置，空白表示未核对。");
}
function stateSelect(s: Skill, id: Agent): string {
    const v = stateOf(s,id);
    return `<select class="${kind(v)}" data-skill="${s.id}" data-client="${id}"
        aria-label="${escapeText(s.name)} ${clients[id]}">${states.map(state =>
        `<option value="${state}" ${state===v?"selected":""}>${labels[state]}</option>`).join("")}</select>`;
}
function drawMatrix(): void {
    alias.value = current.device;
    matrix.innerHTML = `<table><thead><tr><th>技能 / 安装方式</th>
        ${ids.map(id => `<th>${clients[id]}</th>`).join("")}</tr></thead><tbody>
        ${skills.map(s => `<tr><td>${escapeText(s.name)}<div class="id">${s.id}</div></td>
            ${ids.map(id => `<td>${stateSelect(s,id)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    drawMobile();
    previewConfig();
    message();
}
function drawMobile(): void {
    el(".miniMatrix").innerHTML = skills.map(s => `<section class="matrixLine">
        <div class="mhead"><strong>${escapeText(s.name)}</strong><button class="link" data-cell="${s.id}">编辑记录</button></div>
        ${chart(s)}</section>`).join("");
}
function refresh(): void {
    syncProfiles();
    render();
    if (settings.open) {
        previewConfig();
        message();
    }
    if (details.open) show(stack.at(-1)!,false);
}
function switchProfile(config: Profile): void {
    current = config;
    refresh();
    if (settings.open) drawMatrix();
}
function addProfile(config: Profile): void {
    profiles.push(config);
    switchProfile(config);
}
function edit(s: Skill, focus?: Agent): void {
    editing = s;
    el("#editTitle").textContent = s.name+" · "+(current.device || "当前设备");
    el("#editRows").innerHTML = ids.map(id => `<label class="editLine ${focus===id?"current":""}">
        ${clients[id]}${stateSelect(s,id)}</label>`).join("");
    editor.showModal();
    if (focus) el(`#editor [data-client="${focus}"]`).focus();
}
function download(template: boolean): void {
    const link = document.createElement("a");
    link.download = template ? "skills.example.json" : "skills.local.json";
    link.href = URL.createObjectURL(new Blob([serialize(template)],{type:"application/json"}));
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href),30000);
    which.selectedIndex = template ? 1 : 0;
    previewConfig();
    if (!template) { changed.delete(current); syncProfiles(); render(); }
    message("已请求下载 "+link.download+"。请核对下载结果，也可展开下方 JSON 手动保存。");
}
function setupConfig(): void {
    button("manage").onclick = () => {
        settings.showModal();
        drawMatrix();
        settings.scrollTop = 0;
    };
    button("quit").onclick = () => settings.close();
    button("cancelEdit").onclick = button("cancel").onclick = () => editor.close();
    button("blank").onclick = () => { addProfile(blank()); alias.focus(); };
    button("template").onclick = () => download(true);
    button("export").onclick = () => download(false);
    button("import").onclick = () => picker.click();
    which.onchange = previewConfig;
    for (const dropdown of [device,profile]) dropdown.onchange = () => switchProfile(profiles[dropdown.selectedIndex]);
    alias.oninput = () => {
        current.device = alias.value.replace(/[\x00-\x1f\u202a-\u202e\u2066-\u2069]/g,"").trim();
        markEdited();
        refresh();
    };
    picker.onchange = async () => {
        const file = picker.files?.[0];
        if (!file) return;
        picker.value = "";
        let imported: Profile;
        try {
            if (file.size > fileLimit) throw Error("文件超过 1 MB。");
            imported = parseConfig(await file.text());
        } catch (error) {
            message("导入失败，原记录已保留。"+(error instanceof SyntaxError ? "请检查 JSON 格式。" :
                error instanceof Error ? error.message : "请检查文件。"),true);
            return;
        }
        if (!settings.open || editor.open || batch.open) return;
        addProfile(imported);
        message("已作为独立设备载入。目录外记录也会随当前配置导出。");
    };
    matrix.onchange = event => {
        const field = event.target as HTMLSelectElement;
        record(byId.get(field.dataset.skill!)!,field.dataset.client as Agent,field.value as State);
        field.className = kind(field.value as State);
        refresh();
        drawMobile();
    };
    editor.onchange = event => {
        const field = event.target as HTMLSelectElement;
        field.className = kind(field.value as State);
    };
    button("apply").onclick = () => {
        for (const field of editor.querySelectorAll("select")) {
            record(editing,field.dataset.client as Agent,field.value as State);
        }
        editor.close();
        refresh();
        if (settings.open) drawMatrix();
    };
    syncProfiles();
}

function setupDirectory(): void {
    try {
        const saved: unknown = JSON.parse(localStorage.getItem(storageKey) || "[]");
        if (Array.isArray(saved)) for (const id of saved) if (byId.has(id)) stars.add(id);
    } catch { persistent = false; }
    for (const id of ids) agent.add(new Option(clients[id],id));
    category.add(new Option("不限分类",""));
    for (const name of new Set(skills.map(s => s.category))) category.add(new Option(name,name));
    for (const t of new Set(skills.flatMap(s => s.tags.split(" ")))) if (t) tag.add(new Option(t,t));
    q.oninput = agent.onchange = installed.onchange = category.onchange = tag.onchange = render;
    button("stars").innerHTML = icon("star")+"只看收藏";
    button("stars").onclick = () => { only = !only; render(); };
    button("startBatch").innerHTML = icon("check")+"批量管理";
    button("startBatch").onclick = () => launchBatch();
    button("more").onclick = () => {
        const panel = el("#advanced");
        panel.hidden = !panel.hidden;
        button("more").setAttribute("aria-expanded",String(!panel.hidden));
        render();
    };
    button("clear").onclick = () => { q.value = ""; render(); q.focus(); };
    button("reset").onclick = () => reset(q.value);
    document.onkeydown = e => {
        if (document.querySelector("dialog[open]")) return;
        if (e.key === "/" && e.target !== q && !e.ctrlKey && !e.metaKey) { e.preventDefault(); q.focus(); q.select(); }
        if (e.key === "Escape" && e.target === q) button("clear").click();
    };
    document.onclick = event => {
        const b = (event.target as Element).closest("button");
        if (!b || batch.contains(b)) return;
        const {cell,id,view,compare,star} = b.dataset;
        if (cell) {
            const s = byId.get(cell)!;
            if (settings.open || !id || stateOf(s,id as Agent) === "unknown") edit(s,id as Agent);
            else launchBatch(s,id as Agent);
        }
        if (view) show(view);
        if (compare !== undefined) show("");
        if (star) toggleFavorite(star);
        if (b.closest(".quick")) reset(b.textContent!);
        switch (b.id) {
            case "close": details.close(); break;
            case "back": stack.pop(); show(stack.at(-1)!,false); break;
            case "copy": void copyText(el("dialog textarea"),el(".feedback")); break;
            case "recover": case "clearAll": reset(); q.focus(); break;
        }
    };
    render();
}
for (const id of ["clear","quit","cancelEdit","bclose"]) button(id).innerHTML = icon("close");
setupConfig();
setupDirectory();
setupBatch();

function setupRegistration(): void {
    if (location.protocol !== "http:" || location.hostname !== "127.0.0.1"
        || !document.body.hasAttribute("data-registration")) return;
    const reload = button("reload"), status = el("#loadStatus");
    el("#registration").hidden = false;
    // The initial empty profile can be reused until the first manual edit.
    const initial = current;
    let first = true;
    async function load(): Promise<void> {
        reload.disabled = true;
        status.textContent = "正在读取服务端登记…";
        status.classList.remove("warn");
        try {
            const response = await fetch("/api/profile", {
                mode:"same-origin", redirect:"error", cache:"no-store", headers:{"X-Skills-Panel":"1"}
            });
            const raw = await response.text();
            if (!response.ok) throw Error(JSON.parse(raw));
            const data = parseConfig(raw);
            if (document.querySelector("dialog[open]")) {
                status.textContent = "当前操作已保留，关闭对话框后请刷新登记。";
                return;
            }
            const previous = first && !edited.has(initial) ? initial : registered;
            first = false;
            const active = current === previous;
            if (previous) profiles[profiles.indexOf(previous)] = data;
            else profiles.push(data);
            registered = data;
            if (active) switchProfile(data);
            else syncProfiles();
            const number = profiles.indexOf(data) + 1;
            status.textContent = active ? "已读取服务端登记，仅供核对。修改只在本页生效。" :
                `当前配置已保留。请切换到第 ${number} 项查看最新登记。`;
        } catch (error) {
            status.classList.add("warn");
            status.textContent = "登记未更新，保留原记录。" + (error instanceof Error && !(error instanceof TypeError)
                && !(error instanceof SyntaxError) ? error.message : "请检查服务，或从矩阵手动导入。");
        } finally {
            reload.disabled = false;
        }
    }
    reload.onclick = load;
    void load();
}
setupRegistration();
