import listing
from staff_names import display_names
import notifications
from urllib.parse import urlsplit,parse_qs
import identity
import ledger
import service
import logging
import limits
from tracking import create_tracking_key, matches_tracking_key, encode, check_attempt, throttled_short
import hashlib
import json
import os
import re
import secrets
import sqlcipher3 as sqlite3
import storage
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from schema import MCH_DIRECTORY, DEPTS, APPROVED_DEPARTMENTS, DEPARTMENT_CODES, SECTIONS

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("OVR_DB", ROOT / "ovr.sqlite3"))
LOCAL = timezone(timedelta(hours=3))
ADMIN_ACCOUNT = "admin-root"
ADMIN_USERNAME = os.getenv("OVR_ADMIN_USERNAME","ovr-admin").lower()
ACCOUNT_STATES = ("pending", "active", "disabled")
ROLES = {ADMIN_ACCOUNT: None}
USERNAMES = {ADMIN_USERNAME: ADMIN_ACCOUNT}
ACCOUNT_NAMES = {ADMIN_ACCOUNT: ("مدير الجودة", "Quality Director")}

ACTIONS = {
    "assess": ("assessment", "manager", (7, 8, 9, 12), "review"),
    "review": ("review", "risk", (10, 11), "response"),
    "respond": ("response", "responding", (13,), "feedback"),
    "reporter-feedback": ("feedback", "owner", (14,), "feedback"),
    "manager-feedback": ("feedback", "manager", (15,), "feedback"),
    "close": ("feedback", "risk", (11,), "closed"),
}
CURRENT_ACTIONS = {
    "route": ("intake", "risk", (), "assessment"),
    "assess": ("assessment", "manager", (7, 8, 9, 12), "review"),
    "review": ("review", "risk", (10, 11, 12), "response"),
    "respond": ("response", "responding", (13,), "feedback"),
    "reporter-feedback": ACTIONS["reporter-feedback"],
    "manager-feedback": ACTIONS["manager-feedback"],
    "close": ("feedback", "risk", (11,), "closed"),
}
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/ui.js": ("ui.js", "text/javascript; charset=utf-8"),
          "/ui.css": ("ui.css", "text/css; charset=utf-8"),
          "/logo.png": ("logo.png", "image/png")}


class Invalid(ValueError):
    pass


def now():
    return datetime.now(LOCAL)


def connect():
    db = storage.connect(DB)
    db.execute("PRAGMA busy_timeout=5000")
    db.row_factory = sqlite3.Row
    return db


EMAIL_DOMAINS = ('hhc.med.sa', 'moh.gov.sa')
USERNAME_PATTERN = r'[A-Za-z0-9]+(?:[._+-][A-Za-z0-9]+)*'


def init():
    if not re.fullmatch(USERNAME_PATTERN,ADMIN_USERNAME) or len(ADMIN_USERNAME)>64:
        raise RuntimeError("Invalid administrator username configuration")
    if limits.difficulty() and len(os.environ.get("OVR_POW_SECRET",""))<32:
        raise RuntimeError("Configure a strong OVR_POW_SECRET before enabling proof of work")
    legacy=Path(DB).with_name("ovr-demo.sqlite3")
    if not Path(DB).exists() and legacy.exists():
        raise RuntimeError("Migrate the existing OVR database before starting the service")
    with closing(connect()) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "demo_accounts" in tables:
            if "staff_accounts" in tables: raise RuntimeError("Conflicting staff directories")
            db.execute("ALTER TABLE demo_accounts RENAME TO staff_accounts")
        db.executescript("DROP TABLE IF EXISTS factors; DROP TABLE IF EXISTS email_checks; DROP TABLE IF EXISTS verification_mail;")
        db.executescript(ledger.DDL)
        db.executescript("""
            CREATE TABLE IF NOT EXISTS rate_limits(scope TEXT PRIMARY KEY,uses INTEGER,expires INTEGER);
            CREATE INDEX IF NOT EXISTS rate_expiry ON rate_limits(expires);
            CREATE TABLE IF NOT EXISTS auth_limits (
                scope TEXT PRIMARY KEY, failures INTEGER NOT NULL, until_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mail_queue (
                report TEXT, stage TEXT, account TEXT, attempts INTEGER DEFAULT 0,
                due REAL NOT NULL, PRIMARY KEY(report,stage,account)
            );
            CREATE INDEX IF NOT EXISTS mail_due ON mail_queue(due);
            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY, ar TEXT NOT NULL,en TEXT NOT NULL,active INTEGER NOT NULL,position INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS report_flags (
                report TEXT PRIMARY KEY, kind TEXT NOT NULL, reason TEXT NOT NULL,
                original TEXT, flagged_owner TEXT
            );
            CREATE INDEX IF NOT EXISTS report_flags_owner ON report_flags(flagged_owner);
            CREATE TABLE IF NOT EXISTS report_sequence (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                last_number INTEGER NOT NULL
            );
            INSERT OR IGNORE INTO report_sequence VALUES (1, 0);
            CREATE TABLE IF NOT EXISTS tracking_attempts (
                report_id TEXT PRIMARY KEY,
                failures INTEGER NOT NULL,
                retry_after TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY, owner TEXT, token TEXT, sections TEXT NOT NULL,
                stage TEXT NOT NULL, timeline TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS reports_owner ON reports(owner);
            CREATE INDEX IF NOT EXISTS reports_stage ON reports(stage);
            CREATE TABLE IF NOT EXISTS staff_accounts (
                username TEXT PRIMARY KEY, account TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL, department INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS account_controls (
                account TEXT PRIMARY KEY, role TEXT NOT NULL, status TEXT NOT NULL,
                department INTEGER, password_hash TEXT
            );
            CREATE TABLE IF NOT EXISTS account_audit (
                id INTEGER PRIMARY KEY, actor TEXT NOT NULL, target TEXT NOT NULL,
                role TEXT NOT NULL, status TEXT NOT NULL, department INTEGER,
                password_reset INTEGER NOT NULL, at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, account TEXT NOT NULL, expires TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY, report TEXT, action TEXT, actor TEXT, at TEXT
            );
        """)
        db.execute("UPDATE reports SET stage='feedback' WHERE stage='release'")
        db.executemany("INSERT OR IGNORE INTO departments VALUES (?,?,?,?,?)",
                       [(i,labels[0],labels[1],int(i in APPROVED_DEPARTMENTS),
                         APPROVED_DEPARTMENTS.index(i) if i in APPROVED_DEPARTMENTS else i+1000) for i,labels in enumerate(DEPTS)])
        db.execute("CREATE TABLE IF NOT EXISTS directory_migrations (version TEXT PRIMARY KEY)")
        version = "mch-2026-12-11"
        if not db.execute("SELECT 1 FROM directory_migrations WHERE version=?", (version,)).fetchone():
            previous = db.execute("SELECT * FROM departments ORDER BY active DESC,id").fetchall()
            db.execute("UPDATE departments SET active=0")
            for position,(code,ar,en) in enumerate(MCH_DIRECTORY):
                match = next((r for r in previous if r["ar"].strip()==ar and r["en"].strip()==en),None)
                if code:
                    index = DEPARTMENT_CODES.index(code)
                    builtin = next(r for r in previous if r["id"]==index)
                    if (builtin["ar"],builtin["en"]) == tuple(DEPTS[index]) or (builtin["ar"],builtin["en"]) == (ar,en):
                        match = builtin
                if match is None:
                    db.execute("INSERT INTO departments(ar,en,active,position) VALUES (?,?,1,?)",(ar,en,position))
                else:
                    db.execute("UPDATE departments SET ar=?,en=?,active=1,position=? WHERE id=?",(ar,en,position,match["id"]))
            db.execute("INSERT INTO directory_migrations VALUES (?)",(version,))
        directory_update = "mch-quality-and-networking-v1"
        if not db.execute("SELECT 1 FROM directory_migrations WHERE version=?", (directory_update,)).fetchone():
            db.execute("UPDATE departments SET ar='إدارة الجودة' WHERE ar='إدارة الجودة (مدير النظام)'")
            db.execute("UPDATE departments SET en='Quality Management' WHERE en IN (?,?)",
                       ("Quality Managemnet (System Admin)", "Quality Management (System Admin)"))
            support = db.execute(
                "SELECT id FROM departments WHERE ar=? OR en=? COLLATE NOCASE ORDER BY active DESC,id LIMIT 1",
                ("الدعم الفني والشبكات", "Technical Support and Networking")
            ).fetchone()
            labels = ("الدعم الفني والشبكات", "Technical Support and Networking")
            if support:
                db.execute("UPDATE departments SET ar=?,en=?,active=1 WHERE id=?", (*labels, support[0]))
            else:
                db.execute("INSERT INTO departments(ar,en,active,position) SELECT ?,?,1,coalesce(max(position),0)+1 FROM departments", labels)
            db.execute("INSERT INTO directory_migrations VALUES (?)", (directory_update,))
        db.execute("CREATE TABLE IF NOT EXISTS department_bindings (purpose TEXT PRIMARY KEY, department INTEGER NOT NULL)")
        db.execute("INSERT OR IGNORE INTO department_bindings SELECT 'risk_quality',id FROM departments "
                   "WHERE active=1 AND (ar='إدارة الجودة' OR en='Quality Management' COLLATE NOCASE OR id=?) "
                   "ORDER BY (ar='إدارة الجودة' OR en='Quality Management' COLLATE NOCASE) DESC,id LIMIT 1",
                   (DEPARTMENT_CODES.index("qual"),))
        quality = quality_department(db)
        if quality is not None:
            db.execute("UPDATE staff_accounts SET department=? WHERE account IN "
                       "(SELECT account FROM account_controls WHERE role='risk' AND department IS NULL)", (quality,))
            db.execute("UPDATE account_controls SET department=? WHERE role='risk' AND department IS NULL", (quality,))
        db.execute("CREATE TABLE IF NOT EXISTS rejected_registrations "
                   "(id INTEGER PRIMARY KEY, department INTEGER, role TEXT, details TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL)")
        # Restore the correction path for reports from the release that offered final rejection.
        for report in db.execute("SELECT id,sections,timeline FROM reports WHERE stage='rejected'").fetchall():
            sections=json.loads(report["sections"])
            timeline=json.loads(report["timeline"])
            sections["16"]=sections.pop("17",None) or sections.get("16",{})
            timeline["return"]=timeline.get("reject-report") or timeline.get("return") or timeline["create"]
            db.execute("UPDATE reports SET stage='returned',sections=?,timeline=? WHERE id=?",
                       (json.dumps(sections),json.dumps(timeline),report["id"]))
        db.execute("UPDATE OR IGNORE mail_queue SET stage='returned' WHERE stage='rejected'")
        db.execute("DELETE FROM mail_queue WHERE stage='rejected'")
        for table in ("mail_queue",):
            if "failed" not in {r["name"] for r in db.execute("PRAGMA table_info("+table+")")}:
                db.execute("ALTER TABLE "+table+" ADD COLUMN failed INTEGER NOT NULL DEFAULT 0")
        if "event_time" not in {r["name"] for r in db.execute("PRAGMA table_info(mail_queue)")}:
            db.execute("ALTER TABLE mail_queue ADD COLUMN event_time TEXT")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(staff_accounts)")}
        for column in ("email", "password_hash", "mobile", "job_title", "english_name", "badge"):
            if column not in columns:
                db.execute(f"ALTER TABLE staff_accounts ADD COLUMN {column} TEXT")
        if db.execute("SELECT 1 FROM staff_accounts WHERE username=?",(ADMIN_USERNAME,)).fetchone():
            raise RuntimeError("Administrator username conflicts with staff directory")
        if "last_seen" not in {r["name"] for r in db.execute("PRAGMA table_info(sessions)")}:
            db.execute("ALTER TABLE sessions ADD COLUMN last_seen REAL NOT NULL DEFAULT 0")
            db.execute("DELETE FROM sessions")



