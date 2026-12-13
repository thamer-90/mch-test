"""Set local review SMTP settings interactively in the existing protected keys volume."""
import getpass
import json
import os
import tempfile
from pathlib import Path

path=Path("/data/settings.json")
settings=json.loads(path.read_text())
host=input("Hospital SMTP host: ").strip()
port=input("SMTP port [587]: ").strip() or "587"
sender=input("Approved sender email address: ").strip()
user=input("SMTP username (Enter for an authorized relay without login): ").strip()
if not host or not port.isdecimal() or not 1<=int(port)<=65535 or "@" not in sender or any(c.isspace() for c in host+sender):
    raise SystemExit("Invalid host, port or sender.")
password=getpass.getpass("SMTP password: ") if user else ""
if user and not password:
    raise SystemExit("A password is required for SMTP login.")
url=input("Official HTTPS portal URL for report notifications: ").strip()
if not url.startswith("https://") or not url[8:]:
    raise SystemExit("An HTTPS portal URL is required.")
settings.update(OVR_PORTAL_URL=url,OVR_SMTP_HOST=host,OVR_SMTP_PORT=port,OVR_MAIL_FROM=sender,OVR_SMTP_USER=user,OVR_SMTP_PASSWORD=password)
leads=input("Risk lead username(s), comma-separated (Enter to keep current selection): ").strip()
if leads:
    settings["OVR_RISK_LEAD_USERNAMES"]=leads
with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,delete=False) as f:
    json.dump(settings,f)
    f.flush()
    os.fsync(f.fileno())
os.replace(f.name,path)
print("SMTP settings saved locally.")
