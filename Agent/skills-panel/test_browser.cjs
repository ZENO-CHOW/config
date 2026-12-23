// Run after test_panel.py, passing the temporary HTML it prints.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const os = require("node:os");

async function test() {
    const temp = fs.mkdtempSync(path.join(os.tmpdir(), "panel-"));
    const file = path.join(temp, "skills.local.json");
    const sample = state => JSON.stringify({
        version:1, device:"test-private", agents:{codex:{"ai-code-inspection":state}}
    });
    const port = process.env.TEST_PORT || "8080";
    const service = spawn("python3", ["Agent/skills-panel/serve.py", ...(process.env.TEST_PORT ? ["--port",port] : [])], {
        cwd:path.resolve(__dirname,"../.."), stdio:["ignore","pipe","inherit"],
        env:{...process.env, SKILLS_PANEL_DEVICE:"test-private", SKILLS_PANEL_FILE:file}
    });
    let browser;
    try {
        const output = await Promise.race([once(service.stdout,"data"),once(service,"exit")]);
        const url = "http://127.0.0.1:"+port+"/";
        assert(String(output[0]).includes(url) && String(output[0]).includes("ssh -N -L"));
        browser = await chromium.launch({executablePath:process.env.CHROMIUM});
        const page = await browser.newPage();
        page.setDefaultTimeout(5000);
        const errors = [], requests = [];
        page.on("pageerror", e => errors.push(e));
        page.on("request", r => requests.push(r.url()));
        await page.goto(url);
        const status = message => page.locator("#loadStatus").filter({hasText:message}).waitFor();
        const reload = async message => {
            await page.click("#reload");
            await status(message);
        };
        await status("未找到");
        assert(!fs.existsSync(file));
        fs.writeFileSync(file,sample("copy"));
        await page.reload();
        await status("已读取");
        async function checkFilters() {
            assert.deepEqual(await page.locator("#installed option").allTextContents(),
                ["安装状态不限","已安装","未安装","未核对"]);
            assert.deepEqual(await page.locator("#method option").allTextContents(),
                ["安装方式不限","软链接","文件副本","方式不明"]);
            assert.deepEqual(await page.locator("select#scope option").allTextContents(),
                ["安装范围","用户级","仓库级","范围待核对"]);
            assert.equal(await page.inputValue("#scope"),"");
            assert.equal(await page.locator("#device,[data-scope]").count(),0);
            for (const width of [1280,1024,768,620,390,320]) {
                await page.setViewportSize({width,height:850});
                const controls = page.locator(".filterBox select,.filterBox button");
                assert.deepEqual(await controls.evaluateAll(nodes => nodes.map(n => n.id)),
                    ["agent","installed","method","scope","more"]);
                const boxes = await controls.evaluateAll(nodes => nodes.map(n => n.getBoundingClientRect()));
                assert(boxes.every(b => b.width > 0 && b.left >= 0 && b.right <= width && b.height >= 38));
                assert(boxes.every((b,i) => boxes.slice(i+1).every(c =>
                    b.right <= c.left || c.right <= b.left || b.bottom <= c.top || c.bottom <= b.top)));
                if (width === 1280) assert(boxes.every(b => b.y === boxes[0].y));
                if (width <= 620) assert(boxes[3].y >= boxes[2].bottom && boxes[3].width >= boxes[2].width);
                assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
            }
            await page.setViewportSize({width:1280,height:850});
        }
        await checkFilters();
        assert((await page.textContent("#profile")).includes("test-private"));
        const cell = '.scroll [data-skill="ai-code-inspection"][data-client="codex"]';
        async function check(value, edit, profile) {
            await page.click("#manage");
            if (profile !== undefined) await page.selectOption("#profile",profile);
            assert.equal(await page.inputValue(cell),value);
            if (edit) await page.selectOption(cell,edit);
            await page.click("#quit");
        }
        const root = "/test/" + "长路径".repeat(75) + "<img src=x>";
        const base = {agent:"codex",skill:"ai-code-inspection",scope:"user",method:"symlink"};
        const rows = [base,{...base,scope:"repo",repoRoot:root,method:"copy"},
                      {...base,scope:"repo",repoRoot:"D:/second",method:"unknown"},
                      {...base,skill:"html-flowchart",scope:"repo",repoRoot:"/test/html",method:"copy"},
                      {...base,skill:"html-flowchart",agent:"agy"}];
        const multi = JSON.stringify({...JSON.parse(sample("installed")),version:2,installations:[...rows,rows[1]]});
        async function details(expected) {
            await page.click('article .open[data-view="ai-code-inspection"]');
            const dialog = page.locator("dialog[open]");
            assert.equal(await dialog.locator(".slot").count(),5);
            const list = dialog.locator(".installations li");
            assert.equal(await list.count(),expected.length);
            for (const [i,text] of expected.entries()) assert.ok((await list.nth(i).innerText()).includes(text));
            assert.equal(await list.locator("img").count(),0);
            for (const width of [1280,390,320]) {
                await page.setViewportSize({width,height:800});
                assert(await dialog.evaluate(d => d.scrollWidth <= d.clientWidth && d.getBoundingClientRect().right <= innerWidth));
            }
            await page.click("#close");
            await page.setViewportSize({width:1280,height:850});
        }
        const scope = page.locator("select#scope");
        const results = async (...names) => {
            assert.deepEqual(await page.locator("article .open").evaluateAll(nodes =>
                nodes.map(n => n.dataset.view).sort()),names.sort());
            assert.equal(await page.textContent("#title"),`共 ${names.length} 项`);
        };
        const verifyReset = async () => {
            for (const id of ["agent","installed","method","scope"]) assert.equal(await page.inputValue("#"+id),"");
            assert(await page.isHidden("#clearAll"));
        };
        async function checkMulti(width) {
            await page.setViewportSize({width,height:800});
            await page.selectOption("#installed","ok");
            await page.selectOption("#method","symlink");
            await scope.press("ArrowDown");
            assert.equal(await scope.inputValue(),"user");
            assert.match(await page.textContent("#context"),/用户级/);
            await results(base.skill,"html-flowchart");
            await page.selectOption("#agent","codex");
            await results(base.skill);
            await scope.press("ArrowDown");
            assert.equal(await scope.inputValue(),"repo");
            await results();
            await page.selectOption("#agent","");
            await results();
            await page.selectOption("#method","copy");
            await results(base.skill,"html-flowchart");
            await page.selectOption("#method","unknown");
            await results(base.skill);
            await scope.selectOption("user");
            await results();
            await scope.selectOption("repo");
            await page.selectOption("#method","");
            await results(base.skill,"html-flowchart");
            await page.selectOption("#installed","unknown");
            await results();
            await page.selectOption("#installed","no");
            await results();
            await page.click("#recover");
            await verifyReset();
            await page.selectOption("#agent","codex");
            await page.selectOption("#method","symlink");
            await scope.selectOption("repo");
            await results();
            await scope.press("Home");
            assert.equal(await scope.inputValue(),"");
            await results(base.skill);
            await scope.selectOption("user");
            await page.click("#more");
            await page.click("#reset");
            await verifyReset();
            await page.click("#more");
            await page.setViewportSize({width:1280,height:850});
        }
        await scope.selectOption("unknown");
        await results(base.skill);
        await page.selectOption("#method","copy");
        await results(base.skill);
        await scope.selectOption("user");
        await results();
        await page.click("#clearAll");
        await verifyReset();
        await details(["Codex · 范围待核对 · 文件副本"]);
        await check("copy");
        fs.writeFileSync(file,multi);
        await reload("已读取");
        const expected = ["Codex · 用户级 · 软链接",root,"D:/second"];
        await details(expected);
        await checkMulti(1280);
        await check("installed");
        fs.writeFileSync(file,sample("symlink"));
        await reload("已读取");
        await check("symlink","installed");
        fs.writeFileSync(file,sample("not_installed"));
        await reload("已保留");
        await check("installed");
        assert.match(await page.textContent("#loadStatus"),/矩阵与配置.*第 2 项/);
        assert.match(await page.textContent("#context"),/1 · test-private/);
        await check("not_installed",null,"1");
        assert.equal(fs.readFileSync(file,"utf8"),sample("not_installed"));
        fs.writeFileSync(file,"{");
        await reload("JSON");
        await check("not_installed");
        fs.chmodSync(file,0);
        await reload("权限");
        fs.chmodSync(file,0o600);
        fs.writeFileSync(file,sample("copy").replace("test-private","another"));
        await reload("别名不符");
        await check("not_installed");
        await page.click("#manage");
        await page.setInputFiles("#picker",{name:"manual.json",mimeType:"application/json",buffer:Buffer.from(sample("copy"))});
        await page.locator("#report").filter({hasText:"独立设备"}).waitFor();
        await page.click("#quit");
        fs.writeFileSync(file,sample("symlink"));
        await reload("已保留");
        await check("copy");
        await checkFilters();
        assert.match(await page.textContent("#context"),/3 · test-private/);
        await check("symlink",null,"1");
        assert.match(await page.textContent("#context"),/2 · 登记 · test-private/);
        assert(requests.every(u => u === url || u === url+"api/profile"));
        requests.length = 0;
        await page.goto(pathToFileURL(path.join(__dirname,"index.html")).href);
        assert(await page.isHidden("#reload"));
        await checkFilters();
        await check("unknown");
        await page.click("#manage");
        await page.setInputFiles("#picker",{name:"multi.json",mimeType:"application/json",buffer:Buffer.from(multi)});
        await page.locator("#report").filter({hasText:"独立设备"}).waitFor();
        assert.deepEqual(JSON.parse(await page.inputValue("#peek textarea")).installations,rows);
        await page.click("#quit");
        await details(expected);
        await checkMulti(320);
        await page.goto(pathToFileURL(process.argv[2]).href);
        await page.locator("body").filter({hasText:/^(PASS|FAIL)/}).waitFor();
        assert.match(await page.title(),/^PASS/);
        assert.equal(requests.length,2);
        assert(requests.every(u => u.startsWith("file:")));
        assert.deepEqual(errors,[]);
        console.log(url,"online OK, offline",await page.title());
    } finally {
        service.kill();
        if (browser) await browser.close();
        fs.rmSync(temp,{recursive:true,force:true});
    }
}
test().catch(error => { console.error(error); process.exitCode = 1; });
