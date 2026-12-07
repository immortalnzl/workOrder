import docx, os
DOCX_DIR = "/home/kasm-user/Documents/workOrder/sops/eam"
FILES = [
    "EAM Asset Disposal Procedure.docx",
    "External Labour Rate Override.docx",
    "How to Receipt Goods DONOT USE.docx",
    "Inbox generation.docx",
    "Labour exceptions.docx",
    "Lookup Scheduled IPMs.docx",
]
for fname in FILES:
    path = os.path.join(DOCX_DIR, fname)
    doc = docx.Document(path)
    extra = []
    for section in doc.sections:
        for p in section.header.paragraphs:
            if p.text.strip(): extra.append(f"HEADER: {p.text}")
        for p in section.footer.paragraphs:
            if p.text.strip(): extra.append(f"FOOTER: {p.text}")
    if extra:
        print(f"=== {fname} ===")
        for e in extra: print(e)
print("DONE")