def validate_mobile(value):
    if not re.fullmatch(r"05[0-9]{8}", value) or len(set(value[2:])) == 1:
        raise Invalid("invalid_mobile")


def employee_badge(value):
    if not isinstance(value,str) or (value and not re.fullmatch(r"[0-9]{1,32}",value)):
        raise Invalid("digits")
    return value


def reporter_contact(payload):
    mobile, title = payload.get("mobile", ""), payload.get("title", "")
    if not isinstance(mobile, str) or not isinstance(title, str) or len(title.strip()) > 120:
        raise Invalid("invalid")
    mobile = mobile.strip()
    if mobile:
        validate_mobile(mobile)
    return mobile, title.strip()


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def account_control(db, account, department):
    control = db.execute("SELECT * FROM account_controls WHERE account=?", (account,)).fetchone()
    if control:
        return control["role"], control["status"], control["department"], control["password_hash"]
    return (account or "").split("-")[0], "active", department, None


def stored_password(password):
    salt = secrets.token_hex(16)
    return salt + ":" + password_hash(password, salt)


DUMMY_HASH = stored_password(secrets.token_urlsafe(40))


def verify_password(password, stored):
    if not stored or ":" not in stored:
        return False
    salt, expected = stored.split(":", 1)
    return secrets.compare_digest(password_hash(password, salt), expected)


class LocalPasswords:
    verify=staticmethod(verify_password)


PASSWORD_PROVIDER: identity.IdentityProvider=LocalPasswords()


def quality_department(db):
    row = db.execute("SELECT d.id FROM department_bindings b JOIN departments d ON d.id=b.department "
                     "WHERE b.purpose='risk_quality' AND d.active=1").fetchone()
    return row[0] if row else None


