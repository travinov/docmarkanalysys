from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable, List

from tabulate import tabulate

from .models import ChangeRecord, CommentRecord


CHANGE_HEADERS = [
    "Change ID",
    "Type",
    "Author",
    "Timestamp",
    "Section",
    "Paragraph",
    "Context Before",
    "Changed Text",
    "Context After",
    "Revision ID",
]

COMMENT_HEADERS = [
    "Comment ID",
    "Author",
    "Timestamp",
    "Section",
    "Paragraph",
    "Comment Text",
    "Commented Fragment",
]


def export_change_registry(changes: Iterable[ChangeRecord], output_path: Path) -> None:
    """Write the change registry into CSV format."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(CHANGE_HEADERS)
        for record in changes:
            writer.writerow(
                [
                    record.change_id,
                    record.change_type,
                    record.author,
                    record.timestamp.isoformat() if record.timestamp else "",
                    record.section or "",
                    record.paragraph_index,
                    record.context_before,
                    record.changed_text,
                    record.context_after,
                    record.revision_id or "",
                ]
            )


def export_comment_registry(comments: Iterable[CommentRecord], output_path: Path) -> None:
    """Write the comment registry into CSV format."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(COMMENT_HEADERS)
        for record in comments:
            writer.writerow(
                [
                    record.comment_id,
                    record.author,
                    record.timestamp.isoformat() if record.timestamp else "",
                    record.section or "",
                    record.paragraph_index,
                    record.comment_text,
                    record.commented_text or "",
                ]
            )


def format_change_table(changes: List[ChangeRecord]) -> str:
    rows = [
        [
            record.change_id,
            record.change_type,
            record.author,
            record.timestamp.isoformat() if record.timestamp else "",
            record.section or "",
            record.paragraph_index,
            record.context_before,
            record.changed_text,
            record.context_after,
            record.revision_id or "",
        ]
        for record in changes
    ]
    return tabulate(rows, headers=CHANGE_HEADERS, tablefmt="github")


def format_comment_table(comments: List[CommentRecord]) -> str:
    rows = [
        [
            record.comment_id,
            record.author,
            record.timestamp.isoformat() if record.timestamp else "",
            record.section or "",
            record.paragraph_index,
            record.comment_text,
            record.commented_text or "",
        ]
        for record in comments
    ]
    return tabulate(rows, headers=COMMENT_HEADERS, tablefmt="github")

