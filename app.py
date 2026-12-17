import os, re, uuid, sqlite3, secrets, time
from pathlib import Path
from functools import wraps
import requests
import fitz
from flask import Flask, render_template, request, jsonify, session, send_file, redirect, url_for, flash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()
BASE = Path(__file__).resolve().parent
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", BASE / "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = os.getenv("DB_PATH", str(BASE / "printjobs.db"))
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024

FAST2SMS_KEY = os.getenv("FAST2SMS_API_KEY", "")
FAST2SMS_OTP_ID = os.getenv("FAST2SMS_OTP_ID", "")
AGENT_KEY = os.getenv("AGENT_KEY", "")
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, mobile TEXT NOT NULL, filename TEXT NOT NULL,
            stored_path TEXT NOT NULL, pages TEXT NOT NULL, copies INTEGER NOT NULL,
            color TEXT NOT NULL DEFAULT 'bw', status TEXT NOT NULL,
            created REAL NOT NULL, updated REAL NOT NULL, error TEXT DEFAULT ''
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS otp_requests (
            id TEXT PRIMARY KEY, mobile TEXT NOT NULL, otp_request_id TEXT,
            file_path TEXT NOT NULL, filename TEXT NOT NULL, pages TEXT NOT NULL,
            copies INTEGER NOT NULL, color TEXT NOT NULL, created REAL NOT NULL
        )""")
init_db()

def agent_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not AGENT_KEY or request.headers.get("X-Agent-Key") != AGENT_KEY:
            return jsonify(error="Unauthorized"), 401
        return fn(*args, **kwargs)
    return wrapper

def admin_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def valid_pages(spec, total):
    # Accept comma-separated pages/ranges: 1-4,7,9-10
    if not re.fullmatch(r"\d+(-\d+)?(,\s*\d+(-\d+)?)*", spec or ""):
        return False
    selected = set()
    for part in spec.replace(" ", "").split(","):
        if "-" in part:
            a, b = map(int, part.split("-"))
            if a > b or a < 1 or b > total: return False
            selected.update(range(a, b + 1))
        else:
            n = int(part)
            if n < 1 or n > total: return False
            selected.add(n)
    return bool(selected) and len(selected) <= 500

def fast2sms_send(mobile):
    if not FAST2SMS_KEY or not FAST2SMS_OTP_ID:
        raise RuntimeError("SMS service is not configured. Add FAST2SMS_API_KEY and FAST2SMS_OTP_ID in .env")
    r = requests.post("https://www.fast2sms.com/dev/otp/send",
        headers={"Authorization": FAST2SMS_KEY, "Content-Type": "application/json", "accept": "application/json"},
        json={"otp_id": FAST2SMS_OTP_ID, "mobile": mobile}, timeout=20)
    data = r.json()
    if not r.ok or not data.get("return"):
        raise RuntimeError(data.get("message", "OTP send failed"))
    return data.get("request_id", "")

def fast2sms_verify(mobile, otp):
    r = requests.post("https://www.fast2sms.com/dev/otp/verify",
        headers={"Authorization": FAST2SMS_KEY, "Content-Type": "application/json", "accept": "application/json"},
        json={"mobile": mobile, "otp": otp}, timeout=20)
    data = r.json()
    return bool(r.ok and data.get("return"))

@app.get("/")
def index():
    return render_template("index.html")

@app.post("/api/upload")
def upload_pdf():
    f = request.files.get("pdf")
    if not f or not f.filename.lower().endswith(".pdf"):
        return jsonify(error="कृपया PDF फाइल चुनें।"), 400
    name = secure_filename(f.filename) or "document.pdf"
    file_id = uuid.uuid4().hex
    path = UPLOAD_DIR / f"{file_id}.pdf"
    f.save(path)
    try:
        doc = fitz.open(path)
        total = doc.page_count
        doc.close()
    except Exception:
        path.unlink(missing_ok=True)
        return jsonify(error="यह PDF पढ़ी नहीं जा सकी।"), 400
    if total < 1 or total > 1000:
        path.unlink(missing_ok=True)
        return jsonify(error="PDF में 1 से 1000 तक पेज होने चाहिए।"), 400
    session["upload"] = {"path": str(path), "filename": name, "total": total}
    return jsonify(total_pages=total, filename=name)
@app.get("/api/job/<job_id>")
def job_status(job_id):
    with db() as c:
        row = c.execute("SELECT id,status,error,created FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row: return jsonify(error="Job नहीं मिला।"), 404
    return jsonify(dict(row))

@app.get("/api/agent/jobs")
@agent_auth
def agent_jobs():
    with db() as c:
        rows = c.execute("SELECT * FROM jobs WHERE status='pending' ORDER BY created LIMIT 3").fetchall()
        for row in rows:
            c.execute("UPDATE jobs SET status='printing',updated=? WHERE id=? AND status='pending'", (time.time(),row["id"]))
    return jsonify(jobs=[{"id":r["id"],"filename":r["filename"],"pages":r["pages"],"copies":r["copies"],"color":r["color"]} for r in rows])

@app.get("/api/agent/jobs/<job_id>/file")
@agent_auth
def agent_file(job_id):
    with db() as c:
        row = c.execute("SELECT stored_path FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row or not Path(row["stored_path"]).exists(): return jsonify(error="PDF नहीं मिला।"), 404
    return send_file(row["stored_path"], as_attachment=True, download_name=f"{job_id}.pdf")

@app.post("/api/agent/jobs/<job_id>/status")
@agent_auth
def agent_status(job_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in ("completed","failed"): return jsonify(error="Invalid status"), 400
    with db() as c:
        c.execute("UPDATE jobs SET status=?,error=?,updated=? WHERE id=?",
                  (status, str(data.get("error",""))[:500], time.time(), job_id))
    return jsonify(ok=True)

@app.get("/admin/login")
def admin_login():
    return render_template("login.html")

@app.post("/admin/login")
def admin_login_post():
    if request.form.get("username") == ADMIN_USER and secrets.compare_digest(request.form.get("password",""), ADMIN_PASSWORD):
        session["admin"] = True
        return redirect(url_for("admin"))
    flash("गलत username या password")
    return redirect(url_for("admin_login"))

@app.get("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("index"))

@app.get("/admin")
@admin_auth
def admin():
    with db() as c:
        rows = c.execute("SELECT id,mobile,filename,pages,copies,color,status,created,error FROM jobs ORDER BY created DESC LIMIT 200").fetchall()
    return render_template("admin.html", jobs=rows)

@app.get("/health")
def health(): return jsonify(ok=True)

@app.route("/api/print", methods=["POST"])
def create_print_job():
    data = request.get_json(silent=True) or request.form

    upload = session.get("upload")
    if not upload:
        return jsonify({"error": "Please upload PDF first"}), 400

    pages = data.get("pages", "")
    copies = data.get("copies", 1)
    color = data.get("color", "bw")

    try:
        copies = int(copies)
        if not 1 <= copies <= 20:
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({"error": "Copies must be 1 to 20"}), 400

    selected_pages = valid_pages(pages, upload["total"])
    if not selected_pages:
        return jsonify({"error": "Invalid page selection"}), 400

    job_id = str(uuid.uuid4())
    now = time.time()

    con = db()
    con.execute("""
        INSERT INTO jobs
        (id, mobile, filename, stored_path, pages,
         copies, color, status, created, updated)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        job_id,
        "0000000000",
        upload["filename"],
        upload["path"],
        pages,
        copies,
        color,
        "pending",
        now,
        now
    ))
    con.commit()
    con.close()

    return jsonify({
        "success": True,
        "job_id": job_id,
        "message": "Print request submitted"
    }), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
