from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "Lectures"
DST_DIR = ROOT / "book" / "lectures"
MYST_FILE = ROOT / "book" / "myst.yml"

MATRIX_ENV_NAMES = (
    "pmatrix",
    "bmatrix",
    "Bmatrix",
    "vmatrix",
    "Vmatrix",
    "matrix",
    "smallmatrix",
)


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


def extract_main_matrix(block: str) -> str | None:
    for env in MATRIX_ENV_NAMES:
        match = re.search(
            rf"\\begin\{{{env}\}}.*?\\end\{{{env}\}}",
            block,
            flags=re.DOTALL,
        )
        if match:
            return match.group(0)

    return None


def simplify_tabular_in_math(body: str) -> str:
    def repl(match: re.Match[str]) -> str:
        block = match.group(0)
        matrix = extract_main_matrix(block)

        if matrix:
            return matrix

        return r"\text{табличная схема}"

    return re.sub(
        r"\\begin\{tabular\}\{[^{}]*\}.*?\\end\{tabular\}",
        repl,
        body,
        flags=re.DOTALL,
    )


def normalize_math_body(body: str, env: str | None = None) -> str:
    body = body.strip()
    body = simplify_tabular_in_math(body)

    # Убираем вложенные $ внутри защищённого display math.
    body = re.sub(r"(?<!\\)\$", "", body)

    body = body.replace(r"\textstyle", "")
    body = body.replace(r"\displaystyle", "")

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


def replace_custom_macros_after_pandoc(text: str) -> str:
    text = re.sub(
        r"\\MatrixDim\{([^{}]+)\}\{([^{}]+)\}",
        lambda m: rf"\operatorname{{Mat}}_{{{m.group(1)}\times {m.group(2)}}}(\mathbb{{R}})",
        text,
    )

    text = re.sub(
        r"\\Matrix\{([^{}]+)\}",
        lambda m: rf"\operatorname{{Mat}}_{{{m.group(1)}}}(\mathbb{{R}})",
        text,
    )

    text = re.sub(
        r"\\Vector\{([^{}]+)\}",
        lambda m: rf"\mathbb{{R}}^{{{m.group(1)}}}",
        text,
    )

    text = re.sub(r"\\tr\b", r"\\operatorname{tr}", text)

    return text


def indent_markdown_block(block: str, spaces: int = 2) -> str:
    prefix = " " * spaces
    return "\n".join(
        prefix + line if line.strip() else line
        for line in block.strip().splitlines()
    )


def fix_matrix_list_items_after_pandoc(text: str) -> str:
    matrix_envs = "|".join(MATRIX_ENV_NAMES)

    pattern = re.compile(
        rf"(?ms)^-\s*\$A\s*=\s*\n+"
        rf"\$\$\s*\n?"
        rf"(?P<matrix>\\begin\{{(?P<env>{matrix_envs})\}}.*?\\end\{{(?P=env)\}})"
        rf"\s*\n?\$\$\s*"
        rf"(?:--\s*)?(?P<desc>.*?)(?=\n\n|\Z)"
    )

    def repl(match: re.Match[str]) -> str:
        matrix = match.group("matrix").strip()
        desc = match.group("desc").strip()

        display_math = f"""$$
A =
{matrix}
$$"""

        if desc:
            return (
                "-\n"
                + indent_markdown_block(display_math)
                + "\n\n"
                + indent_markdown_block(desc)
            )

        return "-\n" + indent_markdown_block(display_math)

    text = pattern.sub(repl, text)

    pattern_inline = re.compile(
        rf"(?ms)^-\s*\$A\s*=\s*"
        rf"(?P<matrix>\\begin\{{(?P<env>{matrix_envs})\}}.*?\\end\{{(?P=env)\}})"
        rf"\s*\$\s*--\s*(?P<desc>.*?)(?=\n\n|\Z)"
    )

    def repl_inline(match: re.Match[str]) -> str:
        matrix = match.group("matrix").strip()
        desc = match.group("desc").strip()

        display_math = f"""$$
A =
{matrix}
$$"""

        return (
            "-\n"
            + indent_markdown_block(display_math)
            + "\n\n"
            + indent_markdown_block(desc)
        )

    return pattern_inline.sub(repl_inline, text)


def postprocess(text: str, lecture_number: str) -> str:
    text = text.replace("\\<\\<", "«")
    text = text.replace("\\>\\>", "»")

    text = re.sub(
        r"(?m)^(#+)\s+(.+?)\s+\{#[^}]+\}\s*$",
        r"\1 \2",
        text,
    )

    text = re.sub(
        r"(?m)^:::\s*claim\*?\s*$",
        ":::{note} Утверждение",
        text,
    )

    text = re.sub(
        r"(?m)^:::\s*definition\*?\s*$",
        ":::{important} Определение",
        text,
    )

    text = re.sub(
        r"(?m)^:::\s*proof\s*$",
        ":::{dropdown} Доказательство",
        text,
    )

    text = re.sub(
        r"(?m)^\[\]\{#[^}]+\}\s*",
        "",
        text,
    )

    text = text.replace("*Proof.* ", "")
    text = text.replace("*Proof.*", "")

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

    text = replace_custom_macros_after_pandoc(text)
    text = fix_matrix_list_items_after_pandoc(text)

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