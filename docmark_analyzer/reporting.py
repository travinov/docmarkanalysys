from __future__ import annotations

from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Optional

from .models import AnalyticsResult, ChangeRecord, CommentRecord
from .registry import format_change_table, format_comment_table


def render_markdown_report(
    analytics: AnalyticsResult,
    changes: List[ChangeRecord],
    comments: List[CommentRecord],
    llm_summary: Optional[str] = None,
) -> str:
    substantive_overview = _build_substantive_overview(changes)
    author_summaries = _build_author_summaries(changes)

    lines = [
        "# Аналитический отчёт по изменениям",
        "",
        "## Общие метрики",
        "",
        f"- Всего правок: **{analytics.total_changes}**",
        f"- Всего комментариев: **{analytics.comment_count}**",
        "",
        "### Правки по авторам",
        "",
    ]
    if analytics.changes_by_author:
        lines.extend(_format_counter_table(analytics.changes_by_author, "Автор", "Количество правок"))
    else:
        lines.append("_Нет данных по авторам._")

    lines.extend(["", "### Правки по типам", ""])
    if analytics.changes_by_type:
        lines.extend(_format_counter_table(analytics.changes_by_type, "Тип", "Количество"))
    else:
        lines.append("_Нет данных по типам правок._")

    lines.extend(["", "### Правки по разделам", ""])
    if analytics.changes_by_section:
        lines.extend(_format_counter_table(analytics.changes_by_section, "Раздел", "Количество"))
    else:
        lines.append("_Разделы не обнаружены._")

    lines.extend(["", "### Комментарии по авторам", ""])
    if analytics.comments_by_author:
        lines.extend(_format_counter_table(analytics.comments_by_author, "Автор", "Комментариев"))
    else:
        lines.append("_Комментарии отсутствуют._")

    lines.extend(["", "## Содержательные изменения", ""])
    if substantive_overview:
        lines.extend(substantive_overview)
    else:
        lines.append("- Существенных изменений не выявлено.")

    lines.extend(["", "## Правки по авторам — содержание", ""])
    if author_summaries:
        lines.extend(author_summaries)
    else:
        lines.append("- Правки отсутствуют.")

    if llm_summary:
        lines.extend(
            [
                "",
                "## Свод от LLM",
                "",
                llm_summary,
                "",
            ]
        )

    lines.extend(["", "## Риски и конфликтные зоны", ""])
    if analytics.risk_sections:
        lines.append("Потенциально рискованные разделы:")
        for item in analytics.risk_sections:
            lines.append(f"- {item}")
    else:
        lines.append("- Высокорисковых разделов не обнаружено.")

    lines.append("")
    if analytics.conflicted_passages:
        lines.append("Конфликтующие параграфы:")
        for item in analytics.conflicted_passages:
            lines.append(f"- {item}")
    else:
        lines.append("- Конфликтующие параграфы не обнаружены.")

    lines.extend(["", "## Реестр правок", "", format_change_table(changes), ""])
    if comments:
        lines.extend(["## Реестр комментариев", "", format_comment_table(comments), ""])

    return "\n".join(lines)


def write_markdown_report(markdown_text: str, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown_text, encoding="utf-8")


def _format_counter_table(counter_map: dict, first_header: str, second_header: str) -> List[str]:
    width = max(len(first_header), *(len(str(key)) for key in counter_map.keys()))
    header = f"| {first_header} | {second_header} |"
    separator = f"| {'-' * width} | {'-' * len(second_header)} |"
    rows = [header, separator]
    for key, value in sorted(counter_map.items(), key=lambda item: item[1], reverse=True):
        rows.append(f"| {key} | {value} |")
    rows.append("")
    return rows


def _build_substantive_overview(changes: List[ChangeRecord], limit: int = 5) -> List[str]:
    clusters: Dict[str, List[ChangeRecord]] = defaultdict(list)
    for record in changes:
        key = _classify_change(record)
        clusters[key].append(record)

    bullets: List[str] = []
    for label, records in sorted(clusters.items(), key=lambda item: len(item[1]), reverse=True):
        if not label or label == "прочее":
            continue
        sample = records[0]
        bullets.append(
            f"- {label} (≈{len(records)} правок), пример: «{sample.changed_text[:160]}»"
        )
        if len(bullets) >= limit:
            break

    if len(changes) > 0 and len(bullets) < limit:
        misc = len(changes) - sum(len(records) for records in clusters.values() if _classify_change(records[0]) != "прочее")
        if misc > 0:
            bullets.append(f"- Прочие точечные правки (≈{misc})")

    return bullets


def _build_author_summaries(changes: List[ChangeRecord], limit_per_author: int = 3) -> List[str]:
    grouped: Dict[str, List[ChangeRecord]] = defaultdict(list)
    for record in changes:
        grouped[record.author or "Unknown"].append(record)

    lines: List[str] = []
    for author, records in sorted(grouped.items(), key=lambda item: len(item[1]), reverse=True):
        lines.append(f"- **{author}** — {len(records)} правок")
        per_author_clusters: Dict[str, List[ChangeRecord]] = defaultdict(list)

        for record in records:
            key = _classify_change(record)
            per_author_clusters[key].append(record)

        sub_bullets: List[str] = []
        for label, recs in sorted(per_author_clusters.items(), key=lambda item: len(item[1]), reverse=True):
            if label == "прочее":
                continue
            example = recs[0].changed_text[:140]
            sub_bullets.append(f"  - {label} (≈{len(recs)}), напр.: «{example}»")
            if len(sub_bullets) >= limit_per_author:
                break
        if sub_bullets:
            lines.extend(sub_bullets)
        else:
            lines.append("  - точечные дополнения без тематического кластера")

    return lines


def _classify_change(record: ChangeRecord) -> str:
    text = record.changed_text.lower()
    if any(token in text for token in ("лимит", "лимита", "лимитов")):
        return "Лимиты и цели по операционному риску"
    if "риск" in text and "операцион" in text:
        return "Определения операционных рисков"
    if "событие операционного риска" in text or "крупное событие" in text:
        return "Крупные события операционного риска"
    if "клиент" in text and "риск" in text:
        return "Риски клиентов и поведения"
    if "контрагент" in text and "риск" in text:
        return "Риск контрагентов и аутсорсинг"
    if "регулятор" in text or "положение банка россии" in text or "норматив" in text:
        return "Регуляторные ссылки и требования"
    if "мотиваци" in text:
        return "Мотивационные показатели"
    if "процесс" in text and "деградац" in text:
        return "Технологические процессы и надежность"
    return "прочее"
