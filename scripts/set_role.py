"""Give a real signed-in user a role (counsellor or hr). Demo buttons do this automatically when DEMO_MODE=true.
Usage: server/.venv/bin/python scripts/set_role.py priya@mindsukh.in counsellor"""
import sys, pathlib
from dotenv import load_dotenv
load_dotenv(pathlib.Path(__file__).resolve().parent.parent / "server" / ".env")
import firebase_admin
from firebase_admin import auth
from google.cloud import firestore
import os
email, role = sys.argv[1], sys.argv[2]
assert role in ("employee", "counsellor", "hr"), "role must be employee, counsellor or hr"
firebase_admin.initialize_app(options={"projectId": os.environ["GOOGLE_CLOUD_PROJECT"]})
u = auth.get_user_by_email(email)  # the person must have signed in once
firestore.Client(project=os.environ["GOOGLE_CLOUD_PROJECT"]).document(f"users/{u.uid}").set({"role": role}, merge=True)
print(f"{email} is now {role}")
