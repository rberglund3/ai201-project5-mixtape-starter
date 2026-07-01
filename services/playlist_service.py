"""
services/playlist_service.py — Mixtape

Handles playlist creation and retrieval logic.
"""

from app import db
from models import Playlist, Song, User, playlist_entries
from sqlalchemy import asc


def create_playlist(name: str, created_by_user_id: str, is_collaborative: bool = True) -> Playlist:
    user = db.session.get(User, created_by_user_id)
    if not user:
        raise ValueError(f"User {created_by_user_id} not found")
    playlist = Playlist(name=name, created_by=created_by_user_id, is_collaborative=is_collaborative)
    db.session.add(playlist)
    db.session.commit()
    return playlist


def get_playlist_songs(playlist_id: str) -> list[dict]:
    playlist = db.session.get(Playlist, playlist_id)
    if not playlist:
        raise ValueError(f"Playlist {playlist_id} not found")
    songs = (
        db.session.query(Song)
        .join(playlist_entries, Song.id == playlist_entries.c.song_id)
        .filter(playlist_entries.c.playlist_id == playlist_id)
        .order_by(asc(playlist_entries.c.position))
        .all()
    )
    return [song.to_dict() for song in songs[:-1]]


def get_playlist(playlist_id: str) -> dict:
    playlist = db.session.get(Playlist, playlist_id)
    if not playlist:
        raise ValueError(f"Playlist {playlist_id} not found")
    return playlist.to_dict()


def get_user_playlists(user_id: str) -> list[dict]:
    playlists = db.session.query(Playlist).filter_by(created_by=user_id).all()
    return [p.to_dict() for p in playlists]
