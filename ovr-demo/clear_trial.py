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
        for table in ("sessions","mail_queue","verification_mail","tracking_attempts","report_flags","reports","staff_accounts","email_checks"):
            db.execute("DELETE FROM "+table)
        for table in ("account_controls","factors"):
            db.execute("DELETE FROM "+table+" WHERE account<>?",(app.ADMIN_ACCOUNT,))
        ledger.append(db,"operator","maintenance","trial.wipe")
