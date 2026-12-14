"""Read-only consistency checks for Ledger Markdown files (Python 3.9+)."""
import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

PROGRESS = "需求进度（已完成/总数）"
BASE = "完整审查基线"
LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
STATES = {
    "REQ": {"待做", "进行中", "已完成", "部分完成", "已废弃"},
    "BUG": {"待修", "已修", "待现场验", "无法复现"},
}


def document(path, errors):
    lines = []
    fence = None
    for n, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            if not fence:
                fence = line[:3]
            elif line.startswith(fence):
                fence = None
        elif not fence:
            lines.append((n, line))
            for link in LINK.findall(re.sub(r"`[^`]*`", "", line)):
                target = unquote(link.split("#")[0].split("?")[0].strip("<>"))
                if not target or re.match(r"^(?:[a-zA-Z][\w+.-]*:|[/\\])", target):
                    continue
                if not (path.parent / target).exists():
                    errors.append(f"{path}:{n} 链接不存在 {target}")
    return lines


def tables(path, lines, errors):
    header = None
    for n, line in lines:
        if not line.startswith("|"):
            header = None
            continue
        cells = [s.strip().strip("`") for s in re.split(r"(?<!\\)\|", line[1:].removesuffix("|"))]
        if header is None:
            header = cells
            yield n, header, None
        elif all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        elif len(cells) != len(header):
            errors.append(f"{path}:{n} 表格列数不一致")
        else:
            yield n, header, dict(zip(header, cells))


def check_base(root, path, lines, expected, reviewed, errors):
    values = [line.split("：", 1)[1].strip().strip("`") for _, line in lines
              if line.startswith(BASE + "：")]
    if values != [expected]:
        errors.append(f"{path} 完整审查基线缺失或与总览不一致")
    if expected == "未审查":
        return
    if expected not in reviewed:
        errors.append(f"{path} 缺少对应的完整审查记录")
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", expected):
        errors.append(f"{path} 基线需要完整提交 SHA")
        return
    try:
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", expected, "HEAD"],
            cwd=root, capture_output=True, timeout=10,
        )
        if result.returncode:
            errors.append(f"{path} 基线不存在或不可从 HEAD 到达")
    except (OSError, subprocess.TimeoutExpired):
        errors.append(f"{path} 无法运行 Git 验证基线")


def check_module(root, path, summary, seen, errors):
    lines = document(path, errors)
    archive = root / "docs" / "history" / path.stem
    counts = Counter()
    reviewed = set()
    kinds = set()
    for source in [path, *sorted(archive.glob("*.md"))]:
        data = lines if source == path else document(source, errors)
        for n, header, row in tables(source, data, errors):
            if "目标提交" in header and row and row.get("类别") == "完整" and source == path:
                reviewed.add(row["目标提交"])
            if "ID" not in header or "状态" not in header:
                continue
            kind = "BUG" if "现象与根因" in header else "REQ" if "需求简述与核心规则" in header else None
            if not kind:
                continue
            if source == path:
                kinds.add(kind)
            if not row:
                continue
            loc = f"{source}:{n}"
            ident, state = row["ID"], row["状态"]
            if not re.fullmatch(kind + r"-[\w-]+-[0-9]{3,}", ident):
                errors.append(f"{loc} 编号格式错误 {ident}")
            if ident in seen:
                errors.append(f"{loc} 重复编号 {ident}，首次见 {seen[ident]}")
            seen.setdefault(ident, loc)
            if state not in STATES[kind]:
                errors.append(f"{loc} 非法状态 {state}")
            counts[kind, state] += 1
    if kinds != set(STATES):
        errors.append(f"{path} 需求表或 Bug 表缺失，定制格式需人工复核")
    total = sum(counts["REQ", s] for s in STATES["REQ"] - {"已废弃"})
    progress = f"{counts['REQ', '已完成']}/{total}"
    bugs = counts["BUG", "待修"] + counts["BUG", "待现场验"]
    for key, value in [(PROGRESS, progress), ("未关闭 Bug", str(bugs))]:
        if summary.get(key, "").replace(" ", "") != value:
            errors.append(f"{path} {key} 应为 {value}")
    if BASE in summary:
        check_base(root, path, lines, summary[BASE], reviewed, errors)
    elif any(line.startswith(BASE + "：") for _, line in lines):
        errors.append(f"{path} 总览缺少完整审查基线列")


def validate(root):
    docs = root / "docs"
    overview = docs / "OVERVIEW.md"
    errors, seen, registered = [], {}, set()
    found = False
    for n, header, row in tables(overview, document(overview, errors), errors):
        if "台账文档" not in header:
            continue
        found = True
        if not row:
            required = {PROGRESS, "未关闭 Bug"}
            if not required.issubset(header) or not {BASE, "最近审查水位线"}.intersection(header):
                errors.append(f"{overview}:{n} 总览表缺列")
            continue
        link = LINK.search(row["台账文档"])
        target = unquote(link[1].split("#")[0]) if link else ""
        if not re.fullmatch(r"(?:\./)?modules/[^/\\:]+\.md", target) or target.endswith("/_template.md"):
            errors.append(f"{overview}:{n} 无效模块链接")
            continue
        path = docs / target
        if path in registered:
            errors.append(f"{overview}:{n} 重复模块 {path.name}")
        elif path.is_file():
            check_module(root, path, row, seen, errors)
        registered.add(path)
    if not found:
        errors.append(f"{overview} 缺少总览表")
    for path in sorted((docs / "modules").glob("*.md")):
        if path.name != "_template.md" and path not in registered:
            errors.append(f"{path} 未登记到总览")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    try:
        errors = validate(args.root.resolve())
    except (OSError, UnicodeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print("Ledger 结构校验通过")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
