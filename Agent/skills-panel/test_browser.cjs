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
        assert((await page.textContent("#device")).includes("test-private"));
        const cell = '.scroll [data-skill="ai-code-inspection"][data-client="codex"]';
        async function check(value, edit) {
            await page.click("#manage");
            assert.equal(await page.inputValue(cell),value);
            if (edit) await page.selectOption(cell,edit);
            await page.click("#quit");
        }
        await check("copy");
        fs.writeFileSync(file,sample("symlink"));
        await reload("已读取");
        await check("symlink","installed");
        fs.writeFileSync(file,sample("not_installed"));
        await reload("已保留");
        await check("installed");
        await page.selectOption("#device","1");
        await check("not_installed");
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
        await page.selectOption("#device","1");
        await check("symlink");
        assert(requests.every(u => u === url || u === url+"api/profile"));
        requests.length = 0;
        await page.goto(pathToFileURL(path.join(__dirname,"index.html")).href);
        assert(await page.isHidden("#reload"));
        await check("unknown");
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
