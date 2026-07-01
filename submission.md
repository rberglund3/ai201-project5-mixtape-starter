# Mixtape Bug Hunt — Submission

## AI Usage

I used Claude (claude-sonnet-4-6) extensively for this project. Here is an honest account of what I used it for and where I had to verify things myself:

**Codebase orientation:** I had Claude read each service file and explain its responsibilities, main functions, and return values. This was genuinely useful for getting a fast mental model — rather than reading five files sequentially, I could ask "what does this function return and what edge cases could break it?" and get a structured answer. I then read the files myself to verify the explanation was accurate.

**Narrowing bug investigation:** For each issue I first read the relevant service file myself and formed a hypothesis. I then asked Claude to confirm: "given that `outerjoin` expands rows per matched tag, what would happen to the result list without `.distinct()`?" — this pattern (read first, then use AI to verify reasoning) was more reliable than asking AI to find the bug cold.

**Specific lookups:** I asked Claude the exact difference between `datetime.weekday()` and `isoweekday()` once I had already narrowed Issue #1 to a day-of-week comparison. It correctly explained that `weekday()` returns 0=Monday…6=Sunday while `isoweekday()` returns 1=Monday…7=Sunday. I used this to confirm the bug, then re-read the original code to make sure my understanding was right before writing the fix.

**Where AI was less reliable:** Early on I asked Claude to "look at streak_service.py and find any bugs." It gave a plausible but wrong answer (suggesting the timezone handling was the problem) before I had pointed it at the `weekday() != 6` condition. Reading the code myself first and then asking targeted questions produced much better results.

---

## Codebase Map

### File Inventory

**`app.py`** — Flask application factory. Defines a `create_app()` function that configures SQLAlchemy, registers the four route blueprints (`songs`, `playlists`, `users`, `feed`), and calls `db.create_all()` on startup. Also exports the `db` object that all models and services import. Must be started with `FLASK_APP=app:create_app flask run` — running `python app.py` directly triggers a SQLAlchemy double-import error.

**`models.py`** — All SQLAlchemy model definitions: `User`, `Song`, `Tag`, `Playlist`, `Notification`, `ListeningEvent`, `Rating`, plus three association tables: `friendships` (User ↔ User, symmetric many-to-many), `song_tags` (Song ↔ Tag), and `playlist_entries` (Playlist ↔ Song with extra `position` and `added_by` columns). Every model has a `to_dict()` method used by routes to serialize responses.

**`routes/songs.py`** — Three endpoints: `GET /songs/search?q=`, `GET /songs/<id>`, `POST /songs/<id>/rate`, `POST /songs/<id>/listen`. Routes do only input validation and response formatting; all logic is delegated to service functions.

**`routes/playlists.py`** — Create playlist, get playlist metadata, get playlist songs, add a song to a playlist. The add-song route delegates to `notification_service.add_to_playlist` (not `playlist_service`) because adding a song also triggers a notification.

**`routes/users.py`** — Get user profile, get listening streak, get notifications, mark notification as read.

**`routes/feed.py`** — Two feed endpoints: `GET /feed/<user_id>/listening-now` (filtered by recency) and `GET /feed/<user_id>/activity` (unfiltered, last N events).

**`services/streak_service.py`** — `record_listening_event` creates a `ListeningEvent` row and calls `update_listening_streak`. `update_listening_streak` compares today's date to `last_listened_at`, increments the streak for consecutive days, and resets it for gaps.

**`services/feed_service.py`** — `get_friends_listening_now` queries `ListeningEvent` rows for the user's friends filtered by a recency cutoff, deduplicating to one entry per friend. `get_activity_feed` returns the last N events from all friends with no time filter.

**`services/search_service.py`** — `search_songs` queries `Song` with a case-insensitive `ilike` filter on title and artist, joining `song_tags` to make tag data available. `get_song` fetches a single song by ID.

**`services/notification_service.py`** — `create_notification` inserts a `Notification` row. `add_to_playlist` adds a song to a playlist and calls `create_notification` to tell the original sharer. `rate_song` saves a `Rating` (creating or updating). `get_notifications` and `mark_as_read` handle retrieval and status updates.

**`services/playlist_service.py`** — `create_playlist` inserts a `Playlist`. `get_playlist_songs` queries songs for a given playlist ordered by `playlist_entries.position`. `get_playlist` and `get_user_playlists` handle metadata retrieval.

