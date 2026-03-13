import sys
import os
import re
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    HAS_ARABIC_SUPPORT = True
except ImportError:
    HAS_ARABIC_SUPPORT = False

def reshape_text(text):
    if not text or not HAS_ARABIC_SUPPORT:
        return text
    try:
        parts = re.split(r'(<br/>|<[^>]+>)', text)
        reshaped_parts = []
        for part in parts:
            if part.startswith('<'):
                reshaped_parts.append(part)
            else:
                reshaped = arabic_reshaper.reshape(part)
                bidi_text = get_display(reshaped)
                reshaped_parts.append(bidi_text)
        return "".join(reshaped_parts)
    except Exception as e:
        print(f"Error shaping text: {e}")
        return text

def test_pdf_fix():
    print("Testing PDF Generation with Arabic text and Emojis...")
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=letter,
        rightMargin=inch, 
        leftMargin=inch, 
        topMargin=inch, 
        bottomMargin=inch
    )
    
    # Register fonts
    fonts = ["Amiri-Regular.ttf", "DejaVuSans.ttf"]
    for f in fonts:
        p = os.path.join("backend", f)
        if os.path.exists(p):
            name = "Amiri" if "Amiri" in f else "DejaVu"
            pdfmetrics.registerFont(TTFont(name, p))
            print(f"Registered {name}")

    DEFAULT_FONT = 'DejaVu' if os.path.exists("backend/DejaVuSans.ttf") else 'Helvetica'

    styles = getSampleStyleSheet()
    
    msg_style = ParagraphStyle(
        name='MsgStyle',
        fontName=DEFAULT_FONT,
        fontSize=12,
        textColor=colors.HexColor("#4A3B38"),
        leading=18,
        spaceAfter=12,
        splitLongWords=True,
        allowWidows=1,
        allowOrphans=1,
        alignment=2, # Right alignment
    )
    
    name_style = ParagraphStyle(
        name='NameStyle',
        fontName=DEFAULT_FONT,
        fontSize=14,
        textColor=colors.HexColor("#4A3B38"),
        spaceAfter=4,
        alignment=2,
    )
    
    date_style = ParagraphStyle(
        name='DateStyle',
        fontName=DEFAULT_FONT,
        fontSize=10,
        textColor=colors.HexColor("#8C7A77"),
        spaceAfter=12,
        alignment=2,
    )

    body_elements = []
    
    # Mixed Arabic, English, and Emojis
    test_message = "مبروك للعروسين! ❤️💍 Congrats to the happy couple! ✨<br/>نتمنى لكم حياة سعيدة."
    
    # Add multiple entries
    for i in range(3):
        body_elements.append(Paragraph(reshape_text(f"Sender {i} (كريم ونوران)"), name_style))
        body_elements.append(Paragraph(reshape_text("2026-03-13 12:00:00"), date_style))
        body_elements.append(Paragraph(reshape_text(test_message), msg_style))
        
        body_elements.append(Spacer(1, 15))
        body_elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#FFB09C"), spaceBefore=5, spaceAfter=5))
        body_elements.append(Spacer(1, 15))

    try:
        doc.build(body_elements)
        print("SUCCESS: PDF generated successfully with Arabic and Emojis!")
        return True
    except Exception as e:
        print(f"FAILED: PDF generation failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    if test_pdf_fix():
        sys.exit(0)
    else:
        sys.exit(1)
