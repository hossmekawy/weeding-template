# 💍 Ahmed & Nour — Wedding Invitation Template

A beautiful, full-stack wedding invitation web app where guests can leave a handwritten message or drawing as a digital guestbook. All responses are stored in a local SQLite database and viewable through a private admin dashboard.

---

## ✨ Features

- **Animated Hero** — typewriter names, countdown timer to the wedding day
- **Google Maps** — embedded venue location with directions link
- **Guest Guestbook** — guests can draw on a canvas and write a personal message
- **SQLite Storage** — all responses (name, message, drawing) saved locally — no email required
- **Secret Admin Panel** — view all responses at a hidden URL, never guessable by guests
- **Download Drawings** — each canvas drawing can be downloaded as a PNG

---

## 🗂️ Project Structure

```
weeding-template/
├── backend/
│   ├── main.py          # Flask server — API + static file serving
│   ├── .env             # Environment config (SMTP, admin secret token)
│   ├── requirements.txt # Python dependencies
│   └── greetings.db     # SQLite database (auto-created on first run)
└── frontend/
    ├── index.html       # Main wedding invitation page
    ├── responses.html   # Private admin responses dashboard
    ├── script.js        # Canvas drawing, countdown, form submission
    └── styles.css       # Custom CSS animations
```

---

## 🚀 Getting Started

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Configure Environment

Edit `backend/.env`:

```env
ADMIN_SECRET_TOKEN=your-secret-token-here
```

> If `ADMIN_SECRET_TOKEN` is not set, a random token is **auto-generated** on first run and saved to `.env`.

### 3. Run the Server

```bash
cd backend
python main.py
```

The app will be available at **http://localhost:8000**

---

## 🔐 Admin Panel

View all guest responses at the secret URL:

```
http://localhost:8000/admin/<ADMIN_SECRET_TOKEN>
```

- Only accessible with the correct token — all other paths return **401 Unauthorized**
- Shows each guest's name, message, timestamp, and canvas drawing as a PNG image
- Includes a **Download PNG** button per entry

---

## 🛠️ Tech Stack

| Layer    | Technology                        |
|----------|-----------------------------------|
| Backend  | Python, Flask, Flask-CORS         |
| Database | SQLite (via `sqlite3` stdlib)     |
| Frontend | HTML, Vanilla JS, Tailwind CSS    |
| Fonts    | Google Fonts (Playfair, Great Vibes, Inter) |

---

## 🌿 Customization

| What to change         | Where                              |
|------------------------|------------------------------------|
| Names (Ahmed & Nour)   | `frontend/index.html`              |
| Wedding date & time    | `frontend/index.html` + `script.js` |
| Venue & map embed      | `frontend/index.html`              |
| Color palette          | Tailwind config in `index.html`    |
| Hero photo             | Replace `frontend/hero_photo.jpeg` |

---

## 📄 License

Made with ❤️ for Ahmed & Nour.