**`seed_data.py`** — Drops and recreates the DB, then inserts 5 users, 10 tags, 16 songs (3 with no tags, 5 with one tag, 5 with 3+ tags), 3 playlists, listening events at various timestamps, and one existing notification.

**`tests/`** — Three test modules (one per affected service area) using pytest and an in-memory SQLite database via the `create_app` factory's `TESTING` config.

### Data Flow: User Rates a Song

1. Client sends `POST /songs/<song_id>/rate` with `{"user_id": "...", "score": 4}`.
2. `routes/songs.py` → `rate()` validates presence of `user_id` and `score`, then calls `notification_service.rate_song(user_id, song_id, score)`.
3. `notification_service.rate_song` validates the score range (1–5), fetches the `Song` and `User` objects, upserts a `Rating` row (creates if new, updates score if the user already rated this song), commits, then calls `create_notification` to tell the song's original sharer — unless the rater and sharer are the same person.
4. `create_notification` inserts a `Notification` row with `notification_type="song_rated"` and a human-readable body string, then commits.
5. The `Rating` instance is returned up the call chain; the route serializes it with `rating.to_dict()` and responds with HTTP 201.

### Architecture Pattern

Every route blueprint follows the same pattern: parse and validate the request, call one service function, serialize the result, return JSON. All business logic — streak math, deduplication, notification creation, query construction — lives in `services/`. Routes contain no SQL or model logic. This separation makes the bugs easy to isolate: if an endpoint misbehaves, the problem is in the service it calls.

---

## Bug Fixes

### Issue #1: My listening streak keeps resetting

**How I reproduced it:** Looked at `update_listening_streak` and traced through the conditional with `today = Sunday (weekday=6)` and `last_date = Saturday`. `days_since_last == 1` is True, but `today.weekday() != 6` is False (Sunday IS weekday 6), so the condition evaluates False and falls to the `else` branch, setting `listening_streak = 1`. I confirmed this mentally by substituting a Monday→Tuesday transition, which evaluates True and correctly increments.

**How I found the root cause:** Read `streak_service.py` top to bottom. The function is short — only the `update_listening_streak` conditional needed examination. The `today.weekday() != 6` guard stood out immediately as the only day-of-week check in a function that should be purely about counting calendar days elapsed.

**Root cause:** `datetime.weekday()` returns 6 for Sunday. The streak condition was `days_since_last == 1 and today.weekday() != 6`. On any Sunday where the user listened the previous day (Saturday), the second clause evaluated to False, making the whole condition False. Execution fell through to the `else` branch and reset the streak to 1, even though Saturday → Sunday is a valid consecutive-day pair.

**Fix and side-effect check:** Removed `and today.weekday() != 6` from the `elif`. The condition is now simply `elif days_since_last == 1:`, which correctly increments for all consecutive-day pairs. I checked the surrounding branches: `days_since_last == 0` (same day, no change) and the `else` (gap, reset) are both unaffected. The `test_streak_increments_on_sunday` test in `tests/test_streaks.py` directly covers this boundary.

---

### Issue #2: Friends Listening Now shows people from yesterday

**How I reproduced it:** In `feed_service.py`, `RECENT_THRESHOLD = timedelta(hours=24)` means anyone who listened in the past 24 hours appears as "listening now." A user who listened at 11pm last night would still appear at 10pm tonight — clearly "yesterday" from a user's perspective but within the 24-hour window.

**How I found the root cause:** The constant `RECENT_THRESHOLD` is defined at module level and used in exactly one place: `cutoff = datetime.now(timezone.utc) - RECENT_THRESHOLD`. The name of the feed ("Friends Listening Now") and the issue description both imply a short window — minutes, not hours. The 24-hour value was the only thing inconsistent with that expectation.

**Root cause:** `RECENT_THRESHOLD` was set to `timedelta(hours=24)`, making the "listening now" cutoff 24 hours ago. This is appropriate for a recent-activity feed but far too broad for a "listening now" feature. It included friends who listened up to a full day ago, making the feed misleading.

**Fix and side-effect check:** Changed `RECENT_THRESHOLD` to `timedelta(minutes=30)`. This is a named constant, so the change propagates to the single caller automatically. The `get_activity_feed` function does not use `RECENT_THRESHOLD` — it has no time filter — so it is completely unaffected. The seed data includes listening events at `now - timedelta(minutes=10)`, `now - timedelta(minutes=15)`, and `now - timedelta(minutes=20)` for three friends, which will all appear in the feed after the fix; the older events (2+ hours ago) will correctly be excluded.

