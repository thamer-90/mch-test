"""Offline optional migration; leaves the user's tracking credential unchanged."""
import app
from tracking import wrap_digest

if __name__ == "__main__":
    with app.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute("SELECT id,token FROM reports WHERE length(token)=64"):
            db.execute("UPDATE reports SET token=? WHERE id=?",(wrap_digest(row["token"]),row["id"]))
