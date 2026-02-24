import os
import base64
import sqlite3
import secrets
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

# Define the absolute path to the frontend directory
FRONTEND_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'frontend'))

app = Flask(__name__, static_folder=FRONTEND_FOLDER, static_url_path='')
CORS(app)

# --- SQLite Database Setup ---
DB_PATH = os.path.join(os.path.dirname(__file__), 'greetings.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS greetings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                message TEXT,
                image_base64 TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        # Initialize default music path
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("music_path", "music.mp3"))
        conn.commit()

init_db()

# --- Secret Admin Token ---
# Loaded from .env or auto-generated on first run and saved
SECRET_TOKEN = os.getenv("ADMIN_SECRET_TOKEN")
if not SECRET_TOKEN:
    SECRET_TOKEN = secrets.token_urlsafe(24)
    # Append to .env so it persists across restarts
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    with open(env_path, 'a') as f:
        f.write(f'\nADMIN_SECRET_TOKEN={SECRET_TOKEN}\n')
    print(f"\n🔐 Admin secret token generated and saved to .env")

print(f"📋 Admin panel available at: /admin/{SECRET_TOKEN}")
print(f"📋 Admin API available at:   /api/responses/{SECRET_TOKEN}\n")


# --- API: Save Greeting ---
@app.route("/api/save-greeting", methods=["POST", "OPTIONS"])
def save_greeting():
    if request.method == "OPTIONS":
        return jsonify({"status": "ok"}), 200

    try:
        data = request.json
        if not data:
            return jsonify({"status": "error", "detail": "Missing JSON data"}), 400

        message = data.get("message", "")
        image_data = data.get("image", "")
        name = data.get("name", "")

        # Strip the data:image/png;base64, prefix if present, but keep pure base64
        clean_image = image_data
        if "," in image_data:
            clean_image = image_data.split(",")[1]

        # Validate base64
        try:
            base64.b64decode(clean_image)
        except Exception as e:
            return jsonify({"status": "error", "detail": f"Invalid image format: {e}"}), 400

        # Save to SQLite
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with get_db() as conn:
            conn.execute(
                "INSERT INTO greetings (name, message, image_base64, created_at) VALUES (?, ?, ?, ?)",
                (name, message, clean_image, created_at)
            )
            conn.commit()

        print(f"✅ Greeting saved from: {name or 'Anonymous'}")
        return jsonify({"status": "success", "message": "Greeting saved successfully!"}), 200

    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500


# --- API: Get Settings ---
@app.route("/api/settings", methods=["GET"])
def get_settings():
    try:
        with get_db() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", ("music_path",)).fetchone()
            music_path = row["value"] if row else "music.mp3"
        return jsonify({"status": "success", "settings": {"music_path": music_path}}), 200
    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500


# --- API: Upload Music ---
@app.route(f"/api/upload-music/<token>", methods=["POST"])
def upload_music(token):
    if token != SECRET_TOKEN:
        return jsonify({"status": "error", "detail": "Unauthorized"}), 401

    try:
        if 'music' not in request.files:
            return jsonify({"status": "error", "detail": "No file part"}), 400
        
        file = request.files['music']
        if file.filename == '':
            return jsonify({"status": "error", "detail": "No selected file"}), 400

        if file:
            # Save file to frontend folder
            filename = "music_uploaded.mp3"
            filepath = os.path.join(FRONTEND_FOLDER, filename)
            file.save(filepath)

            # Update database
            with get_db() as conn:
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("music_path", filename))
                conn.commit()

            return jsonify({"status": "success", "message": "Music uploaded successfully!", "filename": filename}), 200

    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500


# --- API: Get All Responses (Secret Endpoint) ---
@app.route(f"/api/responses/<token>", methods=["GET"])
def get_responses(token):
    if token != SECRET_TOKEN:
        return jsonify({"status": "error", "detail": "Unauthorized"}), 401

    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT id, name, message, image_base64, created_at FROM greetings ORDER BY created_at DESC"
            ).fetchall()

        responses = []
        for row in rows:
            responses.append({
                "id": row["id"],
                "name": row["name"],
                "message": row["message"],
                "image_base64": row["image_base64"],
                "created_at": row["created_at"]
            })

        return jsonify({"status": "success", "count": len(responses), "responses": responses}), 200

    except Exception as e:
        return jsonify({"status": "error", "detail": str(e)}), 500


# --- Admin HTML Page (Secret Endpoint) ---
@app.route(f"/admin/<token>")
def admin_page(token):
    if token != SECRET_TOKEN:
        return "Unauthorized", 401
    return send_from_directory(FRONTEND_FOLDER, 'responses.html')


# --- Serve Main Frontend ---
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
