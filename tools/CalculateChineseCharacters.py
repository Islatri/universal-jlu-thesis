#!/usr/bin/env python3
"""统计 Typst 源文件中的中文字符数量。

这是基于源文本的近似统计，不会解析 Typst 语法；注释和字符串中的汉字也会被计入。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


CJK_RANGES = (
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2B73F),
    (0x2B740, 0x2B81F),
    (0x2B820, 0x2CEAF),
    (0x2CEB0, 0x2EBEF),
    (0x2F800, 0x2FA1F),
    (0x30000, 0x323AF),
)


def is_chinese_character(char: str) -> bool:
    codepoint = ord(char)
    return any(start <= codepoint <= end for start, end in CJK_RANGES)


def count_chinese_chars(filepath: str | Path) -> int:
    """返回文件中的汉字数量；读取失败时抛出 OSError 或 UnicodeError。"""
    data = Path(filepath).read_bytes()
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = data.decode("gb18030")
    return sum(is_chinese_character(char) for char in content)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            "中文字符".encode(encoding)
        except (LookupError, UnicodeEncodeError):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="统计 Typst 源文件中的中文字符数量")
    parser.add_argument("files", nargs="+", help="要统计的 UTF-8 或 GB18030 文本文件")
    args = parser.parse_args(argv)

    failed = False
    total = 0
    for filepath in args.files:
        try:
            count = count_chinese_chars(filepath)
        except (OSError, UnicodeError) as exc:
            print(f"无法读取 {filepath}: {exc}", file=sys.stderr)
            failed = True
            continue
        print(f"文件: {filepath}")
        print(f"中文字符总数: {count}")
        total += count

    if len(args.files) > 1 and not failed:
        print(f"合计: {total}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
