"""Offline disposal of test records. The immutable security journal is retained."""
import argparse
import app
import ledger

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--confirm-wipe",action="store_true",required=True)
    p.parse_args()
    with app.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM sessions")
        db.execute("DELETE FROM mail_queue")
        db.execute("DELETE FROM verification_mail")
        db.execute("DELETE FROM tracking_attempts")
        db.execute("DELETE FROM report_flags")
        db.execute("DELETE FROM reports")
        db.execute("DELETE FROM staff_accounts")
        db.execute("DELETE FROM email_checks")
        db.execute("DELETE FROM account_controls WHERE account<>?",(app.ADMIN_ACCOUNT,))
        db.execute("DELETE FROM factors WHERE account<>?",(app.ADMIN_ACCOUNT,))
        ledger.append(db,"operator","maintenance","trial.wipe")
