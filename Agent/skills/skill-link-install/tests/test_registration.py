"""Run with python3 -B tests/test_registration.py from skill-link-install."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PANEL = SCRIPTS.parents[2] / "skills-panel/index.html"
REGISTER = [sys.executable, "-I", SCRIPTS / "register-link.py"]


class Registration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="skill test ")
        self.addCleanup(tmp.cleanup)
        self.home = home = Path(tmp.name)
        self.root = home / "codex/skills"
        self.profile = home / "state/skills.local.json"
        self.env = dict(os.environ, HOME=str(home), USERPROFILE=str(home),
                        LOCALAPPDATA=str(home), CODEX_HOME=str(self.root.parent),
                        XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"),
                        XDG_CACHE_HOME=str(home / ".cache"), POWERSHELL_TELEMETRY_OPTOUT="1",
                        SKILLS_PANEL_FILE=str(self.profile), SKILLS_PANEL_DEVICE="测试设备")
        self.a, self.b = (home / "source" / name for name in ("skill-link-install", "external"))
        for skill in (self.a, self.b):
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(f"---\nname: {skill.name}\n---\n")

    def command(self, args, success=True, stdin=None):
        result = subprocess.run(args, env=self.env, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return result.stdout

    def read(self):
        return json.loads(self.profile.read_bytes())

    def test_locations_and_upgrade(self):
        self.profile.parent.mkdir()
        self.profile.write_bytes(b'{"version":1,"device":"","agents":{"agy":{"old":"installed","other":"copy"}}}')
        self.profile.chmod(0o600)
        (self.a.parent / ".git").mkdir()
        (self.a.parent / ".git/HEAD").touch()
        for folder in (self.root, self.home / "one/.agents/skills", self.home / "two/.codex/skills"):
            folder.mkdir(parents=True)
            if folder != self.root:
                (folder.parent.parent / ".git").write_text("gitdir: elsewhere")
            link = folder / self.a.name
            link.symlink_to(self.a, target_is_directory=True)
            cmd = [*REGISTER, "--agent", "codex", self.a, link]
            self.command(cmd)
            self.command(cmd)
        data = self.read()
        self.assertEqual(data["version"], 2)
        rows = data["installations"]
        self.assertEqual([i["scope"] for i in rows], ["unknown", "unknown", "user", "repo", "repo"])
        self.assertEqual([i.get("repoRoot") for i in rows[2:]],
                         [None, str(self.home / "one"), str(self.home / "two")])
        self.assertEqual([i["method"] for i in rows[:2]], ["unknown", "copy"])
        rows[2]["method"] = "copy"
        data["agents"]["codex"][self.a.name] = "installed"
        self.profile.write_text(json.dumps(data))
        self.command(cmd)
        self.assertEqual(data, self.read())
        for bad in (dict(rows[-1], repoRoot="../repo"), dict(rows[-1], scope="user"),
                    dict(rows[-1], method="copy"), dict(rows[-1], repoRoot=None)):
            raw = json.dumps(dict(data, installations=rows + [bad])).encode()
            self.profile.write_bytes(raw)
            self.command(cmd, False)
            self.assertEqual(raw, self.profile.read_bytes())

    def test_failed_replace(self):
        update = runpy.run_path(str(REGISTER[-1]))["update"]
        self.profile.parent.mkdir()
        raw = b'{"version":1,"device":"","agents":{"agy":{"keep":"copy"}}}'
        self.profile.write_bytes(raw)
        with patch("os.replace", side_effect=PermissionError("read only")), self.assertRaises(PermissionError):
            update(self.profile, "test", "codex", self.a.name)
        self.assertEqual(self.profile.read_bytes(), raw)
        self.assertEqual(list(self.profile.parent.iterdir()), [self.profile])

    def test_sync_and_protection(self):
        self.root.mkdir(parents=True)
        link = self.root / self.a.name
        self.command([*REGISTER, self.a, self.a], False)
        self.assertFalse(self.profile.exists())
        link.symlink_to(self.a, target_is_directory=True)
        cmd = [*REGISTER, self.a, link]
        self.command(cmd)
        data = self.read()
        data["installations"][0]["method"] = "copy"
        data["agents"]["codex"].update({self.a.name: "copy", "legacy": "unknown"})
        data["agents"]["agy"][self.a.name] = "not_installed"
        self.profile.write_text(json.dumps(data), encoding="utf-8-sig")
        (self.a / "SKILL.md").write_text("updated")
        self.command(cmd)
        data["installations"][0]["method"] = "symlink"
        data["agents"]["codex"][self.a.name] = "symlink"
        self.assertEqual(self.read(), data)
        before = self.profile.stat().st_mtime_ns
        self.command(cmd)
        self.assertEqual(self.profile.stat().st_mtime_ns, before)
        self.command([*REGISTER, self.b, link], False)
        self.command([*REGISTER, "--agent", "agy", self.a, link], False)
        raw = self.profile.read_bytes()
        lock = self.profile.with_suffix(".json.lock")
        lock.touch()
        self.command(cmd, False)
        self.assertEqual(self.profile.read_bytes(), raw)
        lock.unlink()
        for bad in (b"", b"{", b" " * 1048577, b'{"version":1,"version":1,"device":"","agents":{}}',
                    raw.replace(b'"version": 2', b'"version": 3'), raw.replace(b'"agy"', b'"other"'),
                    raw.replace(b'"symlink"', b'"invalid"'), raw.replace(b'"legacy"', b'"bad id"'),
                    json.dumps(dict(data, device="another")).encode()):
            self.profile.write_bytes(bad)
            self.command(cmd, False)
            self.assertEqual(self.profile.read_bytes(), bad)
        for unsafe in (self.root, self.a, self.home / "Dropbox", self.home / "repo"):
            if unsafe.name == "repo":
                unsafe.mkdir()
                (unsafe / ".git").write_text("gitdir: worktree")
            path = unsafe / "private.json"
            self.env["SKILLS_PANEL_FILE"] = str(path)
            self.command(cmd, False)
            self.assertFalse(path.exists())

    @unittest.skipUnless(os.name == "posix", "GNU Bash installer")
    def test_bash(self):
        install = SCRIPTS / "install-skill-links.sh"
        custom = self.home / "custom"
        self.assertIn(b"skipped", self.command([install, custom, self.a]))
        self.assertFalse(self.profile.exists())
        self.command([install, "--agent", "deepseek-harness", custom, self.a])
        self.assertEqual(self.read()["agents"]["deepseek-harness"], {self.a.name: "symlink"})
        self.root.mkdir(parents=True)
        conflict = self.root / self.b.name
        conflict.touch()
        cmd = [install, self.root, self.a, self.b]
        self.command(cmd, False)
        self.assertFalse((self.root / self.a.name).exists())
        self.assertEqual(self.read()["agents"]["codex"], {})
        conflict.unlink()
        # Inject a failure on the second link after all preflight checks pass.
        fake = self.home / "ln"
        fake.write_text(f'#!/bin/sh\ncase "$3" in */external) exit 1;; esac\nexec "{shutil.which("ln")}" "$@"\n')
        fake.chmod(0o700)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]
        self.command(cmd, False)
        self.assertEqual(self.read()["agents"]["codex"], {self.a.name: "symlink"})
        fake.unlink()
        self.assertIn(b"Reused", self.command(cmd))
        self.assertEqual(self.read()["agents"]["codex"], {self.a.name: "symlink", self.b.name: "symlink"})

    @unittest.skipUnless(shutil.which("pwsh"), "requires PowerShell")
    def test_powershell(self):
        self.env.update(INSTALLER=str(SCRIPTS / "Install-SkillLinks.ps1"), A=str(self.a), B=str(self.b))
        cmd = ["pwsh", "-NoProfile", "-Command",
               "& $env:INSTALLER -SourceDirectories @($env:A,$env:B) -DestinationRoot $env:HOME/custom -Agent agy"]
        self.assertIn(b"Created", self.command(cmd))
        self.assertEqual(self.read()["agents"]["agy"], {self.a.name: "symlink", self.b.name: "symlink"})
        self.assertIn(b"Reused", self.command(cmd))
        self.profile.write_bytes(b"invalid")
        self.command(cmd, False)
        self.assertEqual(self.profile.read_bytes(), b"invalid")

    @unittest.skipUnless(PANEL.exists() and shutil.which("node"), "requires panel and Node.js")
    def test_default_and_panel_import(self):
        del self.env["SKILLS_PANEL_FILE"]
        state = self.home if os.name == "nt" else self.home / ".local/state"
        self.profile = state / "skills-panel/skills.local.json"
        self.root.mkdir(parents=True)
        link = self.root / self.a.name
        link.symlink_to(self.a, target_is_directory=True)
        self.command([*REGISTER, self.a, link])
        self.assertEqual(self.read()["device"], "测试设备")
        html = PANEL.read_text(encoding="utf-8")
        catalog = html.split('id="catalog">')[1].split("</script>")[0]
        parser = html[html.index("const clients ="):html.index("const profiles =")]
        script = ("const skills = " + catalog + ";\n" + parser +
                  "const data = parseConfig(require('fs').readFileSync(process.argv[2],'utf8'));"
                  "if (data.agents.codex['skill-link-install'] !== 'symlink') process.exit(1)")
        self.command(["node", "-", self.profile], stdin=script.encode())


if __name__ == "__main__":
    unittest.main()
