"""
Debug notification query — check what's actually in the notifications table.
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from app.database import SessionLocal
from app.models.notification import Notification
import sqlalchemy

db = SessionLocal()
try:
    total = db.query(Notification).count()
    print(f"Total notifications in DB: {total}")
    
    rows = db.query(Notification).order_by(Notification.created_at.desc()).limit(10).all()
    for n in rows:
        print(f"  [{n.notification_type}] '{n.title}' | worker={n.recipient_worker_id} | user={n.recipient_user_id} | read={n.is_read}")
    
    if total == 0:
        print("\nNO notifications in DB at all — dispatch() is not running create_notification()")
        print("Check the notifications router /api/v1/notifications/ vs what table is queried")
except Exception as e:
    print(f"DB error: {e}")
finally:
    db.close()
