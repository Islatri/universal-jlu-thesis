#!/usr/bin/env python3
"""构建可独立解压使用的发布归档，以及 Typst Universe 注册表目录。"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")

SHARED_FILES = (
    "typst.toml",
    "lib.typ",
    "LICENSE",
    "README.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "AGENTS.md",
    "RELEASING.md",
    "thumbnail.png",
)
SHARED_DIRS = ("core", "assets", "template", "docs")
ARCHIVE_ONLY_FILES = ("compile.cmd", "watch.cmd")
ARCHIVE_ONLY_DIRS = ("tools", "scripts", "tests")
EXCLUDED_NAMES = {".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pdf", ".pyc"}


def read_package(root: Path = ROOT) -> dict:
    with (root / "typst.toml").open("rb") as handle:
        data = tomllib.load(handle)
    package = data.get("package")
    if not isinstance(package, dict):
        raise ValueError("typst.toml 缺少 [package]")
    for key in ("name", "version", "entrypoint"):
        if not isinstance(package.get(key), str) or not package[key]:
            raise ValueError(f"typst.toml 的 package.{key} 缺失或不是字符串")
    if not SEMVER.fullmatch(package["version"]):
        raise ValueError(f"不支持的版本号: {package['version']}")
    return package


def select_sources(root: Path, *, archive: bool) -> list[tuple[Path, Path]]:
    """只选择 Git 跟踪或未被忽略的新文件，绝不把忽略文件打进归档。"""
    files = SHARED_FILES + (ARCHIVE_ONLY_FILES if archive else ())
    dirs = SHARED_DIRS + (ARCHIVE_ONLY_DIRS if archive else ())
    try:
        result = subprocess.run(
            [
                "git",
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                *files,
                *dirs,
            ],
            cwd=root,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("无法通过 Git 枚举发布文件；请在 Git 工作区中运行构建") from exc

    selected: list[tuple[Path, Path]] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        relative = Path(raw.decode("utf-8"))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Git 返回了不安全的路径: {relative}")
        if relative.parts[0] not in dirs and not (
            len(relative.parts) == 1 and relative.parts[0] in files
        ):
            continue
        if (
            relative.name in EXCLUDED_NAMES
            or "__pycache__" in relative.parts
            or relative.suffix.lower() in EXCLUDED_SUFFIXES
        ):
            continue
        source = root / relative
        if not source.is_file():
            continue
        if source.is_symlink():
            raise ValueError(f"发布文件不能是符号链接: {relative}")
        selected.append((relative, source))
    return selected


def prepare_registry_template(destination: Path, version: str) -> None:
    """注册表包 init 后只会复制 template/，因此模板必须自包含且使用自身包规格。"""
    path = destination / "template" / "jlu-bachelor-thesis.typ"
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    old = '#import "../lib.typ": jlu-bachelor, formula'
    new = f'#import "@preview/universal-jlu-thesis:{version}": jlu-bachelor, formula'
    if text.count(old) != 1:
        raise ValueError("模板入口必须且只能包含一次相对 lib.typ 导入")
    text = text.replace(old, new, 1)
    if '/assets/images/logo.png' not in text:
        raise ValueError("模板入口没有找到预期的项目根 logo.png 引用")
    logo = destination / "template" / "assets" / "images" / "logo.png"
    logo.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(destination / "assets" / "images" / "logo.png", logo)
    path.write_text(text, encoding="utf-8", newline="\n")


def stage_package(
    root: Path, destination: Path, *, archive: bool, version: str | None = None
) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for relative, source in select_sources(root, archive=archive):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for required in ("typst.toml", "lib.typ", "LICENSE", "README.md"):
        if not (destination / required).is_file():
            raise FileNotFoundError(f"缺少发布所需文件: {required}")
    if not archive:
        if version is None:
            raise ValueError("注册表打包需要目标版本")
        prepare_registry_template(destination, version)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_zip(source: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(source.parent).as_posix())


def make_targz(source: Path, target: Path) -> None:
    with tarfile.open(target, "w:gz") as archive:
        archive.add(source, arcname=source.name)


def write_release_notes(
    target: Path, package: dict, archive_names: tuple[str, str], sums: dict[str, str]
) -> None:
    name = package["name"]
    version = package["version"]
    repository = package.get("repository", "").rstrip("/")
    changelog = f"{repository}/blob/v{version}/CHANGELOG.md" if repository else "CHANGELOG.md"
    lines = [
        f"# {name} v{version}",
        "",
        "## 下载",
        "",
        f"- `{archive_names[0]}`：Linux/macOS 用户推荐。",
        f"- `{archive_names[1]}`：Windows 用户推荐。",
        "",
        "解压后可在目录根执行：",
        "",
        "```bash",
        "typst compile --root . template/jlu-bachelor-thesis.typ",
        "```",
        "",
        "## SHA256 校验和",
        "",
        "```text",
        f"{sums[archive_names[0]]}  {archive_names[0]}",
        f"{sums[archive_names[1]]}  {archive_names[1]}",
        "```",
        "",
        "Windows PowerShell 可使用 `Get-FileHash <文件> -Algorithm SHA256` 校验；",
        "Linux/macOS 可执行 `sha256sum -c SHA256SUMS.txt`。",
        "",
        "## 变更记录",
        "",
        f"详见 [CHANGELOG.md]({changelog})。",
        "",
    ]
    target.write_text("\n".join(lines), encoding="utf-8")


def build(root: Path, output: Path, *, expected_version: str | None, registry: bool) -> None:
    package = read_package(root)
    version = package["version"]
    if expected_version is not None and expected_version != version:
        raise ValueError(f"发布版本不匹配: 期望 {expected_version}，typst.toml 为 {version}")

    output = output.resolve()
    if output == root or output == root.parent:
        raise ValueError("输出目录不能是仓库根目录或它的父目录")
    output.mkdir(parents=True, exist_ok=True)

    staging = output / "_staging"
    if staging.exists():
        shutil.rmtree(staging)

    base_name = f"{package['name']}-{version}"
    archive_root = staging / base_name
    stage_package(root, archive_root, archive=True)

    zip_name = f"{base_name}.zip"
    tar_name = f"{base_name}.tar.gz"
    zip_path = output / zip_name
    tar_path = output / tar_name
    make_zip(archive_root, zip_path)
    make_targz(archive_root, tar_path)
    sums = {zip_name: sha256(zip_path), tar_name: sha256(tar_path)}
    (output / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sums[name]}  {name}" for name in (tar_name, zip_name)) + "\n",
        encoding="utf-8",
    )
    write_release_notes(output / "RELEASE_NOTES.md", package, (tar_name, zip_name), sums)

    if registry:
        registry_root = output / "registry" / package["name"] / version
        if registry_root.parent.exists():
            shutil.rmtree(registry_root.parent)
        stage_package(root, registry_root, archive=False, version=version)

    shutil.rmtree(staging)
    print(f"已构建 {tar_name}（{tar_path.stat().st_size} bytes）")
    print(f"已构建 {zip_name}（{zip_path.stat().st_size} bytes）")
    if registry:
        print(f"已构建注册表目录 {registry_root}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            "发布构建".encode(encoding)
        except (LookupError, UnicodeEncodeError):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="输出目录（默认 dist）")
    parser.add_argument("--expect-version", help="要求 typst.toml 与此版本一致")
    parser.add_argument("--registry", action="store_true", help="同时创建 Typst Universe 目录")
    args = parser.parse_args(argv)

    try:
        build(ROOT, args.out, expected_version=args.expect_version, registry=args.registry)
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
        print(f"构建失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
