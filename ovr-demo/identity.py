import hashlib
import json
import secrets
import time
from typing import Protocol
import pyotp

class IdentityProvider(Protocol):
    def verify(self,password:str,stored:str)->bool: ...

COMMON=set("12345678 123456789 1234567890 11111111 00000000 password password1 password123 qwerty123 qwertyui letmein123 welcome123 administrator iloveyou".split())
DDL="""
CREATE TABLE IF NOT EXISTS factors(account TEXT PRIMARY KEY,secret TEXT,enabled INTEGER,last_step INTEGER,recovery TEXT);
CREATE TABLE IF NOT EXISTS email_checks(account TEXT PRIMARY KEY,hash TEXT,expires REAL);
CREATE TABLE IF NOT EXISTS verification_mail(account TEXT PRIMARY KEY,email TEXT,code TEXT,attempts INTEGER,due REAL);
"""


def password_ok(value,user,email):
    return isinstance(value,str) and 8<=len(value)<=128 and value.casefold() not in COMMON|{(user or "").casefold(),(email or "").casefold()}


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue_email(db,account,email):
    code=secrets.token_urlsafe(18)
    db.execute("INSERT OR REPLACE INTO email_checks VALUES (?,?,?)",(account,fingerprint(code),time.time()+1800))
    db.execute("INSERT OR REPLACE INTO verification_mail(account,email,code,attempts,due) VALUES (?,?,?,0,0)",(account,email,code))


def verify_email(db,account,code):
    changed=db.execute("DELETE FROM email_checks WHERE account=? AND hash=? AND expires>=?",(account,fingerprint(code),time.time())).rowcount
    if changed: db.execute("DELETE FROM verification_mail WHERE account=?",(account,))
    return bool(changed)


def factor(db,account,role,code,enroll=False):
    row=db.execute("SELECT secret,enabled,last_step,recovery FROM factors WHERE account=?",(account,)).fetchone()
    if not row and role=="reporter" and not enroll: return {}
    if not row:
        secret=pyotp.random_base32()
        db.execute("INSERT INTO factors VALUES (?,?,0,-1,'[]')",(account,secret))
        row=(secret,0,-1,"[]")
    secret,enabled,last,recovery=row
    if not code:
        return {"factor_required":True,**({"setup_key":secret} if not enabled else {})}
    step=int(time.time())//30
    codes=json.loads(recovery)
    for counter in (step,step-1,step+1):
        if counter>last and secrets.compare_digest(pyotp.TOTP(secret).generate_otp(counter),code):
            result={}
            if not enabled:
                raw=[secrets.token_hex(8) for _ in range(8)]
                codes=[fingerprint(c) for c in raw];result["recovery_codes"]=raw
            db.execute("UPDATE factors SET enabled=1,last_step=?,recovery=? WHERE account=?",(counter,json.dumps(codes),account))
            return result
    if enabled and fingerprint(code) in codes:
        codes.remove(fingerprint(code))
        db.execute("UPDATE factors SET recovery=? WHERE account=?",(json.dumps(codes),account))
        return {}
    raise ValueError("factor")
