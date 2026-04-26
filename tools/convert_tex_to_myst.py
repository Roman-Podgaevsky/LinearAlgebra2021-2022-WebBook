from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "Lectures"
DST_DIR = ROOT / "book" / "lectures"
MYST_FILE = ROOT / "book" / "myst.yml"


def lecture_number_from_name(path: Path) -> str:
    match = re.search(r"lecture(\d+)", path.stem, flags=re.IGNORECASE)
    if match:
        return str(int(match.group(1)))
    return ""


def protect_lecture_marker(text: str) -> str:
    return re.sub(
        r"\\\[\s*Лекция\s+(\d+)\s*\\\]",
        r"LECTUREMARKER\1",
        text,
    )


def normalize_math_body(body: str, env: str | None = None) -> str:
    body = body.strip()

    if env in {"align", "align*"}:
        body = "\\begin{aligned}\n" + body + "\n\\end{aligned}"

    if env in {"gather", "gather*"}:
        body = "\\begin{gathered}\n" + body + "\n\\end{gathered}"

    return "\n\n$$\n" + body + "\n$$\n\n"


def protect_display_math(text: str) -> tuple[str, dict[str, str]]:
    blocks: dict[str, str] = {}
    counter = 0

    def store(block: str) -> str:
        nonlocal counter
        key = f"MYSTMATHBLOCK{counter:04d}MYST"
        counter += 1
        blocks[key] = block
        return f"\n\n{key}\n\n"

    def protect_environment(match: re.Match[str]) -> str:
        env = match.group(1)
        body = match.group(2)
        return store(normalize_math_body(body, env))

    def protect_bracket_math(match: re.Match[str]) -> str:
        body = match.group(1)
        return store(normalize_math_body(body))

    def protect_dollar_math(match: re.Match[str]) -> str:
        body = match.group(1)
        return store(normalize_math_body(body))

    text = re.sub(
        r"\\begin\{(align\*?|gather\*?|equation\*?)\}(.*?)\\end\{\1\}",
        protect_environment,
        text,
        flags=re.DOTALL,
    )

    text = re.sub(
        r"\\\[(.*?)\\\]",
        protect_bracket_math,
        text,
        flags=re.DOTALL,
    )

    text = re.sub(
        r"\$\$(.*?)\$\$",
        protect_dollar_math,
        text,
        flags=re.DOTALL,
    )

    return text, blocks


def restore_display_math(text: str, blocks: dict[str, str]) -> str:
    for key, block in blocks.items():
        text = text.replace(key, block)
    return text


def run_pandoc_text(text: str) -> str:
    cmd = [
        "pandoc",
        "-f",
        "latex",
        "-t",
        "markdown+tex_math_dollars",
        "--wrap=none",
    ]

    result = subprocess.run(
        cmd,
        input=text,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    return result.stdout


def postprocess(text: str, lecture_number: str) -> str:
    text = text.replace("\\<\\<", "«")
    text = text.replace("\\>\\>", "»")

    text = re.sub(
        r"(?m)^####\s+",
        "### ",
        text,
    )

    text = re.sub(
        r"(?m)^LECTUREMARKER(\d+)\s*$\n^#\s+(.+?)\s*$",
        lambda m: f"# Лекция {m.group(1)}. {m.group(2).strip()}",
        text,
        count=1,
    )

    text = re.sub(
        r"(?m)^\\\[Лекция\s+(\d+)\\\]\s*$\n^#\s+(.+?)\s*$",
        lambda m: f"# Лекция {m.group(1)}. {m.group(2).strip()}",
        text,
        count=1,
    )

    has_lecture_title = re.search(r"(?m)^#\s+Лекция\s+\d+\.", text)

    if not has_lecture_title and lecture_number:
        text = re.sub(
            r"(?m)^#\s+(.+?)\s*$",
            lambda m: f"# Лекция {lecture_number}. {m.group(1).strip()}",
            text,
            count=1,
        )

    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip() + "\n"


def convert_one(src: Path) -> Path:
    lecture_number = lecture_number_from_name(src)

    source_text = src.read_text(encoding="utf-8-sig")
    source_text = protect_lecture_marker(source_text)

    protected_text, math_blocks = protect_display_math(source_text)
    converted_text = run_pandoc_text(protected_text)
    restored_text = restore_display_math(converted_text, math_blocks)
    processed = postprocess(restored_text, lecture_number)

    DST_DIR.mkdir(parents=True, exist_ok=True)

    dst = DST_DIR / f"{src.stem}.md"
    dst.write_text(processed, encoding="utf-8")

    return dst


def update_myst_toc(converted_files: list[Path]) -> None:
    lines = [
        "version: 1",
        "",
        "project:",
        "  title: Linear Algebra",
        "  description: Web version of the linear algebra course",
        "  github: Roman-Podgaevsky/LinearAlgebra2021-2022-WebBook",
        "  toc:",
        "    - file: index.md",
    ]

    for path in converted_files:
        rel = path.relative_to(ROOT / "book").as_posix()
        lines.append(f"    - file: {rel}")

    lines += [
        "",
        "site:",
        "  template: book-theme",
        "",
    ]

    MYST_FILE.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--one", help="Convert one lecture, for example: lecture01")
    parser.add_argument("--all", action="store_true", help="Convert all Lectures/lecture*.tex")
    parser.add_argument("--toc", action="store_true", help="Rewrite book/myst.yml table of contents")
    args = parser.parse_args()

    converted: list[Path] = []

    if args.all:
        sources = sorted(SRC_DIR.glob("lecture*.tex"))
    elif args.one:
        name = args.one
        if not name.endswith(".tex"):
            name += ".tex"
        sources = [SRC_DIR / name]
    else:
        raise SystemExit("Use --one lecture01 or --all")

    for src in sources:
        if not src.exists():
            raise FileNotFoundError(src)

        dst = convert_one(src)
        converted.append(dst)
        print(f"converted: {src.relative_to(ROOT)} -> {dst.relative_to(ROOT)}")

    if args.toc:
        update_myst_toc(converted)
        print(f"updated: {MYST_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()