def optional_english_name(value):
    if value is None or value=="":
        return None
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z][A-Za-z .’'-]{0,119}",value.strip()):
        raise Invalid("english_name_invalid")
    return value.strip()


def active_departments(db):
    return [row[0] for row in db.execute("SELECT id FROM departments WHERE active=1 ORDER BY position,id")]


def manage_departments(db,payload):
    action = payload.get("action")
    key = payload.get("id")
    if action != "add" and (type(key) is not int or key not in active_departments(db)):
        raise Invalid("invalid")
    if action == "remove":
        db.execute("UPDATE departments SET active=0 WHERE id=?", (key,))
        return dict(ok=True)
    ar,en = payload.get("ar"),payload.get("en")
    if action not in ("add","edit") or not all(isinstance(x,str) and 1 <= len(x.strip()) <= 120 for x in (ar,en)):
        raise Invalid("invalid")
    ar,en = ar.strip(),en.strip()
    if db.execute("SELECT 1 FROM departments WHERE active=1 AND (ar=? OR en=? COLLATE NOCASE) AND id!=?",(ar,en,key if action=="edit" else -1)).fetchone():
        raise Invalid("invalid")
    if action=="add":
        db.execute("INSERT INTO departments(ar,en,active,position) SELECT ?,?,1,coalesce(max(position),0)+1 FROM departments",(ar,en))
    else:
        db.execute("UPDATE departments SET ar=?,en=? WHERE id=?",(ar,en,key))
    return dict(ok=True)


def password_policy(value,user,email,current_hash=None):
    if not identity.password_ok(value,user,email) or (current_hash and verify_password(value,current_hash)):
        raise Invalid("password_policy")


class PasswordChange:
    """Compute expensive checks before locking; bind results to the observed credential."""
    def __init__(self, current_hash, current, replacement):
        self.snapshot=current_hash
        self.confirmed=isinstance(current,str) and len(current)<=128 and verify_password(current,current_hash)
        self.reused=bool(current_hash and verify_password(replacement,current_hash))
        self.replacement=stored_password(replacement)

    def check(self, current_hash):
        if self.snapshot!=current_hash: raise Invalid("credentials")
        if self.reused: raise Invalid("password_policy")
        return self.replacement


def prepare_change(db,path,payload,session_id,cutoff):
    if path not in ("/api/profile/password","/api/admin/password","/api/admin/accounts") or not session_id:
        return None
    replacement=payload.get("password")
    if not isinstance(replacement,str) or not 8<=len(replacement)<=128: return None
    session=db.execute("SELECT account FROM sessions WHERE id=? AND expires>? AND last_seen>=?",(digest(session_id[1]),now().isoformat(),cutoff)).fetchone()
    if not session: return None
    account=session[0]
    if path.startswith("/api/admin/") and account!=ADMIN_ACCOUNT: return None
    if path=="/api/admin/accounts":
        username=payload.get("username")
        if not isinstance(username,str): return None
        row=db.execute("SELECT account,password_hash FROM staff_accounts WHERE username=?",(username,)).fetchone()
        if row: account=row[0]
        else: return PasswordChange(None,None,replacement)
    else:
        row=db.execute("SELECT account,password_hash FROM staff_accounts WHERE account=?",(account,)).fetchone()
    old=account_control(db,account,None)[3] or (os.getenv("OVR_ADMIN_HASH") if account==ADMIN_ACCOUNT else row[1] if row else None)
    return PasswordChange(old,payload.get("current"),replacement)


def manage_accounts(db, method, payload, actor, at, change=None):
    if method == "GET":
        accounts = [(ADMIN_USERNAME,ADMIN_ACCOUNT,ACCOUNT_NAMES[ADMIN_ACCOUNT],None,None,True)]
        accounts.extend((r["username"],r["account"],display_names(r),r["email"],r["department"],True)
                        for r in db.execute("SELECT * FROM staff_accounts WHERE account LIKE 'staff-%'"))
        entries = []
        for user,key,names,email,department,private_password in accounts:
            role,status,department,override = account_control(db,key,department)
            entries.append(dict(username=user,names=names,email=email,department=department,role=role,status=status,
                                protected=key==ADMIN_ACCOUNT, private_password=private_password or bool(override)))
        overrides = {r["username"]:dict(r) for r in db.execute("SELECT username,english_name,mobile,job_title AS title,badge FROM staff_accounts")}
        for entry in entries:
            entry.update(overrides.get(entry["username"],{}))
        entries.sort(key=lambda entry: (entry["status"] != "pending", entry["username"]))
        audit = [dict(row) for row in db.execute("SELECT * FROM account_audit ORDER BY id DESC LIMIT 30")]
        return dict(accounts=entries,audit=audit)
    username = payload.get("username")
    if not isinstance(username, str) or username == ADMIN_USERNAME:
        raise Invalid("invalid")
    registered = db.execute("SELECT * FROM staff_accounts WHERE username=?", (username,)).fetchone()
    operation=payload.get("operation","edit")
    if operation=="create":
        if not re.fullmatch(USERNAME_PATTERN,username) or len(username)>64 or username!=username.lower() or username in USERNAMES or registered:
            raise Invalid("username_taken")
        name,domain,password=payload.get("name"),payload.get("domain"),payload.get("password")
        if not isinstance(name,str) or not 1<=len(name.strip())<=60 or domain not in EMAIL_DOMAINS:
            raise Invalid("invalid")
        password_policy(password,username,username+"@"+domain)
        mobile,title=reporter_contact(payload)
        target="staff-"+secrets.token_hex(16)
        db.execute("INSERT INTO staff_accounts(username,account,display_name,department,email,mobile,job_title,password_hash) VALUES (?,?,?,?,?,?,?,?)",
                   (username,target,name.strip(),-1,username+"@"+domain,mobile,title,change.check(None)))
        registered=db.execute("SELECT * FROM staff_accounts WHERE account=?",(target,)).fetchone()
    elif operation not in ("edit","delete"):
        raise Invalid("invalid")
    target = USERNAMES.get(username) or (registered["account"] if registered else None)
    if not target:
        raise LookupError()
    if target == actor:
        raise PermissionError()
    if operation=="delete":
        if db.execute("SELECT 1 FROM reports WHERE owner=? LIMIT 1",(target,)).fetchone() or db.execute("SELECT 1 FROM audit WHERE actor=? LIMIT 1",(target,)).fetchone():
            raise Invalid("account_has_history")
        role,_,dept,_=account_control(db,target,registered["department"])
        db.execute("DELETE FROM sessions WHERE account=?",(target,))
        db.execute("DELETE FROM mail_queue WHERE account=?",(target,))
        db.execute("DELETE FROM account_controls WHERE account=?",(target,))
        db.execute("DELETE FROM staff_accounts WHERE account=?",(target,))
        db.execute("INSERT INTO account_audit(actor,target,role,status,department,password_reset,at) VALUES (?,?,?,?,?,0,?)",(actor,username,role,"deleted",dept,at))
        return dict(success=True)
    if operation=="edit":
        existing_role,existing_status,existing_dept,_=account_control(db,target,registered["department"])
        payload={"role":existing_role,"status":existing_status,"department":existing_dept,**payload}
    role,status,department = (payload.get("role"),payload.get("status"),payload.get("department"))
    if role not in ("reporter","manager","risk") or status not in ACCOUNT_STATES:
        raise Invalid("invalid")
    if operation=="create" and role=="risk":
        department=quality_department(db)
        if department is None: raise Invalid("quality_unavailable")
    original_department = registered["department"] if registered else ROLES[target]
    _, _, current_department, override = account_control(db, target, original_department)
    if (department is not None or role != "risk") and (type(department) is not int or (department not in active_departments(db) and department != current_department)):
        raise Invalid("invalid")
    password = payload.get("password", "")
    if password and operation!="create":
        password_policy(password,username,registered["email"])
        change.check(override or registered["password_hash"])
    name=payload.get("name",registered["display_name"])
    if not isinstance(name,str) or not 1<=len(name.strip())<=60:
        raise Invalid("invalid")
    english_name=optional_english_name(payload.get("english_name",registered["english_name"]))
    new_user=payload.get("new_username",username)
    if not isinstance(new_user,str) or len(new_user)>64 or not re.fullmatch(USERNAME_PATTERN,new_user) or new_user!=new_user.lower():
        raise Invalid("invalid")
    if new_user!=username and (new_user in USERNAMES or db.execute("SELECT 1 FROM staff_accounts WHERE username=?",(new_user,)).fetchone()):
        raise Invalid("username_taken")
    address=payload.get("email",registered["email"])
    if "email" in payload and (not isinstance(address,str) or address.count("@")!=1 or not re.fullmatch(USERNAME_PATTERN,address.split("@")[0]) or address.split("@")[1].lower() not in EMAIL_DOMAINS):
        raise Invalid("email_domain")
    mobile,title=reporter_contact({"mobile":payload.get("mobile",registered["mobile"] or ""),"title":payload.get("title",registered["job_title"] or "")})
    badge=employee_badge(payload.get("badge",registered["badge"] or ""))
    if password: password_policy(password,new_user,address)
    db.execute("UPDATE staff_accounts SET username=?,email=?,mobile=?,job_title=?,badge=?,display_name=?,english_name=?,department=? WHERE account=?",
               (new_user,address,mobile,title,badge,name.strip(),english_name,department if department is not None else -1,target))
    db.execute("INSERT OR REPLACE INTO account_controls VALUES (?,?,?,?,?)",
               (target,role,status,department,change.replacement if password and operation!="create" else override))
    db.execute("DELETE FROM sessions WHERE account=?", (target,))
    db.execute("INSERT INTO account_audit (actor,target,role,status,department,password_reset,at) VALUES (?,?,?,?,?,?,?)",
               (actor,username,role,status,department,bool(password),at))
    return dict(success=True)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def validate(number, payload, sections, departments=None):
    raw = payload.get(str(number), {})
    if not isinstance(raw, dict):
        raise Invalid("invalid")
    if number == 2 and sections["3"]["type"] not in (0, 1):
        return {}
    result = {}
    for field in SECTIONS[number]["fields"]:
        key, kind, options = field["key"], field["kind"], field["choices"]
        if number == 2 and key == "mrn" and raw.get("setting") not in (0, 1):
            continue
        if number == 2 and (key == "employee_number" or (key=="employee_department" and raw.get("setting")!=2)):
            continue
        if number == 7 and key == "harm":
            continue
        if number == 7 and key == "injury_types" and raw.get("injury") != 0:
            continue
        if key == "med_code" and not (
            raw.get("medication") is True if number == 7 else 6 in result.get("category", [])
        ):
            continue
        if number == 11 and key not in ("register","reply"):
            continue
        value = raw.get(key)
        if kind == "check":
            result[key] = value is True
        elif value in (None, "", []):
            if field["required"]:
                raise Invalid("required")
        elif kind in ("select", "multi"):
            values = value if kind == "multi" else [value]
            department_field = number == 1 and key in ("reporting", "responding", "involved")
            allowed = departments if department_field and departments is not None else APPROVED_DEPARTMENTS if department_field else range(len(options))
            if not isinstance(values, list) or any(type(x) is not int or x not in allowed for x in values):
                raise Invalid("invalid")
            if number == 9 and len(values) > 3:
                raise Invalid("factors")
            result[key] = list(dict.fromkeys(values)) if kind == "multi" else value
        else:
            if not isinstance(value, str) or not value.strip() or len(value) > (6000 if kind == "area" else 240):
                raise Invalid("invalid")
            if kind == "email" and not re.fullmatch(r"[^ @\s]+@[^ @\s]+\.[^ @\s]+", value):
                raise Invalid("invalid")
            if number == 5 and key == "mobile":
                validate_mobile(value)
            if kind == "digits" and not re.fullmatch(r"[0-9]{1,32}", value):
                raise Invalid("digits")
            if kind in ("date", "datetime-local"):
                pattern = r"\d{4}-\d{2}-\d{2}" + (r"T\d{2}:\d{2}" if kind != "date" else "")
                if not re.fullmatch(pattern, value):
                    raise Invalid("invalid")
                parsed = datetime.fromisoformat(value)
                if kind == "date" and parsed.date() > now().date():
                    raise Invalid("dates")
            result[key] = value.strip()
    return result


def closure(section,sections):
    if any(sections.get(k,{}).get("satisfied")==1 for k in ("14","15")) and not section.get("notes","").strip():
        raise Invalid("required")
    return {**section,"closed":0}


def score(sections):
    matrix = sections.get("12")
    if not matrix:
        return None
    return (matrix["impact"] + 1) * (matrix["likelihood"] + 1)


def timeline_date(value):
    date=datetime.fromisoformat(value)
    return date if date.tzinfo is not None else date.replace(tzinfo=LOCAL)


def deadlines(s, timeline):
    submitted = timeline_date(timeline["create"])
    result = {"receipt": timeline_date(timeline.get("resubmit",timeline["create"])) + timedelta(hours=24)}
    if "review" in timeline and (score(s) or 99) <= 6:
        result["response"] = timeline_date(timeline["review"]) + timedelta(days=10)
    if "respond" in timeline:
        due = timeline_date(timeline["respond"])
        for _ in range(2):
            due += timedelta(days=1)
            while due.weekday() in (4, 5):
                due += timedelta(days=1)
        result["feedback"] = due
    out = {}
    for key, due in result.items():
        action = {"receipt":"receive", "response":"respond", "feedback":"release" if "release" in timeline else os.getenv("OVR_FEEDBACK_EVENT","feedback_sent")}[key]
        if action in timeline:
            state = "met" if timeline_date(timeline[action]) <= due else "late"
        else:
            state = "overdue" if now() > due else "pending"
        out[key] = {"due":due.isoformat(), "state":state}
    return out


def access(row, s, account, token, role, department, verified=False):
    if role == "admin":
        return "admin"
    if verified or matches_tracking_key(row["token"], token):
        return "owner"
    if account and row["owner"] == account:
        return "owner"
    if role == "risk":
        return role
    if role == "manager" and department == s["1"]["reporting"] and row["stage"] not in ("intake","returned"):
        return role
    if role == "manager" and department == s["1"]["responding"] and row["stage"] in ("response","release","feedback","closed"):
        return "responding"
    return None


def actions_for(row, s, role, timeline):
    if role == "admin": return []
    if row["stage"]=="returned": return ["resubmit"] if role=="owner" else []
    if timeline.get("workflow") == 2:
        stage = row["stage"]
        available = []
        for action, (required_stage, actor, fields, _) in CURRENT_ACTIONS.items():
            feedback = action in ("reporter-feedback", "manager-feedback")
            if required_stage != stage and not (feedback and stage == "closed" and "13" in s):
                continue
            same_department = s["1"]["responding"] == s["1"]["reporting"]
            if actor != role and not (action == "respond" and role == "manager" and same_department):
                continue
            if feedback and str(fields[0]) in s:
                continue
            if action == "close" and not all(key in s for key in ("14", "15")):
                continue
            available.append(action)
        if role == "risk" and stage == "intake":
            available.append("return")
        return available
    allowed = [action for action, (stage, actor, fields, _) in ACTIONS.items()
               if stage == row["stage"] and (actor == role or (action == "respond" and role == "manager"
                    and s["1"]["responding"] == s["1"]["reporting"]))
               and (action not in ("reporter-feedback", "manager-feedback") or s.get(str(fields[0]), {}).get("shared") != 0)
               and (action != "close" or all(s.get(k, {}).get("shared") == 0 for k in ("14","15")))
               and (action != "review" or "receive" in timeline)]
    if role == "risk" and "receive" not in timeline and row["stage"] != "closed":
        allowed.insert(0, "receive")
    if role == "risk" and row["stage"] == "assessment" and "assess" not in timeline:
        allowed.append("return")
    return allowed


def view(row, s, role, timeline):
    permitted = {
        "admin": range(1,17),
        "risk": range(1,17),

        "manager": (1,2,3,4,6,7,8,9,10,11,12,13,15),
        "responding": (1,3,10,13),
        "owner": (*range(1,5),6,14,16,*( (13,) if row["stage"] in ("feedback", "closed") else () )),
    }[role]
    visible = {str(n): s[str(n)] for n in permitted if str(n) in s}
    if row["token"] and "5" in visible:
        visible["5"] = {"anonymous":True}
    if role not in ("admin","risk") and "14" in visible:
        visible["14"] = {k:v for k,v in visible["14"].items() if k in ("shared","satisfied","comments")}
    if role not in ("admin","risk") and "11" in visible:
        visible["11"] = {k:v for k,v in visible["11"].items() if k != "reply"}
    if role == "owner" and row["stage"] in ("feedback", "closed") and s.get("11", {}).get("reply"):
        visible["11"] = {"reply":s["11"]["reply"]}
    if role in ("admin","risk","manager") and ("11" in visible or (role=="risk" and row["stage"]=="review")):
        unit=dict(visible.get("11",{}))
        for key in ("received_24h","received_10d","sent_2d"):
            unit.pop(key,None)
        checks=deadlines(s,timeline)
        for event,key in (("receipt","received_24h"),("response","received_10d"),("feedback","sent_2d")):
            status=checks.get(event,{}).get("state")
            if status in ("met","late","overdue"):
                unit[key]=0 if status=="met" else 1
        if timeline.get("workflow")==2:
            # Submission and delivery to the risk inbox commit together. Human acknowledgement has its own SLA.
            submitted=timeline_date(timeline.get("resubmit",timeline["create"]))
            delivered=timeline_date(timeline.get("risk_inbox_at",submitted.isoformat()))
            unit["received_24h"]=0 if delivered<=submitted+timedelta(hours=24) else 1
        if (score(s) or 0)>6:
            unit["received_10d"]=2
        unit["closed"]=0 if row["stage"]=="closed" else 1
        visible["11"]=unit
    if role == "owner" and "13" in visible:
        visible["13"] = {k:v for k,v in visible["13"].items() if k in ("immediate","planned")}
    return dict(id=row["id"], stage=row["stage"], sections=visible,
                created=timeline["create"], closed_at=timeline.get("close") if row["stage"] == "closed" else None, workflow=timeline.get("workflow",1), role=role, actions=actions_for(row,s,role,timeline),
                score=score(s) if role in ("risk","manager","admin") else None,
                deadlines=deadlines(s,timeline) if row["stage"] != "returned" and role in ("risk","manager","admin") else {})


def mail_enabled():
    return all(os.environ.get(key) for key in ("OVR_SMTP_HOST", "OVR_MAIL_FROM", "OVR_PORTAL_URL")) and os.environ["OVR_PORTAL_URL"].startswith("https://")


def mail_recipients(db, row, sections, event):
    staff = db.execute(
        "SELECT d.account,d.username,d.email,c.role,c.department FROM staff_accounts d "
        "JOIN account_controls c ON c.account=d.account WHERE c.status='active'"
    ).fetchall()
    leads = {u.strip().lower() for u in os.getenv("OVR_RISK_LEAD_USERNAMES","").split(",") if u.strip()}
    risk_users = [person["username"] for person in staff if person["role"]=="risk"]
    if not leads and len(risk_users)==1:
        leads = set(risk_users)
    recipients = {}
    for person in staff:
        role, unit = person["role"], person["department"]
        owner = person["account"]==row["owner"] and not row["token"] and role=="reporter"
        head = role=="manager" and unit==sections["1"]["reporting"]
        responding = role=="manager" and unit==sections["1"]["responding"]
        lead = role=="risk" and person["username"].lower() in leads
        eligible = {"receipt":owner, "intake":role=="risk", "assessment":head,
                    "review":lead, "response":responding, "feedback":owner or head,
                    "ready":lead, "closed":owner or head or responding or lead, "returned":owner}
        if eligible.get(event) and isinstance(person["email"],str) and re.fullmatch(
                r"[A-Za-z0-9._+%-]+@(?:moh\.gov\.sa|hhc\.med\.sa)",person["email"],re.I):
            recipients[person["account"]] = person["email"]
    return recipients


def enqueue_mail(db, report, sections, event, at):
    if not mail_enabled():
        return
    row = db.execute("SELECT * FROM reports WHERE id=?", (report,)).fetchone()
    accounts = mail_recipients(db,row,sections,event)
    if event in ("review","ready") and not accounts:
        logging.warning("No active risk lead mail recipient; check OVR_RISK_LEAD_USERNAMES")
    db.executemany("INSERT OR IGNORE INTO mail_queue(report,stage,account,due,event_time) VALUES (?,?,?,?,?)",
                   [(report,event,account,time.time(),at) for account in accounts])


def deliver_mail(address, report, body):
    msg = EmailMessage()
    msg["From"] = os.environ["OVR_MAIL_FROM"]
    msg["To"] = address
    msg["Subject"] = "OVR | "+report+" | تحديث البلاغ"
    msg.set_content(body)
    port = int(os.environ.get("OVR_SMTP_PORT","587"))
    context = ssl.create_default_context()
    host = os.environ["OVR_SMTP_HOST"]
    client = smtplib.SMTP_SSL(host,port,timeout=15,context=context) if port == 465 else smtplib.SMTP(host,port,timeout=15)
    with client:
        if port != 465:
            client.starttls(context=context)
        if os.environ.get("OVR_SMTP_USER"):
            client.login(os.environ["OVR_SMTP_USER"],os.environ["OVR_SMTP_PASSWORD"])
        client.send_message(msg)


def process_mail():
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        exhausted = db.execute("UPDATE mail_queue SET failed=1 WHERE failed=0 AND attempts>=8 AND due<=? RETURNING account", (time.time(),)).fetchall()
        for item in exhausted:
            ledger.append(db,"worker","service","mail.failed",item[0])
        job = db.execute("SELECT rowid,* FROM mail_queue WHERE due<=? AND failed=0 AND attempts<8 ORDER BY due LIMIT 1",(time.time(),)).fetchone()
        if not job:
            return False
        row = db.execute("SELECT * FROM reports WHERE id=?", (job["report"],)).fetchone()
        address = None
        event = job["stage"]
        if row and (job["event_time"] or row["stage"]==event):
            sections = json.loads(row["sections"])
            address = mail_recipients(db,row,sections,event).get(job["account"])
            if address:
                timeline = json.loads(row["timeline"])
                old_action = {"assessment":"route","response":"review","feedback":"respond","returned":"return"}.get(event,event)
                at = timeline_date(job["event_time"] or timeline.get(old_action) or timeline["create"]).astimezone(LOCAL)
                dept = db.execute("SELECT ar,en FROM departments WHERE id=?",(sections["1"]["reporting"],)).fetchone()
                body = notifications.content(event,job["report"],tuple(dept) if dept else ("غير محدد","Unspecified"),at,os.environ["OVR_PORTAL_URL"])
        db.execute("UPDATE mail_queue SET due=?,attempts=attempts+1 WHERE rowid=?",
                   (time.time()+min(3600,120*2**min(job["attempts"],5)),job["rowid"]))
    if address:
        deliver_mail(address,job["report"],body)
    with closing(connect()) as db, db:
        if address and job["stage"]=="feedback":
            recipient_role,_,unit,_=account_control(db,job["account"],None)
            reporting=json.loads(row["sections"])["1"]["reporting"]
            delivered=job["account"]==row["owner"] or (recipient_role=="manager" and unit==reporting)
        else:
            delivered=False
        if delivered:
            db.execute("UPDATE reports SET timeline=json_set(timeline,'$.feedback_sent',?) WHERE id=? AND json_extract(timeline,'$.feedback_sent') IS NULL",(now().isoformat(),job["report"]))
        db.execute("DELETE FROM mail_queue WHERE rowid=? AND attempts=?",(job["rowid"],job["attempts"]+1))
    return True


def mail_worker():
    while True:
        try:
            if process_mail():
                continue
        except Exception as error:
            print("Notification delivery pending:",type(error).__name__,flush=True)
        time.sleep(10)


def maintenance():
    while True:
        try:
            with closing(connect()) as db,db:
                cutoff=time.time()-max(1,int(os.getenv("OVR_IDLE_MINUTES","30")))*60
                db.execute("DELETE FROM sessions WHERE expires<=? OR last_seen<?",(now().isoformat(),cutoff))
                db.execute("DELETE FROM auth_limits WHERE until_at<?",(time.time()-900,))
                db.execute("DELETE FROM rate_limits WHERE expires<=?",(time.time(),))
        except sqlite3.Error:
            logging.exception("Scheduled database maintenance failed")
        time.sleep(60)


class LoginThrottled(limits.Throttled):
    pass


def require_login_password(db,scope,password,stored):
    current = time.time()
    limit = db.execute("SELECT failures,until_at FROM auth_limits WHERE scope=?", (scope,)).fetchone()
    active = limit and limit["until_at"] > current
    if active:
        logging.warning("Authentication temporarily delayed scope=%s",scope)
        raise LoginThrottled()
    if not isinstance(password,str) or len(password)>128 or not PASSWORD_PROVIDER.verify(password,stored):
        failures=min(9,limit["failures"]+1) if limit and limit["until_at"]+900>current else 1
        db.execute("INSERT OR REPLACE INTO auth_limits VALUES (?,?,?)",
                   (scope,failures,current+min(300,2**(failures-1))))
        db.commit()
        raise Invalid("credentials")
    db.execute("DELETE FROM auth_limits WHERE scope=?",(scope,))


class Handler(BaseHTTPRequestHandler):
    def handle_one_request(self):
        # Bound total header time even when bytes arrive before each socket timeout.
        timer=threading.Timer(12,self.expire_headers)
        timer.daemon=True
        self.header_timer=timer
        timer.start()
        try:
            super().handle_one_request()
        finally:
            timer.cancel()

    def expire_headers(self):
        import socket
        try: self.connection.shutdown(socket.SHUT_RD)
        except OSError: return

    def parse_request(self):
        try: return super().parse_request()
        finally: self.header_timer.cancel()

    def log_message(self, *args):
        return

    def send(self, data, code=200, content="application/json; charset=utf-8", cookie=None,etag=None):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control","public, max-age=0, must-revalidate" if etag else "no-store")
        if etag: self.send_header("ETag",etag)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        self.send_header("Cross-Origin-Opener-Policy","same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        if os.environ.get("OVR_PUBLIC") == "1":
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path=urlsplit(self.path)
        self.query=parse_qs(path.query)
        self.path=path.path
        if self.path=="/favicon.ico": return self.send(b"",204,"image/x-icon")
        if self.path == "/healthz":
            return self.send({"status":"ok"})
        if self.path in STATIC:
            file, content = STATIC[self.path]
            data=(ROOT/file).read_bytes()
            etag='"'+hashlib.sha256(data).hexdigest()+'"'
            if self.headers.get("If-None-Match")==etag: return self.send(b"",304,content,etag=etag)
            return self.send(data,content=content,etag=etag)
        self.dispatch({})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length < 100000 or self.headers.get_content_type() != "application/json":
                raise Invalid("invalid")
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                raise Invalid("invalid")
            payload = json.loads(service.read_body(self,length))
            if not isinstance(payload, dict):
                raise Invalid("invalid")
        except TimeoutError:
            return self.send({"error":"timeout"},408)
        except ValueError:
            return self.send({"error":"invalid"}, 400)
        self.dispatch(payload)

    def dispatch(self, payload):
        try:
            with closing(connect()) as db, db:
                ip=limits.client_ip(self)
                path=self.path
                if self.command=="GET" and path.startswith("/api/work/"):
                    purpose=path.removeprefix("/api/work/")
                    if purpose not in ("register","create"): raise LookupError()
                    return self.send(limits.challenge(ip,purpose))
                if self.command=="POST":
                    if path in ("/api/login","/api/register") or (path=="/api/create" and isinstance(payload.get("5"),dict) and payload["5"].get("anonymous") is True):
                        purpose=path.split("/")[-1]
                        default={"login":60,"register":12,"create":20}[purpose]
                        threshold=max(1,int(os.getenv("OVR_LIMIT_"+purpose.upper(),str(default))))
                        limits.budget(db,purpose+"|"+ip,threshold)
                        if purpose!="login": limits.verify_work(db,ip,purpose,payload.get("proof"))
                session_id = re.search(r"(?:^|;\s*)ovr3=([a-f0-9]{64})(?:;|$)", self.headers.get("Cookie",""))
                cutoff=time.time()-max(1,int(os.getenv("OVR_IDLE_MINUTES","30")))*60
                self.tracking_snapshot=None
                self.tracking_valid=False
                if path in ("/api/report","/api/action") and isinstance(payload.get("token"),str) and isinstance(payload.get("id"),str):
                    if throttled_short(db,payload["id"],ip,payload["token"],time.time()): raise LookupError()
                    item=db.execute("SELECT token FROM reports WHERE id=?",(payload["id"],)).fetchone()
                    self.tracking_snapshot=item[0] if item else None
                    self.tracking_valid=matches_tracking_key(self.tracking_snapshot,payload["token"])
                self.password_change=prepare_change(db,path,payload,session_id,cutoff) if self.command=="POST" else None
                if self.command == "POST" and path not in ("/api/login","/api/register"):
                    db.execute("BEGIN IMMEDIATE")
                if self.command=="POST" and path not in ("/api/login","/api/register"):
                    db.execute("DELETE FROM sessions WHERE expires<=? OR last_seen<?",(now().isoformat(),cutoff))
                session = db.execute("SELECT account FROM sessions WHERE id=? AND expires>? AND last_seen>=?", (digest(session_id[1]),now().isoformat(),cutoff)).fetchone() if session_id else None
                account = session["account"] if session else None
                if session and self.headers.get("X-OVR-Passive")!="1" and path not in ("/api/login","/api/register"):
                    db.execute("UPDATE sessions SET last_seen=? WHERE id=?",(time.time(),digest(session_id[1])))
                if account and account!=ADMIN_ACCOUNT and not db.execute("SELECT 1 FROM staff_accounts d JOIN account_controls c ON c.account=d.account WHERE d.account=? AND d.account LIKE 'staff-%' AND c.status='active'",(account,)).fetchone():
                    account=None
                if not account and self.command=="GET" and self.path=="/api/state":
                    return self.send(dict(account=None,profile=None,reports=[],stats=None,pending_accounts=[]))
                if self.command == "POST" and self.path in ("/api/login","/api/logout","/api/register"):
                    account = None
                    if self.path != "/api/logout":
                        username,password=payload.get("username"),payload.get("password")
                        if not isinstance(username,str) or not re.fullmatch(USERNAME_PATTERN,username) or len(username)>64 or not isinstance(password,str) or len(password)>128:
                            raise Invalid("credentials")
                        username=username.lower()
                        saved=db.execute("SELECT * FROM staff_accounts WHERE username=?", (username,)).fetchone()
                        account=ADMIN_ACCOUNT if username==ADMIN_USERNAME else saved["account"] if saved else None
                        if self.path=="/api/register":
                            existing=bool(account)
                            domain = payload.get("domain")
                            if domain not in EMAIL_DOMAINS:
                                raise Invalid("email_domain")
                            password_policy(password,username,username+"@"+domain)
                            name, department = payload.get("name"), payload.get("department")
                            role = payload.get("role", "reporter")
                            if role not in ("reporter", "manager", "risk"):
                                raise Invalid("invalid")
                            if role == "risk":
                                department = None  # Assigned from the active directory inside the write transaction.
                            elif type(department) is not int or department not in active_departments(db):
                                raise Invalid("invalid")
                            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
                                raise Invalid("invalid")
                            account = "staff-" + secrets.token_hex(12)
                            stored = stored_password(password)
                            mobile, title = reporter_contact(payload)
                            db.execute("BEGIN IMMEDIATE")
                            if existing or db.execute("SELECT 1 FROM staff_accounts WHERE username=?",(username,)).fetchone(): return self.send({"pending":True})
                            if role=="risk":
                                department=quality_department(db)
                                if department is None: raise Invalid("quality_unavailable")
                            db.execute("INSERT INTO staff_accounts (username,account,display_name,department,email,password_hash,mobile,job_title,english_name,badge) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                       (username,account,name.strip(),department if department is not None else -1,username+"@"+domain,stored,mobile,title,optional_english_name(payload.get("english_name")),employee_badge(payload.get("badge",""))))
                            db.execute("INSERT INTO account_controls VALUES (?,?,?,?,?)", (account,role,"pending",department,None))
                            ledger.append(db,account,role,"registration.requested")
                            db.commit()
                            return self.send({"pending":True})

                        role,status,_,override=account_control(db,account,None)
                        stored=override or (os.environ.get("OVR_ADMIN_HASH") if account==ADMIN_ACCOUNT else saved["password_hash"] if saved else None)
                        require_login_password(db,"login:"+digest(username+"|"+ip),password,stored or DUMMY_HASH)
                        fresh=db.execute("SELECT password_hash FROM staff_accounts WHERE account=? AND username=?", (account,username)).fetchone()
                        role,status,_,latest=account_control(db,account,None)
                        latest=latest or (os.environ.get("OVR_ADMIN_HASH") if account==ADMIN_ACCOUNT else fresh[0] if fresh else None)
                        if not account or latest!=stored: raise Invalid("credentials")
                        if status!="active":
                            raise Invalid("account_pending" if status=="pending" else "account_disabled")
                    if self.path=="/api/login": ledger.append(db,account,role,"login.accepted")
                    if session:
                        db.execute("DELETE FROM sessions WHERE id=?", (digest(session_id[1]),))
                    value = secrets.token_hex(32) if account else ""
                    if account:
                        db.execute("INSERT INTO sessions VALUES (?,?,?,?)", (digest(value),account,(now()+timedelta(hours=8)).isoformat(),time.time()))
                    db.commit()
                    secure = "; Secure" if os.environ.get("OVR_PUBLIC") == "1" else ""
                    return self.send({"account":account}, cookie=f"ovr3={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={28800 if account else 0}{secure}")
                result = self.handle_api(db, payload, account)
                if self.path in ("/api/report","/api/action","/api/reporter-details","/api/owner-flags","/api/export-event","/api/profile/password") or self.path.startswith(("/api/admin/","/api/department/")):
                    target=payload.get("id") if self.path=="/api/admin/departments" or self.path in ("/api/report","/api/action","/api/reporter-details","/api/owner-flags") else payload.get("username")
                    ledger.append(db,account,getattr(self,"audit_role",account_control(db,account,None)[0]),self.path+(("/"+str(payload.get("action") or payload.get("operation") or self.command)) if self.path.startswith("/api/admin/") or self.path=="/api/action" else ""),str(target) if target is not None else "")
                db.commit()
                self.send(result)
        except limits.Throttled:
            self.log_auth_failure(payload,"login.throttled")
            self.send({"error":"too_many_requests"},429)
        except Invalid as exc:
            self.log_auth_failure(payload,"login.denied")
            self.send({"error":str(exc)}, 400)
        except (ValueError, TypeError):
            self.send({"error":"invalid"}, 400)
        except PermissionError:
            self.send({"error":"denied"}, 403)
        except LookupError:
            self.send({"error":"missing"}, 404)
        except sqlite3.OperationalError:
            logging.exception("Database unavailable")
            self.send({"error":"unavailable"},503)
        except Exception:
            logging.exception("Unexpected request failure")
            self.send({"error":"internal"},500)

    def log_auth_failure(self,payload,event):
        if self.path=="/api/login":
            with closing(connect()) as db, db:
                ledger.append(db,digest(str(payload.get("username","")).lower()),"unknown",event)

    def handle_api(self, db, payload, account):
        if not account:
            if self.command=="GET" and self.path=="/api/schema":
                pass
            elif self.command=="POST" and self.path=="/api/create":
                if not isinstance(payload.get("5"),dict) or payload["5"].get("anonymous") is not True:
                    raise PermissionError()
            elif self.command=="POST" and self.path in ("/api/report","/api/action"):
                if not isinstance(payload.get("token"),str) or not payload["token"].strip():
                    raise PermissionError()
                if self.path=="/api/action" and payload.get("action") not in ("reporter-feedback","resubmit"):
                    raise PermissionError()
            else:
                raise PermissionError()
        if self.path == "/api/schema":
            rows = db.execute("SELECT * FROM departments ORDER BY id").fetchall()
            choices = [[row["ar"],row["en"]] for row in rows]
            fields = [dict(f,choices=choices) if f["key"] in ("reporting","responding","involved") else f for f in SECTIONS[1]["fields"]]
            sections = {**SECTIONS,1:dict(SECTIONS[1],fields=fields)}
            active = [row["id"] for row in sorted(rows,key=lambda row:row["position"]) if row["active"]]
            contact = os.getenv("OVR_QUALITY_CONTACT_EMAIL","").strip()
            contact = contact if re.fullmatch(r"[A-Za-z0-9._+%-]+@(?:moh\.gov\.sa|hhc\.med\.sa)",contact,re.I) else None
            return dict(contact_email=contact,quality_department=quality_department(db),workflow_labels=notifications.STAGES,sections=sections,email_domains=EMAIL_DOMAINS,departments=active)
        registered = db.execute("SELECT * FROM staff_accounts WHERE account=?", (account,)).fetchone() if account and account!=ADMIN_ACCOUNT else None
        department = registered["department"] if registered else ROLES.get(account)
        account_role,_,department,account_password=account_control(db,account,department)
        if self.path=="/api/security/audit" and self.command=="GET":
            if account not in os.getenv("OVR_AUDIT_READERS","").split(","):
                raise PermissionError()
            after=int(self.query.get("after",["0"])[0])
            events=[dict(r) for r in db.execute("SELECT * FROM security_events WHERE id>? ORDER BY id LIMIT 200",(after,))]
            if after==0: ledger.append(db,account,account_role,"audit.export")
            return dict(events=events)
        if account_role=="admin" and self.path in ("/api/action","/api/create","/api/reporter-details","/api/owner-flags"):
            raise PermissionError()
        needs_setup = account == ADMIN_ACCOUNT and account_password is None
        if needs_setup and self.path not in ("/api/state", "/api/admin/password"):
            raise PermissionError()
        if self.path == "/api/admin/password" and self.command == "POST":
            if account_role != "admin":
                raise PermissionError()
            current, new = payload.get("current"), payload.get("password")
            _,_,_,override = account_control(db,account,department)
            stored = override or (os.environ.get("OVR_ADMIN_HASH") if account == ADMIN_ACCOUNT else registered["password_hash"] if registered else None)
            password_policy(new,ADMIN_USERNAME,None)
            if not self.password_change or not self.password_change.confirmed: raise Invalid("credentials")
            replacement=self.password_change.check(stored)
            db.execute("INSERT OR REPLACE INTO account_controls VALUES (?,?,?,?,?)",
                       (account,"admin","active",None,replacement))
            db.execute("DELETE FROM sessions WHERE account=?", (account,))
            db.execute("INSERT INTO account_audit (actor,target,role,status,department,password_reset,at) VALUES (?,?,?,?,?,?,?)",
                       (account,ADMIN_USERNAME if account == ADMIN_ACCOUNT else registered["username"] if registered else next(user for user,key in USERNAMES.items() if key == account),"admin","active",None,1,now().isoformat()))
            return dict(success=True)
        if self.path in ("/api/department/approve", "/api/department/reject") and self.command == "POST":
            if account_role not in ("admin", "manager") or (account_role == "manager" and department is None):
                raise PermissionError()
            username = payload.get("username")
            if not isinstance(username, str):
                raise Invalid("invalid")
            candidate = db.execute(
                "SELECT d.account,c.department,c.role FROM staff_accounts d JOIN account_controls c ON c.account=d.account "
                "WHERE d.username=? AND c.role IN ('reporter','manager','risk') AND c.status='pending'", (username,)
            ).fetchone()
            if not candidate or (account_role == "manager" and (candidate["role"] != "reporter" or candidate["department"] != department)):
                raise PermissionError()
            if self.path.endswith("/reject"):
                reason=payload.get("reason")
                if not isinstance(reason,str) or not 1<=len(reason.strip())<=2000: raise Invalid("required")
                staff=db.execute("SELECT username,display_name,english_name,mobile,email,job_title,badge FROM staff_accounts WHERE account=?",(candidate["account"],)).fetchone()
                details=dict(staff,names=display_names(staff),role=candidate["role"],department=candidate["department"])
                db.execute("INSERT INTO rejected_registrations(department,role,details,reason,at) VALUES (?,?,?,?,?)",
                           (candidate["department"],candidate["role"],json.dumps(details),reason.strip(),now().isoformat()))
            status = "active" if self.path.endswith("/approve") else "disabled"
            db.execute("UPDATE account_controls SET status=? WHERE account=?", (status,candidate["account"]))
            db.execute("INSERT INTO account_audit (actor,target,role,status,department,password_reset,at) VALUES (?,?,?,?,?,?,?)",
                       (account,username,candidate["role"],status,candidate["department"],0,now().isoformat()))
            return dict(success=True)
        if self.command=="GET" and self.path=="/api/rejected-registrations":
            if account_role not in ("admin","manager"): raise PermissionError()
            return [dict(json.loads(r["details"]),reason=r["reason"],at=r["at"]) for r in db.execute(
                "SELECT details,reason,at FROM rejected_registrations WHERE ?='admin' OR (role='reporter' AND department=?) ORDER BY id DESC",
                (account_role,department))]
        if self.path == "/api/admin/departments" and self.command == "POST":
            if account_role != "admin":
                raise PermissionError()
            return manage_departments(db,payload)
        if self.path == "/api/admin/accounts":
            if account_role != "admin":
                raise PermissionError()
            return manage_accounts(db,self.command,payload,account,now().isoformat(),getattr(self,"password_change",None))
        profile = None
        if account:
            username = registered["username"] if registered else next(user for user,key in USERNAMES.items() if key == account)
            names = display_names(registered) if registered else ACCOUNT_NAMES[account]
            profile = dict(username=username, names=names, role=account_role, needs_setup=needs_setup, department=department, email=registered["email"] if registered else None,
                           mobile=registered["mobile"] if registered else None,
                           title=registered["job_title"] if registered else None,badge=registered["badge"] if registered else None,
                           can_edit_contact=registered is not None)
        if self.command == "GET" and self.path == "/api/state":
            rows,cursor = listing.page(db,account_role,account,department,getattr(self,"query",{})) if account and not needs_setup else ([],None)
            reports = []
            for row in rows:
                timeline=json.loads(row["timeline"])
                sections={"1":{"reporting":row["reporting"],"responding":row["responding"]}}
                if row["impact"] is not None and row["likelihood"] is not None:
                    sections["12"]={"impact":row["impact"],"likelihood":row["likelihood"]}
                if row["has_plan"]: sections["13"]={}
                if row["has_reporter_feedback"]: sections["14"]={"shared":row["reporter_shared"]}
                if row["has_manager_feedback"]: sections["15"]={"shared":row["manager_shared"]}
                role=access(row,sections,account,None,account_role,department)
                if role:
                    can_assess=role in ("risk","manager","admin")
                    reports.append(dict(id=row["id"],stage=row["stage"],created=timeline["create"],closed_at=timeline.get("close"),
                        actions=actions_for(row,sections,role,timeline),score=score(sections) if can_assess else None,
                        deadlines=deadlines(sections,timeline) if can_assess and row["stage"] != "returned" else {},
                        reporting=row["reporting"],categories=json.loads(row["categories"] or "[]") if role=="admin" else [],
                        flagged=bool(row["flagged"]) if role=="risk" else False))
            stats = None
            if account_role == "admin":
                stats = dict(depts=Counter(r["reporting"] for r in reports),
                             categories=Counter(c for r in reports for c in r["categories"]))
            pending = []
            if account_role in ("manager","admin") and not needs_setup:
                pending = [dict(item,names=display_names(item)) for item in db.execute(
                    "SELECT d.username,d.display_name,d.english_name,d.email,d.mobile,d.job_title,c.department,c.role FROM staff_accounts d JOIN account_controls c ON c.account=d.account "
                    "WHERE c.role IN ('reporter','manager','risk') AND c.status='pending' AND (?='admin' OR (c.role='reporter' AND c.department=?)) ORDER BY d.display_name", (account_role,department)
                )]
            return dict(account=account,profile=profile,reports=reports,next_cursor=cursor,stats=stats,pending_accounts=pending)
        if self.command != "POST":
            raise LookupError()
        at = now().isoformat()
        if self.path == "/api/export-event":
            if account_role not in ("risk","admin"): raise PermissionError()
            return dict(ok=True)
        if self.path == "/api/profile/password":
            if not registered or account_role == "admin":
                raise PermissionError()
            current, new = payload.get("current"), payload.get("password")
            stored = account_password or registered["password_hash"]
            password_policy(new,registered["username"],registered["email"])
            if not self.password_change or not self.password_change.confirmed:
                raise Invalid("credentials")
            replacement=self.password_change.check(stored)
            db.execute("UPDATE staff_accounts SET password_hash=? WHERE account=?", (replacement,account))
            db.execute("UPDATE account_controls SET password_hash=NULL WHERE account=?", (account,))
            db.execute("DELETE FROM sessions WHERE account=?", (account,))
            return dict(success=True)
        if self.path == "/api/profile":
            if not registered:
                raise PermissionError()
            if set(payload) != {"mobile"}:
                raise Invalid("invalid")
            mobile, _ = reporter_contact(payload)
            db.execute("UPDATE staff_accounts SET mobile=? WHERE account=?", (mobile,account))
            return dict(success=True)
        if self.path == "/api/create":
            s = {}
            for n in (1,3,2,4,5,6):
                s[str(n)] = validate(n,payload,s,active_departments(db) if n==1 else None)
            anonymous = s["5"]["anonymous"]
            if not anonymous and (not account or account_role != "reporter" or s["1"]["reporting"] != department):
                raise PermissionError()
            first = s["1"]
            if first["discovery"] < first["date"] or datetime.fromisoformat(first["discovery"]).replace(tzinfo=LOCAL) > now():
                raise Invalid("dates")
            while True:
                number = db.execute(
                    "UPDATE report_sequence SET last_number = last_number + 1 WHERE singleton = 1 RETURNING last_number"
                ).fetchone()[0]
                identifier = f"OVR-{number:04d}"
                if not db.execute("SELECT 1 FROM reports WHERE id = ?", (identifier,)).fetchone():
                    break
            token = create_tracking_key() if anonymous else None
            db.execute("INSERT INTO reports VALUES (?,?,?,?,?,?)", (identifier,account if account and account_role == "reporter" else None,encode(token) if token else None,json.dumps(s),"intake",json.dumps({"create":at,"risk_inbox_at":at,"workflow":2})))
            db.execute("INSERT INTO audit (report,action,actor,at) VALUES (?,?,?,?)", (identifier,"create","anonymous" if anonymous else account,at))
            for event in ("receipt","intake"):
                enqueue_mail(db,identifier,s,event,at)
            return dict(id=identifier,token=token)
        if self.path not in ("/api/report","/api/action","/api/reporter-details","/api/owner-flags"):
            raise LookupError()
        identifier, token = payload.get("id"), payload.get("token")
        if not isinstance(identifier,str) or (token is not None and not isinstance(token,str)):
            raise Invalid("invalid")
        row = db.execute("SELECT * FROM reports WHERE id=?", (identifier,)).fetchone()
        if token:
            check_attempt(db,identifier,limits.client_ip(self),token,row,time.time(),bool(row and self.tracking_snapshot==row["token"] and self.tracking_valid))
        if not row:
            raise LookupError()
        s, timeline = json.loads(row["sections"]), json.loads(row["timeline"])
        role = access(row,s,account,None,account_role,department,verified=bool(token))
        if not role:
            raise LookupError()
        self.audit_role=role
        if self.path == "/api/owner-flags":
            if role != "risk" or not row["owner"]:
                raise PermissionError()
            owner = row["owner"]
            flags = [dict(item) for item in db.execute(
                "SELECT report,kind,reason FROM report_flags WHERE flagged_owner=? ORDER BY rowid DESC", (owner,)
            )]
            if not flags:
                return dict(flags=[],names=[],username="")
            employee = db.execute("SELECT display_name,english_name,username FROM staff_accounts WHERE account=?", (owner,)).fetchone()
            names = display_names(employee) if employee else ACCOUNT_NAMES.get(owner, ["",""])
            username = employee["username"] if employee else next((name for name,key in USERNAMES.items() if key==owner),"")
            return dict(flags=flags,names=names,username=username)
        if self.path == "/api/reporter-details":
            if role != "risk" or not row["token"]:
                raise PermissionError()
            return s["5"]
        if self.path == "/api/report":
            if (role=="owner" or (role=="manager" and department==s["1"]["reporting"])) and row["stage"] in ("feedback","closed") and "feedback_sent" not in timeline:
                timeline["feedback_sent"]=timeline.get("reporter-feedback",at)
                db.execute("UPDATE reports SET timeline=? WHERE id=?",(json.dumps(timeline),identifier))
            result = view(row,s,role,timeline)
            if row["stage"]=="returned" and account and account==row["owner"]:
                result["sections"]["5"]=s["5"]
            if account is None or (token and account!=row["owner"] and role=="owner"):
                result["sections"] = {n:unit for n,unit in result["sections"].items() if n in ("11","13","14","16")}
            if role in ("admin","risk"):
                flag = db.execute("SELECT kind,reason,original,flagged_owner IS NOT NULL AS mark_owner FROM report_flags WHERE report=?", (identifier,)).fetchone()
                result["flag"] = dict(flag) if flag else None
            if role == "risk":
                result["can_flag_owner"] = bool(row["owner"])
                result["owner_flag_count"] = db.execute("SELECT COUNT(*) FROM report_flags WHERE flagged_owner=?", (row["owner"],)).fetchone()[0]
            return result
        action = payload.get("action")
        if action == "clear-owner-flag":
            if role != "risk" or not row["owner"]:
                raise PermissionError()
            flagged_report = payload.get("report")
            if not isinstance(flagged_report,str):
                raise Invalid("invalid")
            changed = db.execute("UPDATE report_flags SET flagged_owner=NULL WHERE report=? AND flagged_owner=?",
                                 (flagged_report,row["owner"])).rowcount
            if changed:
                db.execute("INSERT INTO audit (report,action,actor,at) VALUES (?,?,?,?)",(flagged_report,action,account,at))
            return dict(ok=True)
        if action in ("flag", "unflag"):
            if role != "risk":
                raise PermissionError()
            if action == "unflag":
                db.execute("DELETE FROM report_flags WHERE report=?", (identifier,))
            else:
                kind, reason = payload.get("kind"), payload.get("reason")
                if kind not in ("duplicate","suspected_misuse") or not isinstance(reason,str) or not 1 <= len(reason.strip()) <= 500:
                    raise Invalid("invalid")
                original = None
                if kind == "duplicate":
                    original = payload.get("original")
                    if not isinstance(original,str) or original == identifier or not db.execute("SELECT 1 FROM reports WHERE id=?", (original,)).fetchone():
                        raise Invalid("invalid")
                owner = row["owner"] if payload.get("mark_owner") is True else None
                db.execute("INSERT OR REPLACE INTO report_flags VALUES (?,?,?,?,?)",(identifier,kind,reason.strip(),original,owner))
            db.execute("INSERT INTO audit (report,action,actor,at) VALUES (?,?,?,?)",(identifier,action,account,at))
            return dict(ok=True)
        if action not in actions_for(row,s,role,timeline):
            raise PermissionError()
        stage = row["stage"]
        if action == "return":
            s["16"] = validate(16,payload,s)
            stage = "returned"
        elif action=="resubmit":
            # The tracking key holder may submit corrections without reading the original clinical record.
            for n in (1,3,2,4,6):
                if str(n) in payload:
                    s[str(n)]=validate(n,payload,s,active_departments(db) if n==1 else None)
            if "5" in payload:
                if not account or account!=row["owner"]: raise PermissionError()
                s["5"]=validate(5,{"5":{**payload["5"],"anonymous":bool(row["token"])}},s)
            if s["3"]["type"] not in (0,1): s["2"]={}
            first=s["1"]
            if first["discovery"]<first["date"] or datetime.fromisoformat(first["discovery"]).replace(tzinfo=LOCAL)>now():
                raise Invalid("dates")
            if not row["token"] and first["reporting"]!=department: raise PermissionError()
            if not any(str(n) in payload for n in (1,3,2,4,6)): raise Invalid("required")
            stage="intake" if timeline.get("workflow")==2 else "assessment"
            timeline.pop("receive",None)
            if stage=="intake": timeline["risk_inbox_at"]=at
            db.execute("DELETE FROM mail_queue WHERE report=? AND stage IN ('returned','intake','assessment')",(identifier,))
        elif action != "receive":
            transitions = CURRENT_ACTIONS if timeline.get("workflow") == 2 else ACTIONS
            _, _, fields, stage = transitions[action]
            for n in fields:
                if action == "review" and n == 12 and "12" in s and payload.get("edit_matrix") is not True:
                    continue
                if action=="close" and n==11:
                    updates=payload.get("11")
                    if not isinstance(updates,dict): raise Invalid("required")
                    if any(s.get(k,{}).get("satisfied")==1 for k in ("14","15")) and not updates.get("notes"):
                        raise Invalid("required")
                    notes=updates.get("notes","")
                    if not isinstance(notes,str) or len(notes)>6000: raise Invalid("invalid")
                    previous=s.get("11",{}).copy()
                    if previous.get("notes"): previous["review_notes"]=previous["notes"]
                    section=closure({**previous,"notes":notes.strip()},s)
                else:
                    if n in (8,13,15) and registered:
                        submitted=payload.get(str(n))
                        if not isinstance(submitted,dict): raise Invalid("required")
                        signed={**submitted,"name":registered["display_name"],"signature":registered["display_name"],"date":at[:10]}
                        if not registered["badge"]: raise Invalid("signature_badge_missing")
                        signed["badge"]=registered["badge"]
                        if registered["job_title"]: signed["title"]=registered["job_title"]
                        payload[str(n)]=signed
                    section=validate(n,payload,s)
                if n == 11:
                    section["closed"] = 0 if action == "close" else 1
                s[str(n)] = section
            if action == "close":
                s.setdefault("11", {})["closed"] = 0
            if action in ("reporter-feedback","manager-feedback"):
                stage = row["stage"]
        if action == "route":
            timeline["receive"] = at
        if action=="respond" and stage=="feedback":
            timeline.setdefault("feedback_sent",at)
        timeline[action] = at
        db.execute("UPDATE reports SET sections=?, stage=?, timeline=? WHERE id=?", (json.dumps(s),stage,json.dumps(timeline),identifier))
        db.execute("INSERT INTO audit (report,action,actor,at) VALUES (?,?,?,?)", (identifier, action, "anonymous" if role=="owner" and row["token"] else account, at))
        if stage != row["stage"]:
            enqueue_mail(db,identifier,s,stage,at)
        elif stage=="feedback" and action in ("reporter-feedback","manager-feedback") and "close" in actions_for(row,s,"risk",timeline):
            enqueue_mail(db,identifier,s,"ready",at)
        return dict(ok=True)


if __name__ == "__main__":
    os.umask(0o077)
    init()
    threading.Thread(target=maintenance,daemon=True).start()
    if mail_enabled():
        threading.Thread(target=mail_worker,daemon=True).start()
    port = int(os.environ.get("PORT", os.environ.get("OVR_PORT", "8765")))
    print(f"OVR: http://127.0.0.1:{port}", flush=True)
    service.Server((os.environ.get("OVR_HOST","127.0.0.1"),port),Handler).serve_forever()
