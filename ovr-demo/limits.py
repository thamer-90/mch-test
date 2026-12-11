import hashlib
import hmac
import ipaddress
import logging
import os
import secrets
import time


class Throttled(Exception):
    pass


def client_ip(handler):
    address=handler.client_address[0]
    if os.getenv("OVR_TRUSTED_PROXY")=="1":
        candidate=handler.headers.get("X-Forwarded-For","").split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass
    return address


def budget(db,scope,limit,window=300):
    current=int(time.time())
    key=hashlib.sha256(scope.encode()).hexdigest()
    db.execute("DELETE FROM rate_limits WHERE expires<=?",(current,))
    row=db.execute("INSERT INTO rate_limits VALUES (?,1,?) ON CONFLICT(scope) DO UPDATE SET uses=uses+1 RETURNING uses",
                   (key,current+window)).fetchone()
    db.commit()
    if row[0]>limit:
        raise Throttled()


def difficulty():
    return max(0,min(5,int(os.getenv("OVR_POW_DIFFICULTY","0"))))


def challenge(ip,path):
    bits=difficulty()
    if not bits:
        return {"difficulty":0}
    body=f"{int(time.time())+300}.{secrets.token_hex(16)}.{bits}"
    signature=hmac.digest(os.environ["OVR_POW_SECRET"].encode(),f"{ip}|{path}|{body}".encode(),"sha256").hex()
    return {"challenge":body+"."+signature,"difficulty":bits}


def verify_work(db,ip,path,proof):
    if not difficulty():
        return
    try:
        token,nonce=proof["challenge"],str(proof["nonce"])
        exp,random,bits,mac=token.split(".")
        body=".".join((exp,random,bits))
        expected=hmac.digest(os.environ["OVR_POW_SECRET"].encode(),f"{ip}|{path}|{body}".encode(),"sha256").hex()
        if not (len(nonce)<=16 and int(exp)>=time.time() and int(bits)==difficulty()
                and hmac.compare_digest(mac,expected) and hashlib.sha256((token+":"+nonce).encode()).hexdigest().startswith("0"*difficulty())):
            raise ValueError()
    except (KeyError,TypeError,ValueError,AttributeError):
        raise Throttled()
    budget(db,"proof:"+token,1,310)
