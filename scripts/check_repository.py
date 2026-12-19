#!/usr/bin/env python3
"""检查文档链接、YAML、Typst 包元数据与示例 BibTeX 的一致性。"""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
import urllib.parse
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
REQUIRED_DOCS = (
    "README.md",
    "CHANGELOG.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "RELEASING.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
)


def tracked_files(suffix: str) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    names = [item.decode("utf-8") for item in result.stdout.split(b"\0") if item]
    return [ROOT / name for name in names if name.lower().endswith(suffix)]


def strip_fenced_code(text: str) -> str:
    return re.sub(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$", "", text)


def check_markdown(path: Path, errors: list[str]) -> None:
    relative = path.relative_to(ROOT).as_posix()
    text = path.read_text(encoding="utf-8")
    body = strip_fenced_code(text)
    if "\ufffd" in body:
        errors.append(f"{relative}: 含替换字符 U+FFFD")
    if EMOJI.search(body):
        errors.append(f"{relative}: 含装饰性 emoji 或符号")
    if "<!-- Placeholder -->" in body or "example.com" in body:
        errors.append(f"{relative}: 含占位内容")

    for match in re.finditer(r"!?\[[^\]\n]*\]\(([^)\n]+)\)", body):
        target = match.group(1).strip()
        if target.startswith("<") and ">" in target:
            target = target[1 : target.index(">")]
        else:
            target = target.split(" ", 1)[0]
        if not target or target.startswith("#") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
            continue
        local = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not local:
            continue
        resolved = (path.parent / local).resolve()
        try:
            resolved.relative_to(ROOT)
        except ValueError:
            errors.append(f"{relative}: 本地链接逃出仓库: {target}")
            continue
        if not resolved.exists():
            errors.append(f"{relative}: 本地链接目标不存在: {target}")

    if path.name == "README.md":
        if len(text.splitlines()) > 250:
            errors.append("README.md: 超过 250 行，入口文档过长")
        if len(re.findall(r"(?m)^# ", body)) != 1:
            errors.append("README.md: 必须且只能有一个 H1")


def check_yaml(errors: list[str]) -> None:
    for path in sorted((ROOT / ".github").rglob("*.yml")) + sorted(
        (ROOT / ".github").rglob("*.yaml")
    ):
        relative = path.relative_to(ROOT).as_posix()
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{relative}: YAML 解析失败: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{relative}: 顶层必须是映射")
        elif "jobs" in data and "name" not in data:
            errors.append(f"{relative}: workflow 缺少 name")


def check_issue_forms(errors: list[str]) -> None:
    for name in ("bug_report.yml", "feature_request.yml"):
        path = ROOT / ".github" / "ISSUE_TEMPLATE" / name
        if not path.is_file():
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        ids: set[str] = set()
        for item in data.get("body", []):
            identifier = item.get("id")
            if identifier:
                if identifier in ids:
                    errors.append(f"{path.name}: 表单 id 重复: {identifier}")
                ids.add(identifier)
            validations = item.get("attributes", {}).get("validations", {})
            if "required" in validations and not isinstance(validations["required"], bool):
                errors.append(f"{path.name}: validations.required 必须是布尔值")
            if item.get("type") == "dropdown" and not item.get("attributes", {}).get("options"):
                errors.append(f"{path.name}: dropdown 缺少 options")
            if item.get("type") == "checkboxes" and not item.get("attributes", {}).get("options"):
                errors.append(f"{path.name}: checkboxes 缺少 options")


def check_package(errors: list[str]) -> None:
    try:
        with (ROOT / "typst.toml").open("rb") as handle:
            data = tomllib.load(handle)
        package = data["package"]
        template = data["template"]
        for key in ("name", "version", "entrypoint", "authors", "license", "description", "repository"):
            if not package.get(key):
                errors.append(f"typst.toml: package.{key} 缺失")
        template_path = ROOT / template.get("path", "")
        if not template.get("path") or not template_path.is_dir():
            errors.append("typst.toml: template.path 不存在")
        if not template.get("entrypoint") or not (template_path / template["entrypoint"]).is_file():
            errors.append("typst.toml: template.entrypoint 不存在")
        if not template.get("thumbnail") or not (ROOT / template["thumbnail"]).is_file():
            errors.append("typst.toml: template.thumbnail 不存在")
        if not (ROOT / package["entrypoint"]).is_file():
            errors.append("typst.toml: package.entrypoint 不存在")
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", package["version"]):
            errors.append("typst.toml: package.version 不是有效语义化版本")
    except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
        errors.append(f"typst.toml: 解析失败: {exc}")


def check_bibliography(errors: list[str]) -> None:
    bib_path = ROOT / "template" / "refs.bib"
    text = bib_path.read_text(encoding="utf-8")
    entries: list[tuple[str, int, int]] = []
    current_key: str | None = None
    depth = 0
    start_line = 0
    for number, line in enumerate(text.splitlines(), 1):
        key_match = re.match(r"^@\w+\{([^,]+),", line)
        if key_match and current_key is None:
            current_key = key_match.group(1).strip()
            start_line = number
        depth += line.count("{") - line.count("}")
        if current_key is not None and depth == 0:
            entries.append((current_key, start_line, number))
            current_key = None
        elif depth < 0:
            errors.append(f"template/refs.bib:{number}: 花括号不平衡")
            depth = 0
    if current_key is not None or depth != 0:
        errors.append(f"template/refs.bib:{start_line}: BibTeX 条目花括号不平衡")

    keys = [key for key, _, _ in entries]
    if len(keys) != len(set(keys)):
        errors.append("template/refs.bib: 存在重复的引用键")
    defined = set(keys)

    sample = (ROOT / "template" / "jlu-bachelor-thesis.typ").read_text(encoding="utf-8")
    cited = {
        key
        for key in re.findall(r"(?<![\w@])@([A-Za-z][\w-]*(?::[\w-]+)?)", sample)
        if ":" not in key
    }
    missing = sorted(cited - defined)
    if missing:
        errors.append(f"示例引用不存在于 refs.bib: {', '.join(missing)}")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            "仓库检查".encode(encoding)
        except (LookupError, UnicodeEncodeError):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")

    errors: list[str] = []
    for relative in REQUIRED_DOCS:
        if not (ROOT / relative).is_file():
            errors.append(f"缺少文档基础设施文件: {relative}")

    markdown = tracked_files(".md")
    if not markdown:
        errors.append("无法通过 git ls-files 找到 Markdown 文件")
    for path in markdown:
        check_markdown(path, errors)
    check_yaml(errors)
    check_issue_forms(errors)
    check_package(errors)
    check_bibliography(errors)

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"仓库检查失败：{len(errors)} 项", file=sys.stderr)
        return 1
    print(f"仓库检查通过：{len(markdown)} 个 Markdown 文件，YAML 与 BibTeX 校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
