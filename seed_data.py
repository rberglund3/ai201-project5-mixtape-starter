"""
seed_data.py — Mixtape

Populates the database with realistic test data.
Run with: python seed_data.py
"""

from datetime import datetime, timedelta, timezone
from app import create_app, db
from models import User, Song, Tag, Playlist, ListeningEvent, Rating, Notification, song_tags, playlist_entries, friendships


def seed():
    app = create_app()
    with app.app_context():
        db.drop_all()
        db.create_all()

        now = datetime.now(timezone.utc)

        users = [
            User(username="nova",    email="nova@mixtape.app",    listening_streak=7),
            User(username="darius",  email="darius@mixtape.app",  listening_streak=3),
            User(username="simone",  email="simone@mixtape.app",  listening_streak=0),
            User(username="kenji",   email="kenji@mixtape.app",   listening_streak=12),
            User(username="aaliya",  email="aaliya@mixtape.app",  listening_streak=1),
        ]
        db.session.add_all(users)
        db.session.flush()

        def add_friendship(u1, u2):
            db.session.execute(friendships.insert().values(user_id=u1.id, friend_id=u2.id))
            db.session.execute(friendships.insert().values(user_id=u2.id, friend_id=u1.id))

        add_friendship(users[0], users[1])
        add_friendship(users[0], users[2])
        add_friendship(users[0], users[3])
        add_friendship(users[1], users[2])
        add_friendship(users[3], users[4])

        tag_names = ["rap", "hip-hop", "boom bap", "r&b", "indie", "lo-fi",
                     "jazz", "soul", "electronic", "afrobeats"]
        tags = {name: Tag(name=name) for name in tag_names}
        db.session.add_all(tags.values())
        db.session.flush()

        song_data_no_tags = [
            ("Midnight Drive",    "The Wanderers",    "indie rock"),
            ("Still Waters",      "Elara Moon",       "ambient"),
            ("First Light",       "Coastal Highway",  "indie"),
        ]
        song_data_one_tag = [
            ("Block Party",        "Street Collective", "hip-hop",  ["hip-hop"]),
            ("Late Night Session", "Nova Blix",         "lo-fi",    ["lo-fi"]),
            ("Golden Hour",        "Solange K",         "r&b",      ["r&b"]),
            ("Free Throws",        "Hoop Dreams",       "rap",      ["rap"]),
            ("Soft Landing",       "Elara Moon",        "indie",    ["indie"]),
        ]
        song_data_multi_tags = [
            ("Crown Heights Anthem", "Borough Kings",     "rap",        ["rap", "hip-hop", "boom bap"]),
            ("Harlem Renaissance",   "Uptown Collective", "hip-hop",    ["rap", "hip-hop", "soul"]),
            ("After Hours",          "Night City",        "r&b",        ["r&b", "soul", "jazz"]),
            ("Lagos to London",      "Afrowave",          "afrobeats",  ["afrobeats", "electronic", "r&b"]),
            ("Frequencies",          "Static Era",        "electronic", ["electronic", "lo-fi", "indie"]),
        ]

        all_songs = []

        for title, artist, genre in song_data_no_tags:
            s = Song(title=title, artist=artist, genre=genre, shared_by=users[0].id,
                     shared_at=now - timedelta(days=5))
            db.session.add(s)
            all_songs.append((s, []))

        for title, artist, genre, tag_list in song_data_one_tag:
            s = Song(title=title, artist=artist, genre=genre, shared_by=users[1].id,
                     shared_at=now - timedelta(days=3))
            db.session.add(s)
            all_songs.append((s, tag_list))

        for title, artist, genre, tag_list in song_data_multi_tags:
            s = Song(title=title, artist=artist, genre=genre, shared_by=users[2].id,
                     shared_at=now - timedelta(days=1))
            db.session.add(s)
            all_songs.append((s, tag_list))

        db.session.flush()

        for song, tag_list in all_songs:
            for tag_name in tag_list:
                db.session.execute(song_tags.insert().values(song_id=song.id, tag_id=tags[tag_name].id))

        recent_songs = [s for s, _ in all_songs[:3]]
        for i, song in enumerate(recent_songs):
            event = ListeningEvent(
                user_id=users[i + 1].id,
                song_id=song.id,
                listened_at=now - timedelta(minutes=10 + i * 5),
            )
            db.session.add(event)

        for i in range(8):
            song = all_songs[i % len(all_songs)][0]
            user = users[i % len(users)]
            event = ListeningEvent(
                user_id=user.id,
                song_id=song.id,
                listened_at=now - timedelta(hours=2 + i * 8),
            )
            db.session.add(event)

        users[0].last_listened_at = now - timedelta(hours=1)
        users[1].last_listened_at = now - timedelta(days=1)
        users[3].last_listened_at = now - timedelta(hours=3)

        playlists = [
            Playlist(name="Late Night Vibes", created_by=users[0].id),
            Playlist(name="Friday Energy",    created_by=users[1].id),
            Playlist(name="Study Mode",       created_by=users[3].id),
        ]
        db.session.add_all(playlists)
        db.session.flush()

        playlist_song_sets = [
            [s for s, _ in all_songs[:7]],
            [s for s, _ in all_songs[3:10]],
            [s for s, _ in all_songs[5:12]],
        ]

        for playlist, song_set in zip(playlists, playlist_song_sets):
            for i, song in enumerate(song_set):
                db.session.execute(playlist_entries.insert().values(
                    playlist_id=playlist.id, song_id=song.id, position=i + 1,
                    added_by=playlist.created_by, added_at=now - timedelta(days=2),
                ))

        existing_song = all_songs[0][0]
        adder = users[1]
        playlist = playlists[0]
        notification = Notification(
            user_id=users[0].id,
            notification_type="song_added_to_playlist",
            body=f"{adder.username} added your song '{existing_song.title}' to the playlist '{playlist.name}'.",
        )
        db.session.add(notification)
        db.session.commit()

        print("Seed data created successfully.")
        print(f"  Users: {len(users)}")
        print(f"  Songs: {len(all_songs)}")
        print(f"  Playlists: {len(playlists)}")
        print(f"  Tags: {len(tags)}")


if __name__ == "__main__":
    seed()