---

### Issue #3: The same song keeps showing up twice in search results

**How I reproduced it:** Searched for "Crown Heights" (a song with 3 tags in the seed data) and expected 1 result. Because `search_songs` does an `outerjoin` on `song_tags`, the query produces one row per matching (song, tag) pair. A song with 3 tags produces 3 rows, all with the same song ID — so `[song.to_dict() for song in results]` returns 3 identical dicts. Songs with zero tags produce 1 row (outerjoin preserves the left side). Songs with exactly one tag happen to produce 1 row and don't duplicate, which is why the bug is "conditional" — it only manifests for songs with 2 or more tags.

**How I found the root cause:** Read `search_songs` and noticed the `outerjoin(song_tags, ...)`. SQLAlchemy's `.query(Song).outerjoin(song_tags)` does not automatically deduplicate — it returns one ORM object per SQL row, and a multi-tag song generates multiple rows. The fix is a standard `.distinct()` call before `.all()`.

**Root cause:** The `outerjoin` on `song_tags` expands the result set — one row per (song, tag) pairing. Without `.distinct()`, SQLAlchemy returns a `Song` object for each row, including duplicate objects for the same song. Because `Song.to_dict()` eagerly loads tags via the `lazy="subquery"` relationship, each dict already has the full tag list; the problem is the outer list contains the same song N times.

**Fix and side-effect check:** Added `.distinct()` to the query chain, before `.all()`. This tells SQLAlchemy to emit `SELECT DISTINCT` at the SQL level, collapsing duplicated song rows. Songs with zero tags are unaffected (outerjoin already produces one row). The `get_song` function uses `db.session.get` and is completely independent of this query path.

---

### Issue #4: I got notified when a friend added my song to a playlist but not when they rated it

**How I found the root cause:** Compared `add_to_playlist` and `rate_song` side by side. `add_to_playlist` calls `create_notification` after committing. `rate_song` commits and then immediately returns `rating` — no notification call at all. The docstring for `rate_song` says it "saves a user's rating for a song" without mentioning notifications, but `add_to_playlist`'s docstring explicitly says it "notifies the song's sharer." The notification logic was simply never implemented in `rate_song`.

**How I reproduced it:** Traced `POST /songs/<id>/rate` through `routes/songs.py` → `notification_service.rate_song`. After the commit, the function returns. No `Notification` row is created. Checking `GET /users/<sharer_id>/notifications` after rating a song returns no new entry.

**Root cause:** `rate_song` was architecturally incomplete — it performed the core operation (saving the rating) but omitted the side-effect (notifying the sharer) that the symmetrical `add_to_playlist` function included. There was no typo or logic error; the notification block was simply absent.

**Fix and side-effect check:** Added a `create_notification` call after `db.session.commit()` in `rate_song`, guarded by `if song.shared_by != user_id:` (matching the same guard in `add_to_playlist` so users don't notify themselves). The notification type is `"song_rated"` and the body follows the same format as the playlist notification. The existing `create_notification`, `get_notifications`, and `mark_as_read` functions are unchanged.

---

### Issue #5: The last song in a playlist never shows up

**How I reproduced it:** Queried `GET /playlists/<id>/songs` on a playlist with 7 songs. Expected 7, received 6. The last song (position 7) was always absent. A 1-song playlist returns an empty list.

**How I found the root cause:** Read `get_playlist_songs` and reached the final line: `return [song.to_dict() for song in songs[:-1]]`. Python's `[:-1]` slice returns all elements except the last. This is an unambiguous off-by-one error — the `[:-1]` slice has no legitimate purpose here and silently truncates every result.

**Root cause:** `songs[:-1]` uses Python's exclusive end-index notation to drop the final element from every query result. A list `[a, b, c, d]` becomes `[a, b, c]`. This truncation is unconditional — every playlist loses its last song regardless of length, and a 1-song playlist returns an empty list entirely.

**Fix and side-effect check:** Changed `songs[:-1]` to `songs`. The query, ordering, and join are all correct; only the final slice was wrong. `get_playlist` (metadata only) and `get_user_playlists` (list of playlists without songs) are unrelated and unaffected. The `test_playlist_returns_all_songs` test in `tests/test_playlists.py` directly catches this — it seeds a 5-song playlist and asserts `len(songs) == 5`.

