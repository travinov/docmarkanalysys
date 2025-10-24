from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class ChangeRecord:
    """Represents a tracked change extracted from a DOCX document."""

    change_id: str
    change_type: str  # insert, delete, moveFrom, moveTo, format
    author: str
    timestamp: Optional[datetime]
    section: Optional[str]
    paragraph_index: int
    context_before: str
    changed_text: str
    context_after: str
    revision_id: Optional[str] = None


@dataclass
class CommentRecord:
    """Represents a comment found in the DOCX document."""

    comment_id: str
    author: str
    timestamp: Optional[datetime]
    section: Optional[str]
    paragraph_index: int
    comment_text: str
    commented_text: Optional[str] = None


@dataclass
class AnalyticsResult:
    """Aggregated analytical metrics derived from the change/comment records."""

    total_changes: int
    changes_by_author: Dict[str, int]
    changes_by_type: Dict[str, int]
    changes_by_section: Dict[str, int]
    comment_count: int
    comments_by_author: Dict[str, int]
    risk_sections: List[str] = field(default_factory=list)
    conflicted_passages: List[str] = field(default_factory=list)

