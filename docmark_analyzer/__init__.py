"""
DocMark Analyzer package.

Provides utilities for extracting tracked changes and comments from DOCX files
and producing structured registries and analytical reports.
"""

from .llm import LLMError, generate_llm_summary
from .models import ChangeRecord, CommentRecord, AnalyticsResult
from .reader import DocxChangeExtractor

__all__ = [
    "ChangeRecord",
    "CommentRecord",
    "AnalyticsResult",
    "DocxChangeExtractor",
    "generate_llm_summary",
    "LLMError",
]
