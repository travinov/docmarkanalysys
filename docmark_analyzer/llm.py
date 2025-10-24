from __future__ import annotations

import os
from textwrap import dedent
from typing import List

from dotenv import load_dotenv

from .models import AnalyticsResult, ChangeRecord, CommentRecord


class LLMError(RuntimeError):
    """Raised when the LLM summary generation fails."""


def generate_llm_summary(
    analytics: AnalyticsResult,
    changes: List[ChangeRecord],
    comments: List[CommentRecord],
    model: str = "gpt-4o-mini",
    temperature: float = 0.2,
    max_changes: int = 25,
    max_comments: int = 15,
) -> str:
    """Generate an analytical summary of the document using an LLM."""

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - import guard
        raise LLMError(
            "Пакет openai не установлен. Установите зависимости из pyproject.toml."
        ) from exc

    load_dotenv()

    api_key = os.getenv("DOCMARK_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LLMError(
            "Не найден API ключ. Установите переменную окружения OPENAI_API_KEY или DOCMARK_OPENAI_API_KEY."
        )

    client = OpenAI(api_key=api_key)

    change_digest = _summarize_changes(changes, max_changes)
    comment_digest = _summarize_comments(comments, max_comments)

    prompt = dedent(
        f"""
        Ты эксперт по документообороту и редактуре. На основе данных о правках и комментариях
        подготовь структурированный аналитический свод:
        1. Краткий обзор ключевых тенденций и рисков (2-3 пункта).
        2. Выводы по авторам (кто и что правит, потенциальные узкие места).
        3. Рекомендации по дальнейшим действиям.

        Используй предоставленные метрики и выдержки. Если данных мало, честно укажи это.

        === Метрики ===
        Всего правок: {analytics.total_changes}
        Всего комментариев: {analytics.comment_count}

        Правки по авторам: {analytics.changes_by_author}
        Правки по типам: {analytics.changes_by_type}
        Правки по разделам: {analytics.changes_by_section}
        Комментарии по авторам: {analytics.comments_by_author}
        Рискованные разделы: {analytics.risk_sections or "нет"}
        Конфликтные параграфы: {analytics.conflicted_passages or "нет"}

        === Выборка правок ===
        {change_digest or "правки отсутствуют"}

        === Выборка комментариев ===
        {comment_digest or "комментарии отсутствуют"}
        """
    ).strip()

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": "Ты профессиональный редактор и аналитик правок."},
                {"role": "user", "content": prompt},
            ],
        )
    except Exception as exc:  # pragma: no cover - network errors
        raise LLMError(f"Сбой при обращении к LLM: {exc}") from exc

    choice = response.choices[0] if response.choices else None
    message = choice.message.content if choice and choice.message else ""
    return (message or "").strip() or "LLM не вернул содержимого."


def _summarize_changes(changes: List[ChangeRecord], max_items: int) -> str:
    lines: List[str] = []
    for record in changes[:max_items]:
        context = []
        if record.context_before:
            context.append(f"до: {record.context_before}")
        context.append(f"правка: {record.changed_text}")
        if record.context_after:
            context.append(f"после: {record.context_after}")
        context_str = " | ".join(context)
        lines.append(
            f"- [{record.change_type}] {record.section or 'Без секции'}, п.{record.paragraph_index}, "
            f"{record.author or 'Unknown'} — {context_str}"
        )
    if len(changes) > max_items:
        lines.append(f"... и ещё {len(changes) - max_items} правок.")
    return "\n".join(lines)


def _summarize_comments(comments: List[CommentRecord], max_items: int) -> str:
    lines: List[str] = []
    for record in comments[:max_items]:
        fragment = record.commented_text or "(фрагмент не зафиксирован)"
        lines.append(
            f"- {record.author or 'Unknown'} в {record.section or 'Без секции'}, п.{record.paragraph_index}: "
            f"«{record.comment_text}» → контекст: {fragment}"
        )
    if len(comments) > max_items:
        lines.append(f"... и ещё {len(comments) - max_items} комментариев.")
    return "\n".join(lines)
