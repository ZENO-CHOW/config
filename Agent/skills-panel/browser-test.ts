// 在生成的临时测试页中先隔离存储、剪贴板和下载，再加载面板。
const storage = new Map<string,string>();
Object.defineProperty(window,"localStorage",{value:{
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key,value)
}});
let copied = "", denied = true, filename = "", downloadBlob: Blob;
Object.defineProperty(navigator,"clipboard",{value:{
    writeText: async (value: string) => {
        if (denied) throw Error("denied");
        copied = value;
    }
}});
document.execCommand = () => false;
URL.createObjectURL = blob => { downloadBlob = blob as Blob; return "blob:test"; };
HTMLAnchorElement.prototype.click = function () { filename = this.download; };

window.addEventListener("load", async () => {
    let passed = 0;
    const assert = (condition: boolean, message: string) => {
        if (!condition) throw Error(message);
        passed++;
    };
    const get = <T extends HTMLElement = HTMLElement>(css: string) => {
        const element = document.querySelector<T>(css);
        if (!element) throw Error("缺少 "+css);
        return element;
    };
    const click = (css: string) => get(css).click();
    const change = (css: string, value: string) => {
        const node = get<HTMLInputElement | HTMLSelectElement>(css);
        node.value = value;
        node.dispatchEvent(new Event(node instanceof HTMLInputElement ? "input" : "change",{bubbles:true}));
    };
    const text = (css: string) => get(css).textContent!;
    const field = (css: string) => get<HTMLTextAreaElement>(css);
    const rows = () => document.querySelectorAll("article").length;
    const upload = async (raw: string) => {
        const transfer = new DataTransfer();
        transfer.items.add(new File([raw],"skills.local.json"));
        const picker = get<HTMLInputElement>("#picker");
        picker.files = transfer.files;
        await picker.onchange!.call(picker,new Event("change"));
    };
    try {
        const size = JSON.parse(text("#catalog")).length;
        assert(!document.querySelector("#device") && !text("#context").trim(), "单设备无设备筛选或占位");
        assert(rows() === size && size > 0, "目录");
        assert(document.querySelectorAll("article .unknown").length === size * 5, "初始化未核对");
        assert(document.documentElement.scrollWidth <= innerWidth,"首页横向溢出");
        change("#q","提交前检查代码");
        assert(text("article").includes("ai-code-inspection"), "中文检索");
        change("#q","Project Commit Message");
        assert(text("article").includes("project-commit-message"), "英文检索");
        click("article .fav"); click("#clear"); click("#stars");
        assert(rows() === 1 && text("article").includes("project-commit-message"), "收藏");
        click("#stars"); click("#more"); change("#category","可视化");
        assert(rows() === 2, "分类");
        change("#tag","HTML");
        assert(rows() === 1, "标签");
        click("#reset"); change("#q","画流程图");
        click("[data-compare]"); click('dialog [data-view="business-flowchart-design"]');
        assert(text("#heading") === "业务流程图", "对比跳转");
        click("#copy"); await Promise.resolve();
        const sample = field("dialog textarea");
        assert(sample.selectionEnd === sample.value.length && sample.selectionStart === 0 && text(".feedback").includes("已选中"), "剪贴板回退");
        denied = false;
        click("#copy"); await Promise.resolve();
        assert(copied.startsWith("$business-flowchart-design "), "示例复制");
        click("#back"); assert(text("#heading").includes("怎么选"),"返回对比");
        click("#close"); click("#clearAll");
        change("#q","<img src=x onerror=alert(1)>");
        assert(rows()===0 && !document.querySelector("img"),"异常搜索");
        click("#recover"); click("#startBatch");
        assert(!document.querySelector(".pickCell:enabled"),"未核对禁选安装");
        click('[data-op="remove"]');
        assert(!document.querySelector(".pickCell:enabled"),"未核对禁选卸载");
        click("#bclose");
        click("article .slot"); change("#editRows select","symlink"); click("#apply");
        click("#manage"); change("#alias","工作电脑");
        const agents = ["codex","claude-code","deepseek-harness","opencode","agy"];
        const values = ["symlink","copy","not_installed","installed","unknown"];
        const first = (id: string) => `.scroll [data-skill="ai-code-inspection"][data-client="${id}"]`;
        assert(field(first("codex")).value === "symlink", "卡片编辑");
        agents.forEach((id,i) => change(first(id),values[i]));
        change('.scroll [data-skill="html-flowchart"][data-client="codex"]',"not_installed");
        click("#export");
        const work = await downloadBlob.text();
        assert(filename==="skills.local.json" && JSON.parse(work).device==="工作电脑", "本机导出");
        click("#blank"); change("#alias","个人笔记本");
        assert(agents.every(id => field(first(id)).value === "unknown"), "新设备隔离");
        change(first("codex"),"not_installed");
        click("#template");
        const template = JSON.parse(await downloadBlob.text());
        assert(filename==="skills.example.json" && template.version===2 && template.installations.length===0 && template.device==="" &&
            Object.keys(template.agents).length===5 && agents.every(id => JSON.stringify(template.agents[id])==="{}"),"共享模板");
        change("#which","当前配置");
        const personal = field("#peek textarea").value;
        assert(!personal.includes("工作电脑") && JSON.parse(personal).agents.codex["ai-code-inspection"]==="not_installed","设备独立");
        for (const invalid of ["{", "[]", "null", work.replace('"version": 2','"version": 3'),
            work.replace('"version"', '"installations":[],"version"'),
            work.replace('"scope": "unknown"', '"scope": "repo"'),
            work.replace('"scope": "unknown"', '"scope": "repo","repoRoot":"../unsafe"'),
            work.replace('"method": "symlink"', '"method": "copy"'),
            work.replace("codex","other"), work.replace("symlink","true"), work.replace("codex","__proto__"),
            work.replace("ai-code-inspection","../secret"),work.replace("工作电脑","a".repeat(31)),
            work.replace('"version"', '"path":"x","version"'), " ".repeat(1048577)]) {
            await upload(invalid);
            assert(text("#report").includes("失败") && field("#peek textarea").value===personal,"异常输入未覆盖");
        }
        await upload(work);
        assert(field("#peek textarea").value===work, "导出重导");
        const extra = JSON.parse(work);
        extra.agents.codex.outside = "copy";
        extra.installations.push({agent:"codex",skill:"outside",scope:"unknown",method:"copy"});
        extra.device = "<img src=x>";
        await upload(JSON.stringify(extra));
        click("#export");
        assert(JSON.parse(await downloadBlob.text()).agents.codex.outside==="copy" && !document.querySelector("img"),"外部技能与别名转义");
        change("#profile","0"); click("#quit");
        assert(!document.querySelector("#device") && text("#context").includes("1 · 工作电脑"), "多设备仅显示当前记录");
        for (const [i,id] of agents.entries()) {
            change("#agent",id);
            change("#installed",["ok","ok","no","ok","unknown"][i]);
            change("#method",["symlink","copy","","unknown",""][i]);
            assert(!!document.querySelector('article [data-star="ai-code-inspection"]'),"智能体筛选 "+id);
            change("#installed",values[i]==="unknown"?"no":"unknown");
            assert(!document.querySelector('article [data-star="ai-code-inspection"]'),"状态区分 "+id);
        }
        click("#clearAll"); click("#startBatch");
        click("#pickall"); change("#how","copy"); click("#preview");
        const prompt = field("#promptText");
        assert(prompt.value.includes("文件副本") &&
            prompt.value.includes("2 项") && prompt.value.includes("DeepSeek Harness") &&
            prompt.value.includes("html-flowchart") && !prompt.value.includes("工作电脑"), "安装复核及隐私");
        click("[data-drop]"); click("#copybatch"); await Promise.resolve();
        assert(copied===prompt.value && copied.includes("1 项"),"复核移除并复制");
        click("#bback"); click('[data-op="remove"]'); click("#pickall"); click("#preview");
        assert(prompt.value.includes("3 项") && prompt.value.includes("方式不明") && prompt.value.includes("禁止沿链接"),"卸载复核");
        denied = true; click("#copybatch"); await Promise.resolve();
        assert(prompt.selectionEnd===prompt.value.length && text("#bstatus").includes("已选中"),"批量复制回退");
        denied = false; click("#copybatch"); await Promise.resolve();
        assert(copied === prompt.value && copied.includes("卸载"),"卸载复制");
        click("#bclose"); click("#manage"); change("#profile","1"); click("#quit");
        click("#startBatch");
        assert(text("#btitle").includes("2 · 个人笔记本"), "批量管理标明当前设备");
        assert(text("#tally").includes("0 项") && document.querySelectorAll(".pickCell:enabled").length===1,"切换设备清空选择");
        click("#bclose"); click("#manage"); change("#profile","0"); change("#which","当前配置");
        assert(field("#peek textarea").value===work,"清单未修改配置");
        assert(storage.size===1 && [...storage.values()][0]==='["project-commit-message"]',"只有收藏持久化");
        assert(performance.getEntriesByType("resource").filter(r => !r.name.endsWith("favicon.ico")).length===0,"无附加请求");
        document.title = "PASS "+passed;
    } catch (error) {
        document.title = "FAIL "+passed+" "+String(error);
    }
    document.body.textContent = document.title;
});
