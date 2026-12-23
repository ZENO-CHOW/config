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
type Profile = { version: 1; device: string; agents: Record<Agent, Record<string, State>> };
const ids = Object.keys(clients) as Agent[];
const states = Object.keys(labels) as State[];
const fileLimit = 1024 * 1024;

function blank(): Profile {
    const agents = {} as Profile["agents"];
    for (const id of ids) agents[id] = Object.create(null);
    return { version: 1, device: "", agents };
}

function object(value: unknown): value is Record<string, unknown> {
    return typeof value === "object" && !!value && !Array.isArray(value);
}

function parseConfig(raw: string): Profile {
    const source: unknown = JSON.parse(raw.replace(/^\uFEFF/, ""));
    const config = blank();
    if (!object(source) || source.version !== 1 || typeof source.device !== "string"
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
            if (value !== "unknown") config.agents[agent as Agent][name] = value as State;
        }
    }
    // 为当前目录的全部记录预留空间，避免接近上限的紧凑 JSON 重新导出后无法导入。
    const reserve = skills.reduce((sum,s) => sum + (s.id.length + 30) * ids.length, 256);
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
function markEdited(): void {
    if (registered === current) registered = undefined;
    edited.add(current);
    changed.add(current);
}

function stateOf(skill: Skill, agent: Agent): State {
    return current.agents[agent][skill.id] ?? "unknown";
}

function kind(state: State): "no" | "unknown" | "ok" {
    return state === "not_installed" ? "no" : state === "unknown" ? "unknown" : "ok";
}

function record(skill: Skill, agent: Agent, state: State): void {
    const items = current.agents[agent];
    if (state === "unknown") delete items[skill.id];
    else items[skill.id] = state;
    markEdited();
}

function serialize(template: boolean): string {
    return JSON.stringify(template ? blank() : current, null, 2) + "\n";
}
