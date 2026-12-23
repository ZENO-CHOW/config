const clients = {
    codex: "Codex", "claude-code": "Claude Code", "deepseek-harness": "DeepSeek Harness",
    opencode: "OpenCode", agy: "agy"
};
const labels = {
    unknown: "未核对", symlink: "软链接", copy: "文件副本",
    installed: "已安装（方式不明）", not_installed: "未安装"
};
type Agent = keyof typeof clients;
type State = keyof typeof labels;
type Installation = {
    agent: Agent; skill: string; scope: "user" | "repo" | "unknown";
    method: "symlink" | "copy" | "unknown"; repoRoot?: string;
};
type Profile = { version: 2; installations: Installation[]; device: string; agents: Record<Agent, Record<string, State>> };
const ids = Object.keys(clients) as Agent[];
const states = Object.keys(labels) as State[];
const fileLimit = 1024 * 1024;

function blank(): Profile {
    const agents = {} as Profile["agents"];
    for (const id of ids) agents[id] = Object.create(null);
    return { version: 2, device: "", agents, installations: [] };
}

function object(value: unknown): value is Record<string, unknown> {
    return typeof value === "object" && !!value && !Array.isArray(value);
}

function kind(state: State): "no" | "unknown" | "ok" {
    return state === "not_installed" ? "no" : state === "unknown" ? "unknown" : "ok";
}

function locationKey(row: Installation): string {
    if (row.scope !== "repo" && !("repoRoot" in row)) return row.scope;
    const root = row.repoRoot;
    if (row.scope !== "repo" || typeof root !== "string"
        || /[\x00-\x1f\u202a-\u202e\u2066-\u2069]/.test(root)
        || !/^(\/|[A-Za-z]:[\\/]|\\\\[^\\/]+[\\/][^\\/]+)/.test(root)) {
        throw Error("仓库级安装需要完整的仓库根目录。");
    }
    const path = root.startsWith("/") ? root : root.replaceAll("\\","/").toLowerCase();
    if (path.split("/").some(p => p === "." || p === "..")) throw Error("请规范仓库根目录。");
    return "repo:" + path.replace(/\/+/g,"/").replace(/\/$/,"");
}

function validateInstallations(config: Profile, rows: unknown): void {
    if (!Array.isArray(rows)) throw Error("缺少安装明细。");
    const seen = new Map<string, Installation>();
    const summaries = new Map<string, State>();
    for (const value of rows) {
        if (!object(value) || Object.keys(value).some(k => !["agent","skill","scope","method","repoRoot"].includes(k))
            || typeof value.agent !== "string" || !Object.hasOwn(clients,value.agent)
            || typeof value.skill !== "string" || !/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(value.skill)
            || typeof value.scope !== "string" || !["user","repo","unknown"].includes(value.scope)
            || typeof value.method !== "string" || !["symlink","copy","unknown"].includes(value.method)) {
            throw Error("安装明细格式无效。");
        }
        const row = value as Installation;
        const pair = row.agent + "/" + row.skill;
        const key = pair + "/" + locationKey(row);
        const last = seen.get(key);
        if (last && last.method !== row.method) throw Error("同一位置的安装方式冲突。");
        if (last) continue;
        seen.set(key,row);
        const method = row.method === "unknown" ? "installed" : row.method;
        summaries.set(pair, summaries.has(pair) && summaries.get(pair) !== method ? "installed" : method);
    }
    config.installations = Array.from(seen.values());
    for (const {agent,skill} of config.installations) {
        config.agents[agent][skill] ??= summaries.get(agent+"/"+skill)!;
    }
    for (const agent of ids) {
        for (const [skill,state] of Object.entries(config.agents[agent])) {
            const summary = summaries.get(agent+"/"+skill);
            if (summary !== (kind(state) === "ok" ? state : undefined)) throw Error("安装明细与状态不符。");
        }
    }
}

