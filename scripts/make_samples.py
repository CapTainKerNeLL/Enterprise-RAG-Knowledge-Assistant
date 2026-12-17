"""Regenerate the binary sample documents (needs: pip install reportlab)."""
from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

out = Path(__file__).resolve().parent.parent / "sample_docs"

doc = Document()
doc.add_heading("Nimbus Labs Leave Policy (fictional sample document)", 1)
doc.add_paragraph("This policy applies to all full-time employees.")
table = doc.add_table(rows=1, cols=2)
for row in [("Leave type", "Days per year"), ("Annual leave", "24"),
            ("Sick leave", "12"), ("Casual leave", "6")]:
    cells = table.rows[0].cells if row[0] == "Leave type" else table.add_row().cells
    cells[0].text, cells[1].text = row
doc.add_heading("Annual leave", 2)
doc.add_paragraph("Employees receive 24 days of annual leave per year. Up to 8 unused "
                  "annual leave days can be carried forward to the next year.")
doc.add_paragraph("Annual leave requests of more than three days must be raised at "
                  "least two weeks in advance.")
doc.save(out / "leave_policy.docx")

styles = getSampleStyleSheet()
sections = [
    ("Nimbus Labs IT Security SOP (fictional sample document)", ""),
    ("Passwords", "Passwords must be at least 14 characters and rotated every 180 days. "
     "Multi-factor authentication is mandatory for all production systems."),
    ("Lost devices", "A lost or stolen laptop must be reported to the security desk "
     "within one hour so that it can be wiped remotely."),
    ("Production access", "Production access is granted for a maximum of eight hours "
     "per request and requires approval from the on-call lead."),
]
story = []
for title, body in sections:
    story += [Paragraph(title, styles["Heading2"]), Paragraph(body, styles["BodyText"])]
SimpleDocTemplate(str(out / "it_security_sop.pdf"), pagesize=A4).build(story)
