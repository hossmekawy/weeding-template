import os
import base64
import sqlite3
import datetime
from io import BytesIO
from flask import Flask, request, jsonify, send_from_directory, make_response
from flask_cors import CORS
from dotenv import load_dotenv
import smtplib
from email.message import EmailMessage

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, Table, TableStyle, KeepTogether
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

load_dotenv()

# Define the absolute path to the frontend directory
FRONTEND_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'frontend'))
UPLOADS_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), 'uploads'))
DB_PATH = os.path.join(os.path.dirname(__file__), 'database.db')

if not os.path.exists(UPLOADS_FOLDER):
    os.makedirs(UPLOADS_FOLDER)

app = Flask(__name__, static_folder=FRONTEND_FOLDER, static_url_path='')
# Enable CORS for all domains so the frontend can easily communicate with it
CORS(app)

SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
RECEIVER_EMAIL = os.getenv("RECEIVER_EMAIL")

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "password123")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_name TEXT,
            message_text TEXT,
            image_base64 TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    # Seed default credentials if they don't exist
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("admin_username", ADMIN_USERNAME))
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("admin_password", ADMIN_PASSWORD))
    
    # Auto-migrate if old column exists (basic hack for sqlite)
    try:
        c.execute('ALTER TABLE messages ADD COLUMN image_base64 TEXT')
    except sqlite3.OperationalError:
        pass # Column already exists
    conn.commit()
    conn.close()

init_db()

def get_font_paths():
    fonts = {
        "Amiri": ("Amiri-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/amiri/Amiri-Regular.ttf"),
        "DejaVu": ("DejaVuSans.ttf", "https://github.com/mrbobbytables/unifi-api-browser/raw/master/lib/fonts/DejaVuSans.ttf")
    }
    paths = {}
    for name, (fname, url) in fonts.items():
        local_path = os.path.join(os.path.dirname(__file__), fname)
        if not os.path.exists(local_path):
            print(f"Font {fname} missing. Attempting to download...")
            try:
                import urllib.request
                urllib.request.urlretrieve(url, local_path)
            except Exception as e:
                print(f"Failed to download {fname}: {e}")
                continue
        paths[name] = local_path
    return paths

FONT_PATHS = get_font_paths()
if "Amiri" in FONT_PATHS:
    pdfmetrics.registerFont(TTFont('Amiri', FONT_PATHS["Amiri"]))
if "DejaVu" in FONT_PATHS:
    pdfmetrics.registerFont(TTFont('DejaVu', FONT_PATHS["DejaVu"]))

# Use DejaVu as default as it has better symbol/emoji support
DEFAULT_FONT = 'DejaVu' if "DejaVu" in FONT_PATHS else 'Helvetica'
ARABIC_FONT = 'Amiri' if "Amiri" in FONT_PATHS else DEFAULT_FONT

def reshape_text(text):
    if not text or not HAS_ARABIC_SUPPORT:
        return text
    
    try:
        # Split by tags to avoid reshaping them
        import re
        parts = re.split(r'(<br/>|<[^>]+>)', text)
        reshaped_parts = []
        for part in parts:
            if part.startswith('<'):
                reshaped_parts.append(part)
            else:
                # Reshape Arabic but keep English/Symbols as is if possible
                # arabic_reshaper handles mixed text okayish
                reshaped = arabic_reshaper.reshape(part)
                # get_display is necessary for correct RTL visual order in ReportLab
                # but it can flip English words too. 
                # For long paragraphs, this is the most reliable way for ReportLab.
                bidi_text = get_display(reshaped)
                reshaped_parts.append(bidi_text)
        
        return "".join(reshaped_parts)
    except Exception as e:
        print(f"Error shaping text: {e}")
        return text

def authenticate_request(req):
    auth = req.authorization
    if not auth:
        return False
        
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    row_user = c.execute("SELECT value FROM settings WHERE key='admin_username'").fetchone()
    row_pass = c.execute("SELECT value FROM settings WHERE key='admin_password'").fetchone()
    conn.close()
    
    db_user = row_user[0] if row_user else ADMIN_USERNAME
    db_pass = row_pass[0] if row_pass else ADMIN_PASSWORD
    
    if auth.username != db_user or auth.password != db_pass:
        return False
    return True

