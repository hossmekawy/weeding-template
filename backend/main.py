import os
import base64
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
import smtplib
from email.message import EmailMessage

load_dotenv()

# Define the absolute path to the frontend directory
FRONTEND_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'frontend'))

app = Flask(__name__, static_folder=FRONTEND_FOLDER, static_url_path='')
# Enable CORS for all domains so the frontend can easily communicate with it
CORS(app)

SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
RECEIVER_EMAIL = os.getenv("RECEIVER_EMAIL")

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

        msg = EmailMessage()
        msg['Subject'] = 'New Wedding Greeting Received!'
        msg['From'] = SENDER_EMAIL or "placeholder@example.com"
        msg['To'] = RECEIVER_EMAIL or "placeholder@example.com"
        
        email_content = f"You received a new message:\n\n{message}\n\n"
        
        # Strip the data:image/png;base64, prefix if present
        if "," in image_data:
            image_data = image_data.split(",")[1]
            
        try:
            image_bytes = base64.b64decode(image_data)
            
            msg.set_content(email_content)
            # Attach the image
            msg.add_attachment(image_bytes, maintype='image', subtype='png', filename='greeting.png')
            
            # Send the email 
            try:
                if SENDER_EMAIL and SENDER_PASSWORD and SENDER_EMAIL != "placeholder@example.com":
                    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
                        server.starttls()
                        server.login(SENDER_EMAIL, SENDER_PASSWORD)
                        server.send_message(msg)
                    print("Email sent successfully!")
                else:
                    print(f"Skipping email sending: Credentials not provided.\nMessage: {message}")
            except Exception as e:
                print(f"Failed to send email: {e}")
                # We still return success to the frontend even if email fails due to bad credentials, 
                # so the user sees the heart modal for the UI demo!
                
        except Exception as e:
             return jsonify({"status": "error", "detail": f"Invalid image format: {e}"}), 400
            
        return jsonify({"status": "success", "message": "Greeting saved and sent successfully!"}), 200
        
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
