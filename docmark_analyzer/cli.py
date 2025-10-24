from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List

from .analytics import compute_analytics
from .llm import LLMError, generate_llm_summary
from .reader import DocxChangeExtractor
from .registry import export_change_registry, export_comment_registry
from .reporting import render_markdown_report, write_markdown_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docmark-analyze",
        description="Извлечение правок и комментариев из DOCX с Track Changes и генерация отчётов.",
    )
    parser.add_argument("docx_path", type=Path, help="Путь к DOCX файлу для анализа.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("reports"),
        help="Каталог для сохранения результатов (по умолчанию ./reports).",
    )
    parser.add_argument(
        "--no-markdown",
        action="store_true",
        help="Не создавать Markdown отчёт, сохранить только CSV реестры.",
    )
    parser.add_argument(
        "--llm-summary",
        action="store_true",
        help="Вызвать LLM для формирования аналитического свода и включить его в отчёт.",
    )
    parser.add_argument(
        "--llm-model",
        default="gpt-4o-mini",
        help="Имя модели для запроса к LLM (по умолчанию gpt-4o-mini).",
    )
    parser.add_argument(
        "--llm-temperature",
        type=float,
        default=0.2,
        help="Температура генерации для LLM (по умолчанию 0.2).",
    )
    parser.add_argument(
        "--llm-max-changes",
        type=int,
        default=25,
        help="Максимум правок, передаваемых в LLM (по умолчанию 25).",
    )
    parser.add_argument(
        "--llm-max-comments",
        type=int,
        default=15,
        help="Максимум комментариев, передаваемых в LLM (по умолчанию 15).",
    )
    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.docx_path.exists():
        parser.error(f"Файл {args.docx_path} не найден.")

    extractor = DocxChangeExtractor()
    try:
        changes, comments = extractor.extract(str(args.docx_path))
    except KeyError as exc:
        parser.error(f"Файл не содержит ожидаемую структуру DOCX: {exc}")
    except Exception as exc:  # noqa: BLE001
        parser.error(f"Не удалось обработать файл: {exc}")

    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    change_registry_path = output_dir / "changes.csv"
    comment_registry_path = output_dir / "comments.csv"

    export_change_registry(changes, change_registry_path)
    export_comment_registry(comments, comment_registry_path)

    analytics = compute_analytics(changes, comments)

    llm_summary_text = None
    llm_summary_path: Path | None = None
    if args.llm_summary:
        try:
            llm_summary_text = generate_llm_summary(
                analytics=analytics,
                changes=changes,
                comments=comments,
                model=args.llm_model,
                temperature=args.llm_temperature,
                max_changes=args.llm_max_changes,
                max_comments=args.llm_max_comments,
            )
        except LLMError as exc:
            print(f"LLM: {exc}", file=sys.stderr)
        except Exception as exc:  # noqa: BLE001
            print(f"LLM: непредвиденная ошибка: {exc}", file=sys.stderr)

    if not args.no_markdown:
        markdown_text = render_markdown_report(analytics, changes, comments, llm_summary=llm_summary_text)
        report_path = output_dir / "analytics_report.md"
        write_markdown_report(markdown_text, report_path)
    else:
        report_path = None
        if llm_summary_text:
            llm_summary_path = output_dir / "llm_summary.md"
            llm_summary_path.write_text(llm_summary_text, encoding="utf-8")

    _print_summary(
        output_dir,
        change_registry_path,
        comment_registry_path,
        report_path,
        analytics,
        llm_summary_text,
        llm_summary_path,
    )

    return 0


def _print_summary(
    output_dir: Path,
    change_registry_path: Path,
    comment_registry_path: Path,
    report_path: Path | None,
    analytics,
    llm_summary: str | None,
    llm_summary_path: Path | None,
) -> None:
    print("Анализ завершён.\n")
    print(f"- Реестр правок: {change_registry_path}")
    print(f"- Реестр комментариев: {comment_registry_path}")
    if report_path:
        print(f"- Аналитический отчёт (Markdown): {report_path}")
        if llm_summary:
            print("  (в отчёт включён свод от LLM)")
    elif llm_summary_path:
        print(f"- Свод от LLM (Markdown): {llm_summary_path}")
    elif llm_summary:
        print("- Свод от LLM: доступен ниже\n")
        print(llm_summary)
    print("")
    print(f"Всего правок: {analytics.total_changes}")
    print(f"Всего комментариев: {analytics.comment_count}")
    print(f"Каталог отчётов: {output_dir.resolve()}")


if __name__ == "__main__":
    sys.exit(main())
