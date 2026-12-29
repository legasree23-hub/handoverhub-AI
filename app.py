"""IT Employee Handover Portal - Flask + SQLite."""
import os
import secrets
import sqlite3
import uuid
import time
from pathlib import Path
from datetime import date
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from ai import predict_priority, rank_replacements
from security import valid_password, valid_username, load_secret, blocked_password

BASE = os.path.dirname(os.path.abspath(__file__))
# A flattened upload otherwise causes missing templates or an unstyled login page.
for required in ("static/style.css", "static/mark.svg", "templates/base.html",
                 "templates/login.html", "templates/register.html", "templates/dashboard.html",
                 "templates/employees.html", "templates/new.html", "templates/detail.html",
                 "templates/profile.html", "templates/error.html"):
    if not (Path(BASE) / required).is_file():
        raise RuntimeError(f"Missing project file: {required}. Restore the original folder structure.")
ALLOWED = {"pdf", "doc", "docx", "txt", "xlsx", "pptx", "png", "jpg"}
TASK_STATUS = ["Pending", "In Progress", "Done"]

DATA = Path(os.environ.get("HANDOVER_DATA_DIR", BASE)).resolve()
DATA.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or load_secret(DATA / ".secret_key"),
    DATABASE=str(DATA / "handover.db"),
    UPLOAD_FOLDER=str(DATA / "uploads"),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  name TEXT NOT NULL, role TEXT NOT NULL, skills TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS handovers (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES users(id),
  replacement_id INTEGER REFERENCES users(id), reason TEXT NOT NULL,
  last_day TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Draft',
  comment TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY, handover_id INTEGER NOT NULL REFERENCES handovers(id),
  title TEXT NOT NULL, details TEXT NOT NULL DEFAULT '', priority TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Pending');
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY, handover_id INTEGER NOT NULL REFERENCES handovers(id),
  filename TEXT NOT NULL, stored_name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts (
  bucket TEXT PRIMARY KEY, count INTEGER NOT NULL, started INTEGER NOT NULL);
"""

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db:
        db.close()


def query(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def init_db():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    get_db().executescript(SCHEMA)
    columns = {r['name'] for r in query('PRAGMA table_info(users)')}
    if 'approved' not in columns:
        execute('ALTER TABLE users ADD COLUMN approved INTEGER NOT NULL DEFAULT 1')
    if 'auth_version' not in columns:
        execute('ALTER TABLE users ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0')


def create_manager(name, username, password):
    """Local operator only; no public manager registration endpoint."""
    name, username = name.strip(), username.strip().lower()
    if not name or len(name) > 100 or not valid_username(username) or not valid_password(password):
        raise ValueError("Use a name, valid username and a strong password of 12–128 characters.")
    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE role='manager'").fetchone():
            raise ValueError("A manager already exists. Use that account; setup does not reset passwords.")
        db.execute("INSERT INTO users (username,password,name,role,skills,approved) VALUES (?,?,?,?,?,1)",
                   (username, generate_password_hash(password), name, "manager", ""))
        db.commit()
    except Exception:
        db.rollback()
        raise


# ---------- security helpers ----------
@app.before_request
def load_user_and_check_csrf():
    g.user = None
    if "user_id" in session:
        g.user = query("SELECT * FROM users WHERE id=?", (session["user_id"],), one=True)
        if not g.user or not g.user["approved"] or session.get("auth_version") != g.user["auth_version"]:
            session.clear()
            g.user = None
    if request.method == "POST":
        token = session.get("csrf")
        if not token or not secrets.compare_digest(token.encode(), request.form.get("csrf", "").encode()):
            abort(400, "Your form expired. Go back, refresh and try again.")


@app.context_processor
def inject_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf": session["csrf"]}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def get_handover(hid):
    """Return a handover only if the logged-in user is allowed to see it."""
    h = query("""SELECT h.*, e.name employee_name, r.name replacement_name
                 FROM handovers h JOIN users e ON e.id=h.employee_id
                 LEFT JOIN users r ON r.id=h.replacement_id WHERE h.id=?""", (hid,), one=True)
    if not h:
        abort(404)
    if g.user["role"] != "manager" and g.user["id"] not in (h["employee_id"], h["replacement_id"]):
        abort(403)
    return h


def require(condition):
    if not condition:
        abort(403, "This action is not allowed at this stage.")


def set_status(hid, status, comment=""):
    execute("UPDATE handovers SET status=?, comment=? WHERE id=?", (status, comment, hid))


def back(hid):
    return redirect(url_for("detail", hid=hid))


# ---------- pages ----------
@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
def friendly_error(error):
    messages = {400: "Your form may have expired. Refresh the page and try again.",
                403: "You do not have permission for this action, or the handover has changed stage.",
                404: "The requested page or record could not be found.",
                413: "The request is too large. Choose a smaller attachment (under 5 MB)."}
    return render_template("error.html", code=error.code, message=messages[error.code]), error.code


def login_bucket(username):
    return (request.remote_addr or "unknown") + "|" + username[:40]


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        now = int(time.time())
        bucket = login_bucket(username)
        execute("DELETE FROM login_attempts WHERE started <= ?", (now-900,))
        attempt = query("SELECT count FROM login_attempts WHERE bucket=?", (bucket,), one=True)
        if attempt and attempt["count"] >= 5:
            flash("Too many failed attempts. Try again in 15 minutes.", "warning")
            return render_template("login.html"), 429
        user = query("SELECT * FROM users WHERE username=?", (username,), one=True) if valid_username(username) else None
        if user and len(password) <= 128 and not blocked_password(password) and check_password_hash(user["password"], password):
            if not user["approved"]:
                flash("Your registration is awaiting manager approval.", "warning")
                return render_template("login.html")
            execute("DELETE FROM login_attempts WHERE bucket=?", (bucket,))
            session.clear()
            session["user_id"] = user["id"]
            session["auth_version"] = user["auth_version"]
            return redirect(url_for("dashboard"))
        execute("INSERT INTO login_attempts (bucket,count,started) VALUES (?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1", (bucket, now))
        flash("Wrong username or password.", "danger")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip().lower()
        skills = request.form.get("skills", "").strip()
        password = request.form.get("password", "")
        if not name or len(name) > 100 or not valid_username(username) or len(skills) > 1000:
            flash("Enter a name, a username of 3–40 letters, numbers, dots, hyphens or underscores, and valid skills.", "danger")
        elif not valid_password(password) or password != request.form.get("confirm"):
            flash("Choose a matching, non-common password of 12–128 characters.", "danger")
        else:
            try:
                execute("INSERT INTO users (username,password,name,role,skills,approved) VALUES (?,?,?,?,?,0)",
                        (username, generate_password_hash(password), name, "employee", skills))
            except sqlite3.IntegrityError:
                flash("That username is already registered.", "danger")
            else:
                flash("Registration submitted. Ask your manager to approve your account.", "success")
                return redirect(url_for("login"))
    return render_template("register.html")


@app.get("/employees")
@login_required
def employees():
    require(g.user["role"] == "manager")
    people = query("SELECT id,name,username,skills,approved FROM users WHERE role='employee' ORDER BY approved,name")
    return render_template("employees.html", people=people)


@app.post("/employees/<int:uid>/approve")
@login_required
def approve_employee(uid):
    require(g.user["role"] == "manager")
    execute("UPDATE users SET approved=1 WHERE id=? AND role='employee'", (uid,))
    flash("Employee approved.", "success")
    return redirect(url_for("employees"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        skills = request.form.get("skills", "").strip()
        password = request.form.get("password", "")
        current = request.form.get("current", "")
        if len(current) > 128 or not check_password_hash(g.user["password"], current):
            flash("Enter your correct current password to save changes.", "danger")
        elif not name or len(name) > 100 or len(skills) > 1000:
            flash("Enter a valid name and skills.", "danger")
        elif password and (not valid_password(password) or password != request.form.get("confirm")):
            flash("Choose a matching, non-common password of 12–128 characters.", "danger")
        else:
            execute("UPDATE users SET name=?,skills=?,password=?,auth_version=auth_version+? WHERE id=?",
                    (name, skills, generate_password_hash(password) if password else g.user["password"], int(bool(password)), g.user["id"]))
            if password:
                session["auth_version"] = g.user["auth_version"] + 1
            flash("Profile updated.", "success")
            return redirect(url_for("profile"))
    return render_template("profile.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    where, args = "", ()
    if g.user["role"] != "manager":
        where, args = "WHERE h.employee_id=? OR h.replacement_id=?", (g.user["id"], g.user["id"])
    handovers = query(f"""SELECT h.*, e.name employee_name, r.name replacement_name
                          FROM handovers h JOIN users e ON e.id=h.employee_id
                          LEFT JOIN users r ON r.id=h.replacement_id {where}
                          ORDER BY h.id DESC""", args)
    by_status = {}
    for h in handovers:
        by_status[h["status"]] = by_status.get(h["status"], 0) + 1
    tasks = query(f"""SELECT t.status, COUNT(*) n FROM tasks t
                      JOIN handovers h ON h.id=t.handover_id {where} GROUP BY t.status""", args)
    counts = {row["status"]: row["n"] for row in tasks}
    return render_template("dashboard.html", handovers=handovers, by_status=by_status,
                           task_counts={s: counts.get(s, 0) for s in TASK_STATUS})


@app.route("/handover/new", methods=["GET", "POST"])
@login_required
def new_handover():
    require(g.user["role"] == "employee")
    if request.method == "POST":
        reason = request.form.get("reason", "").strip()
        last_day = request.form.get("last_day", "")
        try:
            valid = date.fromisoformat(last_day) >= date.today()
        except ValueError:
            valid = False
        if reason and len(reason) <= 2000 and valid:
            hid = execute("INSERT INTO handovers (employee_id,reason,last_day) VALUES (?,?,?)",
                          (g.user["id"], reason, last_day))
            return back(hid)
        flash("Enter a reason and a last working day that is today or later.", "danger")
    return render_template("new.html", today=date.today().isoformat())


@app.route("/handover/<int:hid>")
@login_required
def detail(hid):
    h = get_handover(hid)
    tasks = query("SELECT * FROM tasks WHERE handover_id=?", (hid,))
    docs = query("SELECT * FROM documents WHERE handover_id=?", (hid,))
    suggestions = []
    if g.user["role"] == "manager" and h["status"] == "Approved":
        people = query("SELECT * FROM users WHERE role='employee' AND approved=1 AND id!=?", (h["employee_id"],))
        text = " ".join(f"{t['title']} {t['details']}" for t in tasks)
        suggestions = rank_replacements(text, people)
    return render_template("detail.html", h=h, tasks=tasks, docs=docs,
                           suggestions=suggestions, task_status=TASK_STATUS)


@app.post("/handover/<int:hid>/task")
@login_required
def add_task(hid):
    h = get_handover(hid)
    require(h["status"] == "Draft" and g.user["id"] == h["employee_id"])
    title = request.form.get("title", "").strip()
    details = request.form.get("details", "").strip()
    if title and len(title) <= 200 and len(details) <= 4000:
        execute("INSERT INTO tasks (handover_id,title,details,priority) VALUES (?,?,?,?)",
                (hid, title, details, predict_priority(f"{title} {details}")))
    else:
        flash("Enter a valid task title and details.", "danger")
    return back(hid)


@app.post("/handover/<int:hid>/document")
@login_required
def add_document(hid):
    h = get_handover(hid)
    require(h["status"] == "Draft" and g.user["id"] == h["employee_id"])
    file = request.files.get("file")
    name = secure_filename(file.filename) if file and file.filename else ""
    if "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED:
        stored = f"{uuid.uuid4().hex}_{name}"
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored))
        execute("INSERT INTO documents (handover_id,filename,stored_name) VALUES (?,?,?)",
                (hid, name, stored))
    else:
        flash("Choose a file of type: " + ", ".join(sorted(ALLOWED)), "danger")
    return back(hid)


@app.route("/document/<int:doc_id>")
@login_required
def download(doc_id):
    doc = query("SELECT * FROM documents WHERE id=?", (doc_id,), one=True)
    if not doc:
        abort(404)
    get_handover(doc["handover_id"])  # permission check
    return send_from_directory(app.config["UPLOAD_FOLDER"], doc["stored_name"],
                               as_attachment=True, download_name=doc["filename"])


@app.post("/handover/<int:hid>/submit")
@login_required
def submit(hid):
    h = get_handover(hid)
    require(h["status"] == "Draft" and g.user["id"] == h["employee_id"])
    if query("SELECT 1 FROM tasks WHERE handover_id=?", (hid,)):
        set_status(hid, "Pending Approval")
        flash("Sent to the manager for approval.", "success")
    else:
        flash("Add at least one task before submitting.", "danger")
    return back(hid)


@app.post("/handover/<int:hid>/review")
@login_required
def review(hid):
    h = get_handover(hid)
    require(g.user["role"] == "manager" and h["status"] == "Pending Approval")
    require(request.form.get("decision") in ("approve", "reject"))
    if request.form.get("decision") == "approve":
        set_status(hid, "Approved")
    else:
        set_status(hid, "Draft", "Sent back: " + request.form.get("comment", "").strip())
    return back(hid)


@app.post("/handover/<int:hid>/assign")
@login_required
def assign(hid):
    h = get_handover(hid)
    require(g.user["role"] == "manager" and h["status"] == "Approved")
    person = query("SELECT * FROM users WHERE id=? AND role='employee' AND approved=1 AND id!=?",
                   (request.form.get("replacement_id"), h["employee_id"]), one=True)
    require(person is not None)
    execute("UPDATE handovers SET replacement_id=?, status='Assigned', comment='' WHERE id=?",
            (person["id"], hid))
    return back(hid)


@app.post("/handover/<int:hid>/respond")
@login_required
def respond(hid):
    h = get_handover(hid)
    require(h["status"] == "Assigned" and g.user["id"] == h["replacement_id"])
    require(request.form.get("decision") in ("accept", "decline"))
    if request.form.get("decision") == "accept":
        set_status(hid, "In Progress")
        return back(hid)
    execute("UPDATE handovers SET replacement_id=NULL, status='Approved', comment=? WHERE id=?",
            (f"{g.user['name']} declined. Choose another person.", hid))
    flash("You declined this handover.", "info")
    return redirect(url_for("dashboard"))


@app.post("/task/<int:task_id>/status")
@login_required
def update_task(task_id):
    task = query("SELECT * FROM tasks WHERE id=?", (task_id,), one=True)
    if not task:
        abort(404)
    hid = task["handover_id"]
    h = get_handover(hid)
    status = request.form.get("status")
    require(h["status"] == "In Progress" and g.user["id"] == h["replacement_id"]
            and status in TASK_STATUS)
    execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id))
    if not query("SELECT 1 FROM tasks WHERE handover_id=? AND status!='Done'", (hid,)):
        set_status(hid, "Completed")
        flash("All tasks are done. Handover completed.", "success")
    return back(hid)


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", debug=False)
