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

from fpdf import FPDF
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

# Helper for shaping - now used specifically for segments
def reshape_segment(text):
    if not text or not HAS_ARABIC_SUPPORT:
        return text
    try:
        # Check if text contains Arabic characters
        if any('\u0600' <= c <= '\u06FF' or '\u0750' <= c <= '\u077F' or '\u08A0' <= c <= '\u08FF' for c in text):
            reshaped = arabic_reshaper.reshape(text)
            return get_display(reshaped)
        return text
    except:
        return text

class GuestbookPDF(FPDF):
    def header(self):
        self.set_font("Amiri", "", 24)
        self.set_text_color(255, 140, 105) # Salmon
        self.cell(0, 20, reshape_segment("Kareem & Nouran's Guestbook"), 0, 1, "C")
        self.ln(10)

    def footer(self):
        self.set_y(-15)
        self.set_font("helvetica", "B", 10)
        self.set_text_color(140, 122, 119) # Muted
        
        # Center the footer manually
        text1 = "Powered by "
        text2 = "QODIX.ai"
        w1 = self.get_string_width(text1)
        w2 = self.get_string_width(text2)
        total_w = w1 + w2
        start_x = (self.w - total_w) / 2
        
        self.set_x(start_x)
        self.cell(w1, 10, text1, 0, 0, "L")
        self.set_text_color(255, 140, 105) # Salmon
        self.cell(w2, 10, text2, 0, 0, "L")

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

        pdf = GuestbookPDF()
        
        # Add Fonts
        base_path = os.path.dirname(__file__)
        amiri_path = os.path.join(base_path, "Amiri-Regular.ttf")
        dejavu_path = os.path.join(base_path, "DejaVuSans.ttf")
        
        has_amiri = os.path.exists(amiri_path)
        has_dejavu = os.path.exists(dejavu_path)
        
        if has_amiri:
            pdf.add_font("Amiri", "", amiri_path)
        if has_dejavu:
            pdf.add_font("DejaVu", "", dejavu_path)
            # Use DejaVu as fallback for emojis
            pdf.set_fallback_fonts(["DejaVu"])
        
        pdf.add_page()
        
        for row in rows:
            name = row['sender_name'] or "Anonymous"
            msg = row['message_text'] or ""
            date = row['created_at'] or ""
            
            # Use Amiri for Arabic segments
            pdf.set_font("Amiri" if has_amiri else "helvetica", "", 14)
            pdf.set_text_color(74, 59, 56) # Main text color
            pdf.multi_cell(0, 8, reshape_segment(name), align="R")
            
            pdf.set_font("Amiri" if has_amiri else "helvetica", "", 10)
            pdf.set_text_color(140, 122, 119) # Muted text
            pdf.multi_cell(0, 6, reshape_segment(date), align="R")
            
            pdf.set_font("Amiri" if has_amiri else "helvetica", "", 12)
            pdf.set_text_color(74, 59, 56)
            # multi_cell with align="R" and reshaped text provides perfect Arabic support
            # fpdf2 fallback fonts handle the emojis in between
            pdf.multi_cell(0, 8, reshape_segment(msg.replace("<br/>", "\n")), align="R")
            
            # --- Image Support ---
            if row['image_base64'] and "," in row['image_base64']:
                try:
                    import base64
                    from io import BytesIO
                    img_bytes = base64.b64decode(row['image_base64'].split(",")[1])
                    img_io = BytesIO(img_bytes)
                    # Limit width to 100mm, align center
                    pdf.ln(5)
                    pdf.image(img_io, x=pdf.w/2 - 50, w=100)
                    pdf.ln(5)
                except Exception as e:
                    print(f"Error embedding image: {e}")
            
            # --- Separator ---
            pdf.ln(5)
            # Draw line
            curr_y = pdf.get_y()
            pdf.set_draw_color(255, 176, 156) # Light salmon
            pdf.line(pdf.l_margin, curr_y, pdf.w - pdf.r_margin, curr_y)
            pdf.ln(10)

        # Output to bytes
        pdf_bytes = pdf.output()
        
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = 'attachment; filename=guestbook.pdf'
        return response

    except Exception as e:
        print(f"PDF creation failed: {e}")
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
