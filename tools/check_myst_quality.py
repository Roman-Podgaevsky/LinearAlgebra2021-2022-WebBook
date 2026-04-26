from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

BAD_PATTERNS = [
    r"\\right!",
    r"\\left\(\\left\.",
    r"\\:\s*\\right\|",
    r"\\begin\{matrix\}",
    r"\\end\{matrix\}",
    r"\\begin\{pmatrix\}",
    r"\\end\{pmatrix\}",
    r"MYSTMATHBLOCK\d+MYST",
    r"LECTUREMARKER\d+",
]


def strip_math_blocks(text: str) -> str:
    return re.sub(r"\$\$.*?\$\$", "", text, flags=re.DOTALL)


def count_display_math_delimiters(text: str) -> int:
    return text.count("$$")


def check_file(path: Path) -> int:
    errors: list[str] = []

    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("Файл сохранён с UTF-8 BOM")

    text = path.read_text(encoding="utf-8-sig")
    text_without_math = strip_math_blocks(text)

    delimiter_count = count_display_math_delimiters(text)
    if delimiter_count % 2 != 0:
        errors.append(f"Нечётное количество $$: {delimiter_count}")

    first_line = text.splitlines()[0] if text.splitlines() else ""
    if not first_line.startswith("# "):
        errors.append("Первая строка не является заголовком первого уровня")

    for pattern in BAD_PATTERNS:
        matches = re.findall(pattern, text_without_math)
        if matches:
            errors.append(f"Подозрительный фрагмент вне math-блока: {pattern}")

    print(f"\nПроверка: {path.relative_to(ROOT)}")

    if errors:
        print("Статус: ПРОБЛЕМЫ")
        for error in errors:
            print(f"  - {error}")
        return 1

    print("Статус: OK")
    return 0


def main() -> None:
    if len(sys.argv) > 1:
        files = [ROOT / arg for arg in sys.argv[1:]]
    else:
        files = sorted((ROOT / "book" / "lectures").glob("lecture*.md"))

    exit_code = 0

    for path in files:
        if not path.exists():
            print(f"Файл не найден: {path}")
            exit_code = 1
            continue

        exit_code |= check_file(path)

    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()