function unverified(agent: Agent, skill: string, state: State): Installation {
    return {agent, skill, scope:"unknown", method:state === "symlink" || state === "copy" ? state : "unknown"};
}

function parseConfig(raw: string): Profile {
    const source: unknown = JSON.parse(raw.replace(/^\uFEFF/, ""));
    // JSON.parse keeps only the last duplicate key. Check the validated JSON tokens
    // before accepting a file so an earlier installations array cannot disappear.
    const objects: Set<string>[] = [];
    for (const [token] of raw.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}]/g)) {
        if (token === "{") objects.push(new Set());
        else if (token === "}") objects.pop();
        else if (token.endsWith(":")) {
            const key = JSON.parse(token.slice(0,-1));
            const keys = objects.at(-1)!;
            if (keys.has(key)) throw Error("配置字段重复。");
            keys.add(key);
        }
    }
    const config = blank();
    if (!object(source) || (source.version !== 1 && source.version !== 2)
        || (source.version === 1 && "installations" in source) || typeof source.device !== "string"
        || source.device.length > 30 || /[\x00-\x1f\u202a-\u202e\u2066-\u2069]/.test(source.device)
        || !object(source.agents) || Object.keys(source).some(k => !Object.hasOwn(config, k))) {
        throw Error("请检查配置版本、设备别名和字段。");
    }
    config.device = source.device.trim();
    for (const [agent, entries] of Object.entries(source.agents)) {
        if (!Object.hasOwn(clients, agent) || !object(entries)) throw Error("智能体或记录格式无效。");
        for (const [name, value] of Object.entries(entries)) {
            if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(name)
                || typeof value !== "string" || !Object.hasOwn(labels, value)) {
                throw Error("技能标识或安装状态无效。");
            }
            config.agents[agent as Agent][name] = value as State;
            if (source.version === 1 && kind(value as State) === "ok") {
                config.installations.push(unverified(agent as Agent,name,value as State));
            }
        }
    }
    if (source.version === 2) validateInstallations(config, source.installations);
    // 为当前目录的全部记录预留空间，避免接近上限的紧凑 JSON 重新导出后无法导入。
    const reserve = skills.reduce((sum,s) => sum + (2 * s.id.length + 160) * ids.length, 256);
    if (new Blob([JSON.stringify(config,null,2)]).size + reserve > fileLimit) {
        throw Error("展开后超过配置容量，请减少目录外记录。");
    }
    return config;
}

const profiles: Profile[] = [blank()];
const changed = new Set<Profile>();
let current = profiles[0];

// Only a pristine server snapshot may be replaced, even after an export.
const edited = new WeakSet<Profile>();
let registered: Profile | undefined;
function profileLabel(f: Profile, index: number): string {
    return `${index+1} · ${f === registered ? "登记 · " : ""}${f.device || "未命名设备"}`;
}

function currentLabel(): string {
    return profiles.length > 1 ? profileLabel(current, profiles.indexOf(current)) : current.device || "当前设备";
}

function markEdited(): void {
    if (registered === current) registered = undefined;
    edited.add(current);
    changed.add(current);
}

function stateOf(skill: Skill, agent: Agent): State {
    return current.agents[agent][skill.id] ?? "unknown";
}

function record(skill: Skill, agent: Agent, state: State): void {
    // The compact editor submits all five cells, including unchanged summaries.
    if (stateOf(skill,agent) === state) return;
    const items = current.agents[agent];
    const same = (row: Installation) => row.agent === agent && row.skill === skill.id;
    const rows = current.installations.filter(same);
    if (kind(state) === "ok") {
        const entry = unverified(agent,skill.id,state);
        if (!rows.length) current.installations.push(entry);
        else for (const row of rows) row.method = entry.method;
    } else {
        current.installations = current.installations.filter(row => !same(row));
    }
    if (state === "unknown") delete items[skill.id];
    else items[skill.id] = state;
    markEdited();
}

function serialize(template: boolean): string {
    return JSON.stringify(template ? blank() : current, null, 2) + "\n";
}
