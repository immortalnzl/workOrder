#!/usr/bin/env python3
"""Extract all text from SOP .docx files using python-docx."""
import docx
import sys
from pathlib import Path

EAM_DIR = Path("/home/kasm-user/Documents/workOrder/sops/eam")

FILES = [
    "05-EAM SOP IPM-Changing Asset IPM.docx",
    "Add to Screen Cache.docx",
    "Asset Registration process EAM.docx",
    "Change Location Name.docx",
    "Change User Service Contact.docx",
    "Configure Users for Multiple Service Contacts.docx",
]


def iter_block_items(parent):
    """Yield paragraphs and tables in document order."""
    from docx.document import Document as _Doc
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    if isinstance(parent, _Doc):
        parent_elm = parent.element.body
    else:
        raise ValueError("something's not right")

    for child in parent_elm.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


def extract_table(table, indent=""):
    lines = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            # Get all text in the cell (paragraphs)
            cell_text = "\n".join(p.text for p in cell.paragraphs if p.text.strip())
            cells.append(cell_text)
        lines.append(" | ".join(cells))
    return lines


def extract_file(path):
    doc = docx.Document(str(path))
    out_lines = []

    # Body content in order
    for block in iter_block_items(doc):
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        if isinstance(block, Paragraph):
            if block.text.strip():
                style = block.style.name if block.style else ""
                out_lines.append(f"[P:{style}] {block.text}")
        elif isinstance(block, Table):
            out_lines.append("[TABLE]")
            out_lines.extend(extract_table(block))
            out_lines.append("[/TABLE]")

    # Headers and footers
    for section in doc.sections:
        for hdr in section.header.paragraphs:
            if hdr.text.strip():
                out_lines.append(f"[HEADER] {hdr.text}")
        for ftr in section.footer.paragraphs:
            if ftr.text.strip():
                out_lines.append(f"[FOOTER] {ftr.text}")

    full_text = "\n".join(out_lines)
    # Word count: split on whitespace
    word_count = len(full_text.split())
    return full_text, word_count


def main():
    for fname in FILES:
        path = EAM_DIR / fname
        if not path.exists():
            print(f"=== {fname} ===")
            print("FILE NOT FOUND")
            print("Word count: 0")
            print("=" * 60)
            continue
        try:
            text, wc = extract_file(path)
        except Exception as e:
            print(f"=== {fname} ===")
            print(f"ERROR: {e}")
            print("Word count: 0")
            print("=" * 60)
            continue
        print(f"=== {fname} ===")
        print(text)
        print(f"Word count: {wc}")
        print("=" * 60)
        print()


if __name__ == "__main__":
    main()
