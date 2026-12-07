#!/usr/bin/env python
"""Extract all text (paragraphs and tables) from the 6 EAM SOP docx files."""
import docx
import os

DOCX_DIR = "/home/kasm-user/Documents/workOrder/sops/eam"

FILES = [
    "EAM Asset Disposal Procedure.docx",
    "External Labour Rate Override.docx",
    "How to Receipt Goods DONOT USE.docx",
    "Inbox generation.docx",
    "Labour exceptions.docx",
    "Lookup Scheduled IPMs.docx",
]


def extract_docx_text(path):
    """Return (paragraphs_text, tables_text, word_count)."""
    document = docx.Document(path)

    out_parts = []

    # Headers / footers (per section)
    for section in document.sections:
        for p in section.header.paragraphs:
            if p.text.strip():
                out_parts.append(f"[HEADER] {p.text}")
        for p in section.footer.paragraphs:
            if p.text.strip():
                out_parts.append(f"[FOOTER] {p.text}")

    # Paragraphs (body)
    for para in document.paragraphs:
        if para.text.strip():
            out_parts.append(para.text)

    # Tables
    for table_idx, table in enumerate(document.tables):
        out_parts.append(f"[TABLE {table_idx + 1}]")
        for row in table.rows:
            cells = []
            for cell in row.cells:
                cell_text = cell.text.replace("\n", " / ")
                cells.append(cell_text)
            out_parts.append(" | ".join(cells))
        out_parts.append(f"[END TABLE {table_idx + 1}]")

    full_text = "\n".join(out_parts)
    word_count = len(full_text.split())
    return full_text, word_count


for fname in FILES:
    path = os.path.join(DOCX_DIR, fname)
    print("=" * 80)
    print(f"FILE: {fname}")
    print("=" * 80)
    try:
        text, wc = extract_docx_text(path)
        print(text)
        print("-" * 80)
        print(f"WORD COUNT: {wc}")
    except Exception as e:
        print(f"ERROR extracting {fname}: {e}")
    print()
