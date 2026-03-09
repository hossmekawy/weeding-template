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
            image_filename TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

def authenticate_request(req):
    auth = req.authorization
    if not auth or auth.username != ADMIN_USERNAME or auth.password != ADMIN_PASSWORD:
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

        # Save image locally
        filename = f"canvas_{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = os.path.join(UPLOADS_FOLDER, filename)
        
        image_bytes = None
        if "," in image_data:
            image_data = image_data.split(",")[1]
            try:
                image_bytes = base64.b64decode(image_data)
                with open(filepath, "wb") as f:
                    f.write(image_bytes)
            except Exception as e:
                print(f"Failed to save image locally: {e}")

        # Save to DB
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('INSERT INTO messages (sender_name, message_text, image_filename) VALUES (?, ?, ?)',
                      (sender_name, message_text, filename if image_bytes else None))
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
        
        if image_bytes:
            msg.add_attachment(image_bytes, maintype='image', subtype='png', filename='greeting.png')
            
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
        pdf = pdf_canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        
        y_position = height - 50
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(50, y_position, "Engagement Guestbook Messages")
        y_position -= 40
        
        pdf.setFont("Helvetica", 12)
        
        for idx, row in enumerate(rows):
            if y_position < 150:
                pdf.showPage()
                y_position = height - 50
                pdf.setFont("Helvetica", 12)
                
            pdf.drawString(50, y_position, f"Name: {row['sender_name']}")
            y_position -= 20
            
            pdf.drawString(50, y_position, f"Date: {row['created_at']}")
            y_position -= 20
            
            # Message wraps if too long (simple handling)
            msg_text = row['message_text'][:100] + "..." if len(row['message_text']) > 100 else row['message_text']
            pdf.drawString(50, y_position, f"Message: {msg_text}")
            y_position -= 20

            if row['image_filename']:
                img_path = os.path.join(UPLOADS_FOLDER, row['image_filename'])
                if os.path.exists(img_path):
                    try:
                        # Draw image scaled down
                        pdf.drawImage(img_path, 50, y_position - 100, width=200, height=100, preserveAspectRatio=True)
                        y_position -= 120
                    except Exception as e:
                        print(f"Error drawing image: {e}")
            
            y_position -= 30 # space between records
            
        pdf.save()
        buffer.seek(0)
        
        response = make_response(buffer.getvalue())
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = 'attachment; filename=guestbook.pdf'
        return response
        
    except Exception as e:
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
