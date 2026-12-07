#!/usr/bin/env python3
"""Extract full text (paragraphs + tables) from EAM SOP .docx files."""
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn

FILES = [
    "Create HTM Work Request.docx",
    "Create a Quick WO.docx",
    "Create a Work Order v4.docx",
    "Create a part.docx",
    "Create an Asset v4.docx",
    "Create new Bin.docx",
]

BASE = "/home/kasm-user/Documents/workOrder/sops/eam/"


def iter_block_items(parent):
    """Yield paragraphs and tables in document order."""
    for child in parent.element.body.iterchildren():
        if child.tag == qn('w:p'):
            yield Paragraph(child, parent)
        elif child.tag == qn('w:tbl'):
            yield Table(child, parent)


def extract_table_text(table):
    lines = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            cell_text = "\n".join(p.text for p in cell.paragraphs)
            cells.append(cell_text)
        lines.append(" | ".join(cells))
    return lines


def extract(path):
    doc = Document(path)
    blocks = []
    for block in iter_block_items(doc):
        if isinstance(block, Paragraph):
            blocks.append(("p", block.text))
        elif isinstance(block, Table):
            for line in extract_table_text(block):
                blocks.append(("t", line))
    # headers / footers
    for section in doc.sections:
        for hp in section.header.paragraphs:
            if hp.text.strip():
                blocks.append(("h", "[HEADER] " + hp.text))
        for fp in section.footer.paragraphs:
            if fp.text.strip():
                blocks.append(("f", "[FOOTER] " + fp.text))
    return blocks


def main():
    out = []
    for fname in FILES:
        path = BASE + fname
        blocks = extract(path)
        texts = [t for kind, t in blocks if t.strip()]
        full_text = "\n".join(texts)
        word_count = len(full_text.split())
        n_p = sum(1 for kind, _ in blocks if kind == "p")
        n_t = sum(1 for kind, _ in blocks if kind == "t")
        out.append((fname, full_text, word_count, n_p, n_t))

    with open("/home/kasm-user/Documents/workOrder/sop_extraction.txt", "w", encoding="utf-8") as f:
        for fname, full_text, word_count, n_p, n_t in out:
            f.write("=" * 80 + "\n")
            f.write(f"FILENAME: {fname}\n")
            f.write(f"WORD COUNT: {word_count}\n")
            f.write(f"PARAGRAPHS: {n_p}  TABLES: {n_t}\n")
            f.write("=" * 80 + "\n\n")
            f.write(full_text)
            f.write("\n\n")

    for fname, full_text, word_count, n_p, n_t in out:
        print(f"{fname}: {word_count} words, {n_p} paragraphs, {n_t} tables")


if __name__ == "__main__":
    main()
