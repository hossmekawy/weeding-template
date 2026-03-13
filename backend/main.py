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

import pdfkit
from jinja2 import Template
import emoji
import re

HAS_ARABIC_SUPPORT = True 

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

# Helper to convert emojis to Twemoji images
def replace_emojis(text):
    if not text:
        return text
    
    # Get all emojis with their positions
    emoji_data = emoji.emoji_list(text)
    if not emoji_data:
        return text
    
    # Sort backwards to replace without index shifts
    emoji_data.sort(key=lambda x: x['match_start'], reverse=True)
    
    new_text = list(text)
    for emot in emoji_data:
        char = emot['emoji']
        # Convert emoji char to hex codepoints (e.g. ❤️ -> 2764)
        # Twemoji uses lowercase hex
        codepoints = []
        for c in char:
            cp = hex(ord(c))[2:]
            # Remove VS16 (fe0f) as Twemoji doesn't always use it in filenames
            if cp != "fe0f":
                codepoints.append(cp)
        
        # Twemoji uses - separator for combined emojis
        codepoint_str = "-".join(codepoints)
        
        # Replace emoji with img tag
        img_tag = f'<img src="https://cdn.jsdelivr.net/gh/twitter/twemoji@latest/assets/72x72/{codepoint_str}.png" class="emoji">'
        new_text[emot['match_start']:emot['match_end']] = list(img_tag)
        
    return "".join(new_text)

# Also need to escape HTML before replacing emojis to prevent broken tags
def format_message(text):
    if not text:
        return ""
    
    # 1. Escape < and > using private chars so they aren't captured by the English regex
    escaped = text.replace("<", "\x01").replace(">", "\x02")
    
    # 2. Wrap English/Latin text in a span to prevent Bidi word shifting in wkhtmltopdf
    # We match chunks of basic latin characters, numbers, and common punctuation.
    # Using [ \t] instead of \s so we don't accidentally match and wrap newlines.
    escaped = re.sub(
        r'([a-zA-Z0-9]+(?:[ \t.,!\'?-]+[a-zA-Z0-9]+)*)', 
        r'<span dir="ltr" style="unicode-bidi: embed;">\1</span>', 
        escaped
    )
    
    # 3. Restore HTML entities and convert newlines to <br/>
    escaped = escaped.replace("\x01", "&lt;").replace("\x02", "&gt;").replace("\n", "<br/>")
    
    return replace_emojis(escaped)

# PDF Template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ar">
<head>
    <meta charset="UTF-8">
    <style>
        @font-face {
            font-family: 'AmiriLocal';
            src: url('{{ amiri_path }}') format('truetype');
            font-weight: normal;
        }
        body {
            font-family: 'AmiriLocal', 'Amiri', serif;
            background-color: #FDFBF7;
            margin: 0;
            padding: 40px;
            color: #333333;
            -webkit-print-color-adjust: exact;
        }
        .container {
            width: 100%;
            max-width: 800px;
            margin: 0 auto;
        }
        .header {
            text-align: center;
            margin-bottom: 70px;
            padding-bottom: 30px;
            border-bottom: 1px solid #EAE0D5;
        }
        .header h1 {
            font-size: 56px;
            color: #C49A6C;
            margin: 0;
            font-weight: normal;
        }
        .header p {
            font-size: 20px;
            color: #8C8C8C;
            margin-top: 10px;
            letter-spacing: 2px;
            text-transform: uppercase;
        }
        .message-card {
            background: #FFFFFF;
            border-radius: 8px;
            padding: 50px;
            margin-bottom: 60px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.03);
            border: 1px solid #F2ECE4;
            page-break-inside: avoid;
            text-align: center;
            position: relative;
        }
        .sender-name {
            font-weight: bold;
            font-size: 28px;
            color: #C49A6C;
            margin-bottom: 5px;
            display: block;
        }
        .date {
            font-size: 13px;
            color: #AAAAAA;
            text-transform: uppercase;
            letter-spacing: 1.5px;
            margin-bottom: 35px;
            display: block;
        }
        .content {
            font-size: 26px;
            line-height: 2.2;
            color: #444444;
            direction: rtl; 
            margin: 0 auto;
            max-width: 95%;
            word-wrap: break-word;
        }
        .emoji {
            height: 1.2em;
            width: 1.2em;
            vertical-align: -0.2em;
            margin: 0 3px;
        }
        .gallery-wrap {
            margin-top: 40px;
            padding: 15px;
            background: #FFFFFF;
            border: 1px solid #EAE0D5;
            box-shadow: 0 4px 15px rgba(0,0,0,0.05);
            display: inline-block;
            border-radius: 4px;
        }
        .guest-image {
            max-width: 100%;
            max-height: 500px;
            object-fit: contain;
            display: block;
        }
        .footer {
            text-align: center;
            margin-top: 100px;
            padding-top: 40px;
            border-top: 1px solid #EAE0D5;
            font-size: 15px;
            color: #A0A0A0;
            letter-spacing: 1.5px;
            text-transform: uppercase;
        }
        .qodix {
            color: #C49A6C;
            font-weight: bold;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>كريم ونوران</h1>
            <p>Engagement Guestbook</p>
        </div>

        {% for row in rows %}
        <div class="message-card">
            <span class="sender-name">{{ row.sender_name or 'Anonymous' }}</span>
            <span class="date">{{ row.created_at[:10] }}</span>
            
            <div class="content">
                {{ row.formatted_msg | safe }}
            </div>
            
            {% if row.image_base64 %}
            <div class="gallery-wrap">
                <img src="{{ row.image_base64 }}" class="guest-image">
            </div>
            {% endif %}
        </div>
        {% endfor %}

        <div class="footer">
            Beautifully captured by <span class="qodix">QODIX.ai</span>
        </div>
    </div>
</body>
</html>
"""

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

        # Prepare paths for fonts
        base_path = os.path.dirname(os.path.abspath(__file__))
        amiri_path = os.path.join(base_path, "Amiri-Regular.ttf")
        amiri_url = "file:///" + amiri_path.replace("\\", "/")

        # Format messages with emoji support
        processed_rows = []
        for row in rows:
            row_dict = dict(row)
            row_dict['formatted_msg'] = format_message(row['message_text'])
            processed_rows.append(row_dict)

        # Render HTML template
        template = Template(HTML_TEMPLATE)
        html_content = template.render(
            rows=processed_rows, 
            amiri_path=amiri_url
        )

        # PDF options
        options = {
            'page-size': 'Letter',
            'encoding': "UTF-8",
            'margin-top': '0.75in',
            'margin-bottom': '0.75in',
            'margin-left': '0.75in',
            'margin-right': '0.75in',
            'quiet': '',
            'enable-local-file-access': None,
            'no-outline': None
        }

        # Config for PythonAnywhere (common paths)
        config = None
        wkhtml_paths = [
            r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe',
            '/usr/bin/wkhtmltopdf',
            '/usr/local/bin/wkhtmltopdf'
        ]
        
        for path in wkhtml_paths:
            if os.path.exists(path):
                config = pdfkit.configuration(wkhtmltopdf=path)
                break

        # Generate PDF
        try:
            pdf_bytes = pdfkit.from_string(html_content, False, options=options, configuration=config)
        except Exception as e:
            # Fallback if binary is not found in standard paths
            print(f"Primary pdfkit attempt failed: {e}. Trying default configuration.")
            pdf_bytes = pdfkit.from_string(html_content, False, options=options)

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
