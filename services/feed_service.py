"""
services/feed_service.py — Mixtape

Handles the "Friends Listening Now" feed and activity feed logic.
"""

from datetime import datetime, timedelta, timezone
from sqlalchemy import desc
from app import db
from models import User, Song, ListeningEvent


RECENT_THRESHOLD = timedelta(minutes=30)


def get_friends_listening_now(user_id: str) -> list[dict]:
    user = db.session.get(User, user_id)
    if not user:
        raise ValueError(f"User {user_id} not found")
    cutoff = datetime.now(timezone.utc) - RECENT_THRESHOLD
    friend_ids = [f.id for f in user.friends]
    if not friend_ids:
        return []
    recent_events = (
        db.session.query(ListeningEvent)
        .filter(
            ListeningEvent.user_id.in_(friend_ids),
            ListeningEvent.listened_at >= cutoff,
        )
        .order_by(desc(ListeningEvent.listened_at))
        .all()
    )
    seen_friends = set()
    result = []
    for event in recent_events:
        if event.user_id not in seen_friends:
            seen_friends.add(event.user_id)
            friend = db.session.get(User, event.user_id)
            song = db.session.get(Song, event.song_id)
            result.append({
                "friend": friend.to_dict(),
                "song": song.to_dict(),
                "listened_at": event.listened_at.isoformat(),
            })
    return result


def get_activity_feed(user_id: str, limit: int = 20) -> list[dict]:
    user = db.session.get(User, user_id)
    if not user:
        raise ValueError(f"User {user_id} not found")
    friend_ids = [f.id for f in user.friends]
    if not friend_ids:
        return []
    events = (
        db.session.query(ListeningEvent)
        .filter(ListeningEvent.user_id.in_(friend_ids))
        .order_by(desc(ListeningEvent.listened_at))
        .limit(limit)
        .all()
    )
    result = []
    for event in events:
        friend = db.session.get(User, event.user_id)
        song = db.session.get(Song, event.song_id)
        result.append({
            "friend": friend.to_dict(),
            "song": song.to_dict(),
            "listened_at": event.listened_at.isoformat(),
        })
    return result
