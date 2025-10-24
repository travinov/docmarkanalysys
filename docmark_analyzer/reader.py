from __future__ import annotations

from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple
from zipfile import ZipFile

from lxml import etree

from .models import ChangeRecord, CommentRecord


class DocxChangeExtractor:
    """Parses DOCX files and extracts tracked changes and comments."""

    NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

    CHANGE_TAGS = {
        f"{{{NS['w']}}}ins": "insert",
        f"{{{NS['w']}}}del": "delete",
        f"{{{NS['w']}}}moveTo": "moveTo",
        f"{{{NS['w']}}}moveFrom": "moveFrom",
        f"{{{NS['w']}}}rPrChange": "format",
    }

    HEADING_PREFIX = "Heading"

    def extract(self, docx_path: str) -> Tuple[List[ChangeRecord], List[CommentRecord]]:
        """Extract change and comment records from the given DOCX file."""

        with ZipFile(docx_path) as archive:
            document_xml = archive.read("word/document.xml")
            doc_root = etree.fromstring(document_xml)

            comments = None
            if "word/comments.xml" in archive.namelist():
                comments_xml = archive.read("word/comments.xml")
                comments = etree.fromstring(comments_xml)

        comments_map = self._parse_comments(comments) if comments is not None else {}

        return self._parse_document(doc_root, comments_map)

    def _parse_comments(
        self, comments_root: etree._Element
    ) -> Dict[str, Dict[str, Optional[str]]]:
        comment_map: Dict[str, Dict[str, Optional[str]]] = {}
        for comment_el in comments_root.findall("w:comment", namespaces=self.NS):
            comment_id = comment_el.get(f"{{{self.NS['w']}}}id")
            if comment_id is None:
                continue

            author = comment_el.get(f"{{{self.NS['w']}}}author", "Unknown")
            date_raw = comment_el.get(f"{{{self.NS['w']}}}date")
            timestamp = self._parse_datetime(date_raw)
            comment_text = self._collect_text(comment_el.iterfind(".//w:t", namespaces=self.NS))

            comment_map[comment_id] = {
                "author": author or "Unknown",
                "timestamp": timestamp.isoformat() if timestamp else None,
                "text": comment_text.strip(),
            }

        return comment_map

    def _parse_document(
        self,
        doc_root: etree._Element,
        comments: Dict[str, Dict[str, Optional[str]]],
    ) -> Tuple[List[ChangeRecord], List[CommentRecord]]:
        body = doc_root.find("w:body", namespaces=self.NS)
        if body is None:
            return [], []

        changes: List[ChangeRecord] = []
        comments_records: List[CommentRecord] = []
        current_section: Optional[str] = None

        paragraph_index = 0
        for element in body:
            if element.tag != f"{{{self.NS['w']}}}p":
                continue

            paragraph_index += 1

            paragraph_style = self._get_paragraph_style(element)
            paragraph_plain_text = self._collect_text(
                element.iterfind(".//w:t", namespaces=self.NS)
            ).strip()
            if paragraph_style and paragraph_style.startswith(self.HEADING_PREFIX):
                current_section = paragraph_plain_text or current_section

            paragraph_changes, paragraph_comments = self._extract_from_paragraph(
                element,
                paragraph_index,
                current_section,
                comments,
            )

            changes.extend(paragraph_changes)
            comments_records.extend(paragraph_comments)

        return changes, comments_records

    def _extract_from_paragraph(
        self,
        paragraph: etree._Element,
        paragraph_index: int,
        current_section: Optional[str],
        comments_map: Dict[str, Dict[str, Optional[str]]],
    ) -> Tuple[List[ChangeRecord], List[CommentRecord]]:
        segments: List[Tuple[str, str, Optional[Dict[str, str]], Optional[etree._Element]]] = []
        comment_buffers: Dict[str, List[str]] = {}
        active_comments: Dict[str, None] = {}
        closed_comments: List[str] = []
        emitted_comments: List[CommentRecord] = []

        # Flatten paragraph into ordered segments capturing changes and plain text.
        for node in paragraph.iterchildren():
            self._flatten_node(
                node,
                segments,
                comment_buffers,
                active_comments,
                closed_comments,
            )

        # Emit comments that finished within the paragraph
        for comment_id in closed_comments:
            if comment_id in comment_buffers:
                comment_info = comments_map.get(comment_id)
                if comment_info:
                    emitted_comments.append(
                        CommentRecord(
                            comment_id=comment_id,
                            author=comment_info.get("author", "Unknown"),
                            timestamp=self._parse_datetime(comment_info.get("timestamp")),
                            section=current_section,
                            paragraph_index=paragraph_index,
                            comment_text=comment_info.get("text", ""),
                            commented_text=self._normalize_text("".join(comment_buffers[comment_id])),
                        )
                    )

        # Ensure any comment buffers still active at end of paragraph are emitted using current text.
        for comment_id in list(active_comments.keys()):
            if comment_id in comment_buffers:
                comment_info = comments_map.get(comment_id)
                if comment_info:
                    emitted_comments.append(
                        CommentRecord(
                            comment_id=comment_id,
                            author=comment_info.get("author", "Unknown"),
                            timestamp=self._parse_datetime(comment_info.get("timestamp")),
                            section=current_section,
                            paragraph_index=paragraph_index,
                            comment_text=comment_info.get("text", ""),
                            commented_text=self._normalize_text("".join(comment_buffers[comment_id])),
                        )
                    )
            active_comments.pop(comment_id, None)

        # Extract comment records triggered during parsing (ranges closed inline)
        inline_comments = self._extract_inline_comments(
            segments, paragraph_index, current_section, comments_map
        )
        emitted_comments.extend(inline_comments)

        # Build change records from segments with surrounding context.
        change_records: List[ChangeRecord] = []

        for idx, segment in enumerate(segments):
            if segment[0] != "change":
                continue

            change_meta = segment[2] or {}
            change_text = self._normalize_text(segment[1])

            context_before = self._gather_context(seg for seg in segments[:idx] if seg[0] == "text")
            context_after = self._gather_context(seg for seg in segments[idx + 1 :] if seg[0] == "text")

            change_records.append(
                ChangeRecord(
                    change_id=change_meta.get("id") or f"{paragraph_index}-{idx}",
                    change_type=change_meta.get("type", "unknown"),
                    author=change_meta.get("author", "Unknown"),
                    timestamp=self._parse_datetime(change_meta.get("date")),
                    section=current_section,
                    paragraph_index=paragraph_index,
                    context_before=context_before,
                    changed_text=change_text,
                    context_after=context_after,
                    revision_id=change_meta.get("rsid"),
                )
            )

        return change_records, emitted_comments

    def _flatten_node(
        self,
        node: etree._Element,
        segments: List[Tuple[str, str, Optional[Dict[str, str]], Optional[etree._Element]]],
        comment_buffers: Dict[str, List[str]],
        active_comments: Dict[str, None],
        closed_comments: List[str],
    ) -> None:
        tag = node.tag

        if tag in self.CHANGE_TAGS:
            change_type = self.CHANGE_TAGS[tag]
            text_content = self._collect_text(node.iterfind(".//w:t", namespaces=self.NS))
            metadata = {
                "type": change_type,
                "author": node.get(f"{{{self.NS['w']}}}author", "Unknown"),
                "date": node.get(f"{{{self.NS['w']}}}date"),
                "id": node.get(f"{{{self.NS['w']}}}id"),
                "rsid": node.get(f"{{{self.NS['w']}}}rsidR"),
            }

            if text_content.strip():
                segments.append(("change", text_content, metadata, node))
            return

        if tag == f"{{{self.NS['w']}}}commentRangeStart":
            comment_id = node.get(f"{{{self.NS['w']}}}id")
            if comment_id:
                active_comments[comment_id] = None
                comment_buffers.setdefault(comment_id, [])
            return

        if tag == f"{{{self.NS['w']}}}commentRangeEnd":
            comment_id = node.get(f"{{{self.NS['w']}}}id")
            if comment_id and comment_id in active_comments:
                active_comments.pop(comment_id, None)
                closed_comments.append(comment_id)
            return

        if tag == f"{{{self.NS['w']}}}r":
            text = self._collect_text(node.iterfind(".//w:t", namespaces=self.NS))
            if text:
                segments.append(("text", text, None, node))
                for comment_id in active_comments:
                    comment_buffers.setdefault(comment_id, []).append(text)
            return

        for child in node:
            self._flatten_node(child, segments, comment_buffers, active_comments, closed_comments)

    def _extract_inline_comments(
        self,
        segments: List[Tuple[str, str, Optional[Dict[str, str]], Optional[etree._Element]]],
        paragraph_index: int,
        current_section: Optional[str],
        comments_map: Dict[str, Dict[str, Optional[str]]],
    ) -> List[CommentRecord]:
        records: List[CommentRecord] = []
        for seg_type, _, _, element in segments:
            if seg_type != "text" or element is None:
                continue

            comment_refs = element.findall(".//w:commentReference", namespaces=self.NS)
            for comment_ref in comment_refs:
                comment_id = comment_ref.get(f"{{{self.NS['w']}}}id")
                if not comment_id:
                    continue

                comment_info = comments_map.get(comment_id)
                if not comment_info:
                    continue

                records.append(
                    CommentRecord(
                        comment_id=comment_id,
                        author=comment_info.get("author", "Unknown"),
                        timestamp=self._parse_datetime(comment_info.get("timestamp")),
                        section=current_section,
                        paragraph_index=paragraph_index,
                        comment_text=comment_info.get("text", ""),
                        commented_text=None,
                    )
                )

        return records

    def _get_paragraph_style(self, paragraph: etree._Element) -> Optional[str]:
        p_pr = paragraph.find("w:pPr", namespaces=self.NS)
        if p_pr is None:
            return None
        p_style = p_pr.find("w:pStyle", namespaces=self.NS)
        if p_style is None:
            return None
        return p_style.get(f"{{{self.NS['w']}}}val")

    def _collect_text(self, text_nodes: Iterable[etree._Element]) -> str:
        return "".join(node.text or "" for node in text_nodes)

    def _normalize_text(self, text: str) -> str:
        return " ".join(text.split())

    def _gather_context(
        self, text_segments: Iterable[Tuple[str, str, Optional[Dict[str, str]], Optional[etree._Element]]]
    ) -> str:
        pieces = [seg[1] for seg in text_segments]
        context = " ".join(pieces)
        return self._normalize_text(context)[-200:]

    def _parse_datetime(self, value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
