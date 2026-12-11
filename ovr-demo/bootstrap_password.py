"""Print a bootstrap hash for direct capture by the deployment secret manager."""
from getpass import getpass
import app

if __name__=="__main__":
    pw=getpass("Temporary administrator password: ")
    if not app.identity.password_ok(pw,app.ADMIN_USERNAME,None):
        raise SystemExit("Choose a permitted password of 8 to 128 characters")
    if getpass("Confirm temporary password: ")!=pw:
        raise SystemExit("Confirmation does not match")
    print(app.stored_password(pw))
