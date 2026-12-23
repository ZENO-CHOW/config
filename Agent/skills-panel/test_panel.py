"""python3 -B test_panel.py 运行构建测试并打印自包含浏览器测试页路径，打开后应显示 PASS。"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from build import HERE, build, catalog

ROOT: Path = HERE.parent / "skills"


class TestPanel(unittest.TestCase):
    def test_real_directory(self) -> None:
        entries: dict[str, dict[str, str]] = {s["id"]: s for s in catalog(ROOT)}
        self.assertEqual(set(entries), {f.parent.name for f in ROOT.glob("*/SKILL.md")
                                        if not f.is_symlink() and not f.parent.is_symlink()})
        self.assertNotIn("configs", entries)
        self.assertEqual(entries["ai-code-inspection"]["display"], "AI Code Inspection")
        self.assertEqual(entries["business-flowchart-design"]["display"], "Business Flowchart Design")
        self.assertTrue(all(s["example"] and s["description"] for s in entries.values()))

    def test_new_skill_and_private_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root: Path = Path(tmp)
            new: Path = root / "fresh"
            new.mkdir()
            (new / "SKILL.md").write_text("---\nname: fresh\ndescription: >\n  新技能\n---\nPRIVATE",
                                           encoding="utf-8")
            (new / "agents").mkdir()
            (new / "agents/openai.yaml").write_text("interface:\n  default_prompt: PRIVATE\n")
            (root / "skills.local.json").write_text("PRIVATE")
            (root / "configs").mkdir()
            (root / "external").symlink_to(new, target_is_directory=True)
            data: list[dict[str, str]] = catalog(root)
            self.assertEqual([s["id"] for s in data], ["fresh"])
            self.assertEqual(data[0]["description"], "新技能")
            self.assertNotIn("PRIVATE", str(data))
            tracked = catalog(root, {"fresh/SKILL.md"})
            self.assertEqual(tracked[0]["display"], "")
            with self.assertRaises(ValueError):
                catalog(root, set())
            (new / "SKILL.md").write_text("---\nname: wrong\ndescription: bad\n---")
            with self.assertRaises(ValueError):
                catalog(root)

    def test_example_and_git(self) -> None:
        agents: dict = {key: {} for key in ("codex", "claude-code", "deepseek-harness", "opencode", "agy")}
        self.assertEqual(json.loads((HERE / "skills.example.json").read_text()),
                         {"version": 2, "device": "", "agents": agents, "installations": []})
        for name in ("skills.local.json", "skills.local (1).json", "../skills.local.json"):
            subprocess.run(["git", "check-ignore", "-q", name], cwd=HERE, check=True)
        self.assertEqual(subprocess.run(["git", "check-ignore", "-q", "skills.example.json"],
                                        cwd=HERE).returncode, 1)

    def test_offline_build(self) -> None:
        html: str = build()
        self.assertEqual(html, (HERE / "index.html").read_text(encoding="utf-8"),
                         "目录或代码已变化，请运行 python3 build.py")
        self.assertNotIn("connect-src", html)
        self.assertIn("default-src 'none'", html)
        self.assertNotRegex(html, r'https?://|/home/|/Users/|[a-zA-Z]:\\|<script src=|<link ')
        for name in ("工作电脑", "个人笔记本", "demo-legacy-flow", "config-demo", "PRIVATE"):
            self.assertNotIn(name, html)


def browser_test() -> Path:
    folder: Path = Path(tempfile.mkdtemp(prefix="skills-test-"))
    script: Path = folder / "tests.js"
    subprocess.run(["tsc", "--target", "ES2022", "--strict", "--outFile", str(script),
                    "browser-test.ts"], cwd=HERE, check=True)
    page: str = (HERE / "index.html").read_text(encoding="utf-8")
    target: Path = folder / "test.html"
    target.write_text(page.replace("<script>", "<script>" + script.read_text(encoding="utf-8")
                                   + "</script><script>", 1), encoding="utf-8")
    return target


if __name__ == "__main__":
    if not unittest.main(exit=False).result.wasSuccessful():
        raise SystemExit(1)
    print(browser_test())