@app.route("/api/save-greeting", methods=["POST", "OPTIONS"])
def save_greeting():
    if request.method == "OPTIONS":
        return jsonify({"status": "ok"}), 200

    try:
        data = request.json
        if not data:
            return jsonify({"status": "error", "detail": "Missing JSON data"}), 400
            
        full_message = data.get("message", "")
        # Parse out sender name if possible
        sender_name = "Anonymous"
        message_text = full_message
        if full_message.startswith("From: "):
            parts = full_message.split("\n\n", 1)
            sender_name = parts[0].replace("From: ", "")
            if len(parts) > 1:
                message_text = parts[1]
            else:
                message_text = ""

        image_data = data.get("image", "")

        # Save to DB (Store Base64 directly, no file writing)
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('INSERT INTO messages (sender_name, message_text, image_base64) VALUES (?, ?, ?)',
                      (sender_name, message_text, image_data if image_data else None))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Failed to save to DB: {e}")

        # Try Email Sending (Optional)
        msg = EmailMessage()
        msg['Subject'] = 'New Engagement Greeting Received!'
        msg['From'] = SENDER_EMAIL or "placeholder@example.com"
        msg['To'] = RECEIVER_EMAIL or "placeholder@example.com"
        
        email_content = f"You received a new message:\n\n{full_message}\n\n"
        msg.set_content(email_content)
        
        if image_data and "," in image_data:
            try:
                image_bytes = base64.b64decode(image_data.split(",")[1])
                msg.add_attachment(image_bytes, maintype='image', subtype='png', filename='greeting.png')
            except Exception as e:
                print(f"Failed to attach image to email: {e}")
            
        try:
            if SENDER_EMAIL and SENDER_PASSWORD and SENDER_EMAIL != "placeholder@example.com":
                with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
                    server.starttls()
                    server.login(SENDER_EMAIL, SENDER_PASSWORD)
                    server.send_message(msg)
                print("Email sent successfully!")
            else:
                print(f"Skipping email sending: Credentials not provided.\nMessage: {full_message}")
        except Exception as e:
            print(f"Failed to send email: {e}")
            
        return jsonify({"status": "success", "message": "Greeting saved and sent successfully!"}), 200
        
    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500

@app.route("/api/admin/messages", methods=["GET"])
def get_messages():
    if not authenticate_request(request):
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('SELECT * FROM messages ORDER BY created_at DESC')
        rows = c.fetchall()
        conn.close()
        
        messages = [dict(row) for row in rows]
        return jsonify({"status": "success", "data": messages}), 200
    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500

@app.route("/api/admin/upload-media", methods=["POST"])
def upload_media():
    if not authenticate_request(request):
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    if 'file' not in request.files:
        return jsonify({"status": "error", "message": "No file part"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"status": "error", "message": "No selected file"}), 400
        
    file_type = request.form.get("type")
    if file_type == "music":
        filename = "background_music.mp3"
    elif file_type == "hero":
        filename = "hero_photo.jpeg"
    else:
        return jsonify({"status": "error", "message": "Invalid type parameters"}), 400
        
    filepath = os.path.join(UPLOADS_FOLDER, filename)
    file.save(filepath)
    return jsonify({"status": "success", "message": f"{filename} updated safely!"}), 200

@app.route("/api/admin/update-credentials", methods=["POST"])
def update_credentials():
    if not authenticate_request(request):
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    try:
        data = request.json
        if not data:
            return jsonify({"status": "error", "message": "Missing JSON data"}), 400
            
        secret_key = data.get("secret_key", "")
        if secret_key != "qodix":
            return jsonify({"status": "error", "message": "Invalid master secret key"}), 403
            
        username = data.get("username", "").strip()
        password = data.get("password", "").strip()
        
        if not username or not password:
            return jsonify({"status": "error", "message": "Username and password cannot be empty"}), 400

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("admin_username", username))
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("admin_password", password))
        conn.commit()
        conn.close()

        return jsonify({"status": "success", "message": "Credentials updated successfully!"}), 200

    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500

@app.route("/api/admin/settings", methods=["GET"])
def get_settings():
    # Public endpoint to know the active media files if we want dynamic names later, 
    # but currently files just overwrite 'background_music.mp3' and 'hero_photo.jpeg'.
    # We return the static names for simplicity. In the future this could query the DB.
    return jsonify({
        "status": "success", 
        "data": {
            "music_path": "api/media/background_music.mp3",
            "hero_path": "api/media/hero_photo.jpeg"
        }
    }), 200

@app.route("/api/media/<filename>")
def serve_media(filename):
    if os.path.exists(os.path.join(UPLOADS_FOLDER, filename)):
        return send_from_directory(UPLOADS_FOLDER, filename)
    # Fallback to frontend directory for default hero if not uploaded yet
    if filename == "hero_photo.jpeg":
        return send_from_directory(FRONTEND_FOLDER, filename)
        
    return "Not Found", 404

