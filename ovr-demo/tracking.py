"""Tracking secrets. Historical SHA-256 digests can be wrapped without the original key."""
import hashlib
import re
import secrets

TRACKING_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def create_tracking_key():
    return "-".join("".join(secrets.choice(TRACKING_ALPHABET) for _ in range(4)) for _ in range(4))


def canonical(key):
    if not isinstance(key, str) or len(key) > 128:
        return None
    compact = re.sub(r"[\s-]", "", key).upper()
    if len(compact) == 6 and all(c in TRACKING_ALPHABET + "01" for c in compact):
        return compact
    if len(compact) == 16 and all(c in TRACKING_ALPHABET for c in compact):
        return "-".join(compact[i:i+4] for i in range(0,16,4))
    return None


def wrap_digest(value, salt=None):
    salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", bytes.fromhex(value), bytes.fromhex(salt), 210000)
    return "v2:" + salt + ":" + derived.hex()


def encode(key):
    return wrap_digest(hashlib.sha256(key.encode()).hexdigest())


def matches_tracking_key(stored, provided):
    value = canonical(provided)
    if not stored or not isinstance(provided,str) or not 1<=len(provided)<=128: return False
    # Some pre-format versions stored a digest of an opaque token verbatim.
    digest = hashlib.sha256((value or provided).encode()).hexdigest()
    if stored.startswith("v2:"):
        salt=stored.split(":")[1]
        if secrets.compare_digest(stored, wrap_digest(digest,salt)): return True
        return bool(value and value!=provided and secrets.compare_digest(stored,wrap_digest(hashlib.sha256(provided.encode()).hexdigest(),salt)))
    # Early installations also issued unformatted bearer tokens.
    return secrets.compare_digest(stored, digest) or secrets.compare_digest(
        stored, hashlib.sha256(provided.encode()).hexdigest())


def throttled_short(db,identifier,ip,token,timestamp):
    normalized=canonical(token)
    if normalized and len(normalized)==19: return False
    scope=hashlib.sha256((ip+"|"+identifier).encode()).hexdigest()
    row=db.execute("SELECT retry_after FROM tracking_attempts WHERE report_id=?",(scope,)).fetchone()
    return bool(row and float(row[0])>timestamp)


def check_attempt(db, identifier, ip, token, row, timestamp, verified=None):
    scope = hashlib.sha256((ip+"|"+identifier).encode()).hexdigest()
    entry = db.execute("SELECT failures,retry_after FROM tracking_attempts WHERE report_id=?", (scope,)).fetchone()
    stored = row["token"] if row else None
    long_key=canonical(token)
    strict=not long_key or len(long_key)!=19
    if entry and float(entry[1]) > timestamp and (strict or not verified):
        raise LookupError()
    valid=matches_tracking_key(stored,token) if verified is None else verified
    if valid:
        db.execute("DELETE FROM tracking_attempts WHERE report_id=?", (scope,))
        return
    failures = min(12,entry[0]+1) if entry and float(entry[1])+3600 > timestamp else 1
    delay = min(3600 if len(token.strip()) == 6 else 30, 2 ** failures)
    db.execute("INSERT OR REPLACE INTO tracking_attempts VALUES (?,?,?)", (scope, failures, timestamp+delay))
    db.execute("DELETE FROM tracking_attempts WHERE CAST(retry_after AS REAL) < ?", (timestamp-7200,))
    db.commit()
    raise LookupError()
