import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "validate-ledger.py"
TEMPLATE = SKILL.parent / "ledger-init" / "TEMPLATES.md"


class LedgerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        docs = self.root / "docs"
        self.overview = docs / "OVERVIEW.md"
        self.module = docs / "modules" / "orders.md"
        self.archive = docs / "history" / "orders" / "requirements.md"
        self.module.parent.mkdir(parents=True)
        text = TEMPLATE.read_text(encoding="utf-8")
        blocks = re.findall(r"```markdown\n(.*?)```", text, re.S)
        for path, marker in [(self.overview, "台账文档"), (self.module, "需求与实现清单")]:
            block = next(s for s in blocks if marker in s)
            block = block.replace("<slug>", "orders").replace("<PREFIX>", "ORD")
            path.write_text(re.sub(r"<[^>]+>", "订单", block), encoding="utf-8")

    def edit(self, path, old, new):
        content = path.read_text(encoding="utf-8")
        self.assertIn(old, content)
        path.write_text(content.replace(old, new), encoding="utf-8")

    def check(self, code=0, *messages):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(self.root)],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stderr)
        for message in messages:
            self.assertIn(message, result.stderr)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def test_template_is_read_only(self):
        files = [self.module, self.overview]
        before = [p.read_bytes() for p in files]
        self.check()
        self.assertEqual(before, [p.read_bytes() for p in files])

    def test_legacy(self):
        self.edit(self.overview, "完整审查基线", "最近审查水位线")
        self.edit(self.overview, "未审查", "`abc1234`")
        self.edit(self.module, "完整审查基线：未审查", "")
        self.edit(self.module, "自动验证 | 人工验收与遗留缺口", "验收状态与遗留缺口")
        self.edit(self.module, "| --- | --- | --- | --- | --- | --- |\n\n## Bug",
                  "| --- | --- | --- | --- | --- |\n| `REQ-ORD-001` | 内容 | `已完成` | 代码 | 待验 |\n\n## Bug")
        self.edit(self.overview, "0/0", "`1/1`")
        self.check()

    def test_history_and_open_bugs(self):
        self.archive.parent.mkdir(parents=True)
        self.archive.write_text("| ID | 需求简述与核心规则 | 状态 | 实现摘要 | 验收 |\n"
                                "| --- | --- | --- | --- | --- |\n"
                                "| REQ-ORD-001 | a\\|b | 已完成 | 已合并 | 通过 |\n"
                                "| REQ-ORD-002 | c | 已废弃 | 无 | 无 |\n", encoding="utf-8")
        self.edit(self.module, "\n\n## 代码审查水位线",
                  "\n| BUG-ORD-001 | 1 | 刷新 | 待现场验 | 无 |\n\n## 代码审查水位线")
        self.check(1, "应为 1/1", "应为 1")
        self.edit(self.overview, "0/0 | 0", "1/1 | 1")
        self.check()
        self.edit(self.module, "\n\n## Bug", "\n| REQ-ORD-001 | a | 已完成 | x | x | x |\n\n## Bug")
        self.check(1, "重复编号")

    def test_bad_data(self):
        self.edit(self.module, "\n\n## Bug", "\n| REQ-ORD-X | a | 完工 | x | x | x |\n\n## Bug")
        self.edit(self.module, "关联技术契约", "[契约](../specs/missing.md)")
        self.check(1, "链接不存在", "编号格式错误", "非法状态")

    def test_unregistered_and_broken_links(self):
        self.edit(self.overview, "orders.md", "missing.md")
        self.check(1, "链接不存在", "未登记到总览")

    def test_review_coverage(self):
        self.git("init", "-q")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "--no-gpg-sign", "-qm", "base")
        sha = self.git("rev-parse", "HEAD")
        self.edit(self.overview, "未审查", sha)
        self.check(1, "与总览不一致")
        self.edit(self.module, "完整审查基线：未审查", "完整审查基线：" + sha)
        with self.module.open("a", encoding="utf-8") as out:
            out.write(f"| 2026-01-01 | 局部 | {sha} | api | 通过 | 无 | 无 |\n")
        self.check(1, "缺少对应的完整审查记录")
        self.edit(self.module, "| 局部 |", "| 完整 |")
        self.check()
        for path in (self.module, self.overview):
            self.edit(path, sha, "f" * 40)
        self.check(1, "不可从 HEAD 到达")


if __name__ == "__main__":
    unittest.main()