@app.route("/api/admin/download-pdf", methods=["GET"])
def download_pdf():
    if not authenticate_request(request):
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('SELECT * FROM messages ORDER BY created_at DESC')
        rows = c.fetchall()
        conn.close()

        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer, 
            pagesize=letter,
            rightMargin=inch, 
            leftMargin=inch, 
            topMargin=inch, 
            bottomMargin=inch
        )
        
        # Define brand colors to match UI
        COLOR_SALMON = colors.HexColor("#FF8C69")
        COLOR_TEXT_MAIN = colors.HexColor("#4A3B38")
        COLOR_TEXT_MUTED = colors.HexColor("#8C7A77")
        COLOR_BG_CARD = colors.HexColor("#FFFDFB")

        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle(
            name='TitleStyle',
            parent=styles['Heading1'],
            fontName=DEFAULT_FONT + '-Bold' if DEFAULT_FONT == 'Helvetica' else DEFAULT_FONT,
            fontSize=24,
            textColor=COLOR_SALMON,
            alignment=1, # Center
            spaceAfter=30
        )
        
        name_style = ParagraphStyle(
            name='NameStyle',
            fontName=DEFAULT_FONT + '-Bold' if DEFAULT_FONT == 'Helvetica' else DEFAULT_FONT,
            fontSize=14,
            textColor=COLOR_TEXT_MAIN,
            spaceAfter=4
        )
        
        date_style = ParagraphStyle(
            name='DateStyle',
            fontName=DEFAULT_FONT + '-Oblique' if DEFAULT_FONT == 'Helvetica' else DEFAULT_FONT,
            fontSize=10,
            textColor=COLOR_TEXT_MUTED,
            spaceAfter=12
        )
        
        msg_style = ParagraphStyle(
            name='MsgStyle',
            fontName=DEFAULT_FONT,
            fontSize=12,
            textColor=COLOR_TEXT_MAIN,
            leading=18,
            spaceAfter=12,
            splitLongWords=True,
            allowWidows=1,
            allowOrphans=1,
            # If using get_display, we should NOT use wordWrap='RTL' 
            # as it might double-reverse or cause mixed text issues.
            # We treat the string as a visual LTR string.
            alignment=2, # Right alignment
        )
        
        def add_footer(canvas, doc):
            canvas.saveState()
            canvas.setFont('Helvetica-Bold', 10)
            page_width = letter[0]
            # Draw gray text
            canvas.setFillColor(colors.HexColor("#8C7A77"))
            canvas.drawRightString(page_width / 2.0 + 10, 0.5 * inch, "Powered by ")
            # Draw QODIX orange/yellow logo
            canvas.setFillColor(colors.HexColor("#FF8C69"))
            canvas.drawString(page_width / 2.0 + 10, 0.5 * inch, "QODIX.ai")
            canvas.restoreState()

        body_elements = []
        body_elements.append(Paragraph("Kareem & Nouran's Guestbook", title_style))
        
        for row in rows:
            entry_parts = []
            
            # Formatted text parsing
            safe_name = reshape_text(row['sender_name'].replace("<", "&lt;").replace(">", "&gt;")) if row['sender_name'] else "Anonymous"
            safe_msg = reshape_text(row['message_text'].replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")) if row['message_text'] else ""
            
            # Add elements directly instead of using a Table wrapper to allow splitting across pages
            body_elements.append(Paragraph(safe_name, name_style))
            body_elements.append(Paragraph(row['created_at'], date_style))
            
            if safe_msg:
                try:
                    body_elements.append(Paragraph(safe_msg, msg_style))
                except Exception as e:
                    print(f"Error rendering paragraph: {e}")
                    # Fallback if specific formatting fails
                    body_elements.append(Paragraph("Error rendering message content", msg_style))

            # Image processing
            if row['image_base64'] and "," in row['image_base64']:
                try:
                    img_data = base64.b64decode(row['image_base64'].split(",")[1])
                    img_io = BytesIO(img_data)
                    # Create a scalable platypus Image
                    img = RLImage(img_io)
                    # Limit width to 4 inches, maintain aspect ratio
                    max_width = 4 * inch
                    if img.drawWidth > max_width:
                        scaling = max_width / img.drawWidth
                        img.drawWidth = max_width
                        img.drawHeight = img.drawHeight * scaling
                    
                    body_elements.append(Spacer(1, 10))
                    body_elements.append(img)
                except Exception as e:
                    print(f"Error drawing image: {e}")

            # Separator line
            from reportlab.platypus import HRFlowable
            body_elements.append(Spacer(1, 15))
            body_elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#FFB09C"), spaceBefore=5, spaceAfter=5))
            body_elements.append(Spacer(1, 15))
            
        # Build the document
        doc.build(body_elements, onFirstPage=add_footer, onLaterPages=add_footer)
        buffer.seek(0)
        
        response = make_response(buffer.getvalue())
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = 'attachment; filename=Kareem_Nouran_Guestbook.pdf'
        return response
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "detail": str(e)}), 500

@app.route("/")
def serve_index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route("/<path:path>")
def serve_static(path):
    if os.path.exists(os.path.join(app.static_folder, path)):
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, 'index.html')

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
