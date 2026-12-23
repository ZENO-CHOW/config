"""Record one verified directory symlink in the local skills panel v1 profile."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sys
import tempfile

AGENTS = ("codex", "claude-code", "deepseek-harness", "opencode", "agy")
STATES = ("unknown", "symlink", "copy", "installed", "not_installed")
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")
LIMIT = 1024 * 1024


def device_name(value):
    if (not isinstance(value, str) or len(value.encode("utf-16-le")) > 60
            or re.search(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]", value)):
        raise ValueError("invalid device alias (maximum 30 UTF-16 units)")
    return value.strip()


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def read_profile(path, *, writable=True):
    if path.is_symlink():
        raise ValueError("refusing a profile symlink")
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    if not path.is_file() or info.st_size > LIMIT:
        raise ValueError("expected a regular profile up to 1 MiB")
    if writable and (not info.st_mode & 0o222 or not os.access(path, os.W_OK)):
        raise ValueError("profile is read-only")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("profile exceeds 1 MiB")
    return raw


class DeviceMismatch(ValueError):
    pass


def current_device():
    device = device_name(os.getenv("SKILLS_PANEL_DEVICE", socket.gethostname()))
    if not device:
        raise ValueError("set a non-empty SKILLS_PANEL_DEVICE")
    return device


def parse_profile(raw, device):
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    if (not isinstance(data, dict) or set(data) != {"version", "device", "agents"}
            or type(data["version"]) is not int or data["version"] != 1
            or not isinstance(data["agents"], dict)):
        raise ValueError("expected a skills panel version 1 profile")
    previous = device_name(data["device"])
    if previous and previous != device:
        raise DeviceMismatch("device mismatch; check SKILLS_PANEL_DEVICE and SKILLS_PANEL_FILE")
    for key, entries in data["agents"].items():
        if key not in AGENTS or not isinstance(entries, dict):
            raise ValueError("invalid agent or records")
        if any(not NAME.fullmatch(k) or v not in STATES for k, v in entries.items()):
            raise ValueError("invalid skill name or state")
    return data


def merge(raw, device, agent, name):
    if raw is None:
        data = dict(version=1, device=device, agents={key: {} for key in AGENTS})
    else:
        data = parse_profile(raw, device)
    data["device"] = device
    data["agents"].setdefault(agent, {})[name] = "symlink"
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    # config.ts expands missing agents and reserves space for all catalog cells.
    catalog = Path(__file__).resolve().parents[2]
    reserve = 512 + sum((len(p.parent.name) + 30) * len(AGENTS)
                        for p in catalog.glob("*/SKILL.md"))
    if len(encoded) + reserve > LIMIT:
        raise ValueError("profile too large for panel import")
    return encoded


def profile_path(source=None, root=None):
    if "SKILLS_PANEL_FILE" in os.environ:
        path = Path(os.environ["SKILLS_PANEL_FILE"])
    else:
        state = (Path(os.environ["LOCALAPPDATA"]) if os.name == "nt"
                 else Path.home() / ".local/state")
        path = state / "skills-panel/skills.local.json"
    if not path.is_absolute() or path.suffix.lower() != ".json":
        raise ValueError("SKILLS_PANEL_FILE must be an absolute local JSON file path")
    path = path.parent.resolve() / path.name
    for parent in path.parents:
        git = parent / ".git"
        if (parent in (source, root) or git.is_file() or (git / "HEAD").is_file()
                or (parent / "Agent/skills").is_dir()
                or (parent / ".stfolder").exists()
                or parent.name.lower() in ("onedrive", "dropbox", "icloud drive", "google drive")):
            raise ValueError(f"keep the profile outside repositories, skills and sync folders: {path}")
    for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.getenv(key) and Path(os.environ[key]).resolve() in path.parents:
            raise ValueError("keep the profile outside OneDrive")
    return path


def update(path, device, agent, name):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = path.with_name(path.name + ".lock")
    try:
        lock.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        raise ValueError(f"profile busy; check lock before retrying: {lock}") from None
    try:
        raw = read_profile(path)
        content = merge(raw, device, agent, name)
        if raw == content:
            return
        output = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        temp = Path(output.name)
        try:
            with output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
            if read_profile(path) != raw:
                raise ValueError("profile changed during update; retry")
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    finally:
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=AGENTS)
    parser.add_argument("source", type=Path)
    parser.add_argument("link", type=Path)
    args = parser.parse_args()
    source, link = args.source.resolve(strict=True), args.link
    if (not link.is_symlink() or link.name != args.source.name or not NAME.fullmatch(link.name)
            or link.resolve(strict=True) != source or not source.is_dir()
            or not (source / "SKILL.md").is_file()
            or (link / "SKILL.md").read_bytes() != (source / "SKILL.md").read_bytes()):
        raise ValueError(f"invalid skill name, link or manifest: {link}")

    root = link.parent.resolve(strict=True)
    codex = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "skills"
    known = {"codex": codex, "claude-code": Path(os.getenv("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "skills",
             "opencode": Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "opencode/skills"}
    matches = [key for key, folder in known.items() if folder.is_absolute() and folder.resolve() == root]
    if not matches and not args.agent:
        print(f"Registration skipped for {link}: unknown destination; specify --agent after verification",
              file=sys.stderr)
        return
    if len(matches) > 1 or (matches and args.agent and args.agent not in matches):
        raise ValueError("shared destination or conflicting agent; check paths")
    agent = args.agent or matches[0]
    device = current_device()
    path = profile_path(source, root)
    update(path, device, agent, link.name)
    print(f"Registered {agent}/{link.name} = symlink in {path}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        sys.exit(f"Registration failed: {error}")
