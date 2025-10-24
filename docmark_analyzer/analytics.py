from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Tuple

from .models import AnalyticsResult, ChangeRecord, CommentRecord


def compute_analytics(
    changes: Iterable[ChangeRecord],
    comments: Iterable[CommentRecord],
) -> AnalyticsResult:
    change_list = list(changes)
    comment_list = list(comments)

    changes_by_author: Counter[str] = Counter()
    changes_by_type: Counter[str] = Counter()
    changes_by_section: Counter[str] = Counter()

    section_change_breakdown: Dict[str, Counter[str]] = defaultdict(Counter)
    paragraph_author_map: Dict[Tuple[int, str], Counter[str]] = defaultdict(Counter)

    for record in change_list:
        author = record.author or "Unknown"
        change_type = record.change_type or "unknown"
        section = record.section or "Без секции"

        changes_by_author[author] += 1
        changes_by_type[change_type] += 1
        changes_by_section[section] += 1

        section_change_breakdown[section][change_type] += 1
        paragraph_author_map[(record.paragraph_index, section)][author] += 1

    comments_by_author: Counter[str] = Counter()
    for comment in comment_list:
        author = comment.author or "Unknown"
        comments_by_author[author] += 1

    risk_sections = _detect_risky_sections(section_change_breakdown)
    conflicted_passages = _detect_conflicts(paragraph_author_map)

    return AnalyticsResult(
        total_changes=len(change_list),
        changes_by_author=dict(changes_by_author),
        changes_by_type=dict(changes_by_type),
        changes_by_section=dict(changes_by_section),
        comment_count=len(comment_list),
        comments_by_author=dict(comments_by_author),
        risk_sections=risk_sections,
        conflicted_passages=conflicted_passages,
    )


def _detect_risky_sections(
    section_breakdown: Dict[str, Counter[str]],
) -> List[str]:
    risky: List[str] = []
    for section, breakdown in section_breakdown.items():
        total = sum(breakdown.values())
        if total == 0:
            continue

        deletions = breakdown.get("delete", 0)
        moves = breakdown.get("moveFrom", 0) + breakdown.get("moveTo", 0)

        delete_ratio = deletions / total
        if total >= 5 and (delete_ratio >= 0.4 or moves >= 3):
            risky.append(
                f"{section} — {total} правок, {deletions} удалений, {moves} перемещений"
            )

    return risky


def _detect_conflicts(
    paragraph_author_map: Dict[Tuple[int, str], Counter[str]]
) -> List[str]:
    conflicts: List[str] = []
    for (paragraph_index, section), author_counter in paragraph_author_map.items():
        if len(author_counter) <= 1:
            continue

        total_changes = sum(author_counter.values())
        if total_changes < 2:
            continue

        authors = ", ".join(f"{author} ({count})" for author, count in author_counter.items())
        section_label = section or "Без секции"
        conflicts.append(
            f"Параграф {paragraph_index} ({section_label}) — конфликт изменений: {authors}"
        )

    return conflicts[:10]

