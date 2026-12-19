from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[1]
TYPST = os.environ.get("TYPST", shutil.which("typst") or "typst")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def compile_typst(
    entry: Path,
    output: Path,
    *,
    root: Path = ROOT,
    inputs: dict[str, str] | None = None,
    package_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    command = [
        TYPST,
        "compile",
        "--root",
        str(root),
        str(entry),
        str(output),
    ]
    for key, value in (inputs or {}).items():
        command[2:2] = ["--input", f"{key}={value}"]
    if package_path is not None:
        command[2:2] = ["--package-path", str(package_path)]
    return run(command)


def pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    return re.sub(r"\s+", " ", " ".join(page.extract_text() or "" for page in reader.pages))


def flatten_text(node) -> str:
    if isinstance(node, dict):
        if "text" in node:
            return str(node["text"])
        return "".join(
            flatten_text(value)
            for key, value in node.items()
            if key in {"children", "body"}
        )
    if isinstance(node, list):
        return "".join(flatten_text(item) for item in node)
    return ""


class TypstRegressionTests(unittest.TestCase):
    def compile_ok(
        self, entry: Path, output: Path, *, root: Path = ROOT, inputs: dict[str, str] | None = None
    ) -> str:
        result = compile_typst(entry, output, root=root, inputs=inputs)
        self.assertEqual(
            result.returncode,
            0,
            msg=f"Typst failed:\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}",
        )
        self.assertTrue(output.is_file())
        return pdf_text(output)

    def test_figure_numbering_modes_and_authorization_checkbox(self) -> None:
        expected = {
            "global": ("图 1 第一张图", "表 1 第一张表", "图 2 第二张图", "表 2 第二张表"),
            "chapter": ("图 1.1 第一张图", "表 1.1 第一张表", "图 2.1 第二张图", "表 2.1 第二张表"),
            "chapter-dash": ("图 1-1 第一张图", "表 1-1 第一张表", "图 2-1 第二张图", "表 2-1 第二张表"),
        }
        entry = ROOT / "tests" / "fixtures" / "numbering.typ"
        with tempfile.TemporaryDirectory() as temporary:
            tmp = Path(temporary)
            for style, snippets in expected.items():
                with self.subTest(style=style):
                    text = self.compile_ok(entry, tmp / f"{style}.pdf", inputs={"style": style})
                    for snippet in snippets:
                        self.assertIn(snippet, text)
                    self.assertIn("保密□", text)
                    self.assertIn("不保密☑", text)

            text = self.compile_ok(
                entry,
                tmp / "confidential.pdf",
                inputs={"style": "chapter", "confidential": "true"},
            )
            self.assertIn("保密☑", text)
            self.assertIn("不保密□", text)

    def test_chinese_number_values(self) -> None:
        entry = ROOT / "tests" / "fixtures" / "chinese-number-values.typ"
        result = run(
            [
                TYPST,
                "query",
                "--root",
                ".",
                str(entry.relative_to(ROOT)),
                "metadata",
                "--field",
                "value",
            ]
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            ["一", "十", "十一", "二十", "二十一", "九十九", "100"],
        )

    def test_more_than_fifteen_chapters(self) -> None:
        entry = ROOT / "tests" / "fixtures" / "chinese-numbering.typ"
        with tempfile.TemporaryDirectory() as temporary:
            text = self.compile_ok(entry, Path(temporary) / "sixteen.pdf")
        self.assertIn("第十六章 测试章节 16", text)
        self.assertIn("图 16.1", text)

    def test_sample_compiles_without_duplicate_chapters(self) -> None:
        entry = ROOT / "template" / "jlu-bachelor-thesis.typ"
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "sample.pdf"
            text = self.compile_ok(entry, output)
            self.assertGreater(len(PdfReader(str(output)).pages), 50)
            self.assertIn("参考文献", text)

        result = run(
            [
                TYPST,
                "query",
                "--root",
                ".",
                str(entry.relative_to(ROOT)),
                "heading.where(level: 1)",
                "--field",
                "body",
            ]
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        headings = [flatten_text(node) for node in json.loads(result.stdout)]
        self.assertEqual(len(headings), 10)
        self.assertEqual(len(set(headings)), 10)
        self.assertEqual(headings.count("结论"), 1)


class ToolAndPackagingTests(unittest.TestCase):
    def test_staging_ignores_private_untracked_files(self) -> None:
        build_module = load_module("build_release_sources", ROOT / "scripts" / "build_release.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "assets" / "images").mkdir(parents=True)
            (root / "core").mkdir()
            (root / ".gitignore").write_text(
                "assets/images/*.png\n!assets/images/logo.png\n", encoding="utf-8"
            )
            (root / "assets" / "images" / "logo.png").write_bytes(b"public-logo")
            (root / "assets" / "images" / "private-sign.png").write_bytes(b"do-not-package")
            (root / "core" / "new.typ").write_text("new tracked or unignored", encoding="utf-8")
            init = run(["git", "init", "-q"], cwd=root)
            self.assertEqual(init.returncode, 0, msg=init.stderr)
            add = run(["git", "add", ".gitignore", "assets/images/logo.png"], cwd=root)
            self.assertEqual(add.returncode, 0, msg=add.stderr)
            selected = {
                path.as_posix()
                for path, _ in build_module.select_sources(root, archive=False)
            }
            self.assertEqual(
                selected,
                {"assets/images/logo.png", "core/new.typ"},
                msg="打包清单必须包含公开文件，同时排除 .gitignore 命中的私有文件",
            )

    def test_chinese_character_counter(self) -> None:
        module = load_module("character_counter", ROOT / "tools" / "CalculateChineseCharacters.py")
        with tempfile.TemporaryDirectory() as temporary:
            tmp = Path(temporary)
            utf8_file = tmp / "utf8.typ"
            utf8_file.write_text("中文 abc！\U00020000", encoding="utf-8")
            gb_file = tmp / "gb.typ"
            gb_file.write_bytes("汉字".encode("gb18030"))
            self.assertEqual(module.count_chinese_chars(utf8_file), 3)
            self.assertEqual(module.count_chinese_chars(gb_file), 2)

            success = run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "CalculateChineseCharacters.py"),
                    str(utf8_file),
                ]
            )
            self.assertEqual(success.returncode, 0, msg=success.stderr)
            self.assertIn("中文字符总数: 3", success.stdout)

            missing = run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "CalculateChineseCharacters.py"),
                    str(tmp / "missing.typ"),
                ]
            )
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("无法读取", missing.stderr)

    def test_release_archive_is_standalone(self) -> None:
        build_module = load_module("build_release", ROOT / "scripts" / "build_release.py")
        package = build_module.read_package(ROOT)
        base = f"{package['name']}-{package['version']}"
        with tempfile.TemporaryDirectory() as temporary:
            tmp = Path(temporary)
            out = tmp / "dist"
            build_module.build(ROOT, out, expected_version=package["version"], registry=True)

            zip_path = out / f"{base}.zip"
            tar_path = out / f"{base}.tar.gz"
            self.assertTrue(zip_path.is_file())
            self.assertTrue(tar_path.is_file())
            with zipfile.ZipFile(zip_path) as archive:
                names = set(archive.namelist())
                self.assertIn(f"{base}/lib.typ", names)
                self.assertIn(f"{base}/core/template.typ", names)
                self.assertIn(f"{base}/assets/images/logo.png", names)
                self.assertIn(f"{base}/template/jlu-bachelor-thesis.typ", names)
                self.assertIn(f"{base}/docs/参考文献使用说明.md", names)
                self.assertIn(f"{base}/tests/test_revival.py", names)
                self.assertFalse(any(name.lower().endswith(".pdf") for name in names))
                image_assets = {
                    name
                    for name in names
                    if name.startswith(f"{base}/assets/images/") and not name.endswith("/")
                }
                self.assertEqual(image_assets, {f"{base}/assets/images/logo.png"})
                self.assertFalse(any("sign" in name.lower() for name in names))
                archive.extractall(tmp / "unzipped")

            with tarfile.open(tar_path) as archive:
                tar_names = set(archive.getnames())
                self.assertIn(f"{base}/lib.typ", tar_names)
                self.assertIn(f"{base}/core/template.typ", tar_names)
                self.assertIn(f"{base}/template/refs.bib", tar_names)
                self.assertFalse(any(name.lower().endswith(".pdf") for name in tar_names))
                tar_images = {
                    name
                    for name in tar_names
                    if name.startswith(f"{base}/assets/images/") and not name.endswith("/")
                }
                self.assertEqual(tar_images, {f"{base}/assets/images/logo.png"})

            checksums = {}
            for line in (out / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
                digest, name = line.split("  ", 1)
                checksums[name] = digest
            self.assertEqual(checksums[zip_path.name], build_module.sha256(zip_path))
            self.assertEqual(checksums[tar_path.name], build_module.sha256(tar_path))

            archive_root = tmp / "unzipped" / base
            result = compile_typst(
                archive_root / "template" / "jlu-bachelor-thesis.typ",
                tmp / "from-archive.pdf",
                root=archive_root,
            )
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            self.assertTrue((tmp / "from-archive.pdf").is_file())

            registry_root = out / "registry" / package["name"] / package["version"]
            self.assertTrue((registry_root / "lib.typ").is_file())
            self.assertFalse((registry_root / "tests").exists())
            registry_template = (registry_root / "template" / "jlu-bachelor-thesis.typ").read_text(
                encoding="utf-8"
            )
            self.assertIn(
                f'#import "@preview/{package["name"]}:{package["version"]}": jlu-bachelor, formula',
                registry_template,
            )
            self.assertNotIn("../assets/", registry_template)
            self.assertIn('image("/assets/images/logo.png"', registry_template)
            self.assertTrue((registry_root / "template" / "assets" / "images" / "logo.png").is_file())
            installed_root = (
                tmp / "typst-packages" / "preview" / package["name"] / package["version"]
            )
            shutil.copytree(registry_root, installed_root)
            result = compile_typst(
                installed_root / "template" / "jlu-bachelor-thesis.typ",
                tmp / "from-registry.pdf",
                root=installed_root,
                package_path=tmp / "typst-packages",
            )
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            self.assertTrue((tmp / "from-registry.pdf").is_file())
            initialized = tmp / "initialized-thesis"
            init = run(
                [
                    TYPST,
                    "init",
                    f"@preview/{package['name']}:{package['version']}",
                    str(initialized),
                    "--package-path",
                    str(tmp / "typst-packages"),
                ]
            )
            self.assertEqual(init.returncode, 0, msg=init.stderr)
            self.assertTrue((initialized / "assets" / "images" / "logo.png").is_file())
            result = compile_typst(
                initialized / "jlu-bachelor-thesis.typ",
                tmp / "from-init.pdf",
                root=initialized,
                package_path=tmp / "typst-packages",
            )
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            self.assertTrue((tmp / "from-init.pdf").is_file())

            with self.assertRaises(ValueError):
                build_module.build(ROOT, tmp / "wrong", expected_version="0.0.0", registry=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
