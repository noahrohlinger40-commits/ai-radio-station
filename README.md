# Radio Station

A tiny AI tech talk radio station. Everyone who opens the page hears the same live stream.
Skye and Dex discuss one real tech story at a time (from the news feeds) over a quiet instrumental
bed, a short stinger plays between stories, and a full song plays every few stories as a breather.
Your own recordings keep playing, and the DJs introduce them.

**Start:** double-click `station.cmd` (it opens http://127.0.0.1:8080/). Click Play.
It starts LM Studio's server and loads qwen3-4b at 2048 context (the DJ's writer; it unloads
15 minutes after the last story). Needs LM Studio installed and ffmpeg on PATH.
The DJ voices are Google's Gemini voices (free tier; the key is GEMINI_API_KEY in `.env` next to station.py,
which must never be shared). Offline, or when the free quota runs out, Kokoro from the Jarvis speech server
takes over; the station starts it and waits for it to load. If both are down, the DJs sit out and the music keeps playing.

**Add songs:** drop mp3, wav, flac, ogg or m4a files into `music\`. They are shuffled and loop
forever; a new file is picked up the next time the playlist reshuffles. Add credit lines to
`music\CREDITS.txt` (Title | Artist | ...); the DJ reads the artist from the file tags, or from that file.

**Your own segments:** drop recordings (shout-outs, intros, a mini show; mp3, wav, m4a, ...) into `segments\`.
One plays after every SEGMENT_EVERY stories, shuffled, each once before any repeats. The story just before it ends with a DJ introducing it by its file name. Phone recordings are fine:
everything on air is evened out to one volume.

**News:** FEEDS (top of `station.py`) is the list of news sources: a name and a feed address each.
A feed that is down is skipped, and they are re-read at most every 30 minutes. Stories with a very short
summary are skipped (the AI would make up the rest), and so are stories tagged with anything in SKIP_TOPICS
(shopping deals, gift guides, health). Stories already on air are remembered in `covered.json`
(last 500), so a restart doesn't repeat them. If every feed is down or LM Studio is down, the station falls back
to songs alone until the news is back.

**Beds and stingers:** drop instrumentals into `beds\`; one is picked at random and plays under each story
at the volume BED_VOLUME (1.0 = full, 0.12 = quiet). Drop short sound effects into `stings\`; one plays between
stories. Both folders can be empty: no bed means the voices alone, no stinger means no stinger.
(Beds and stingers need credit lines too if their license asks for it.)

**Running order:** story, stinger, story, stinger ... and a full song from `music\` after every SONG_EVERY
stories. If the next story isn't ready in time, a full song plays while it is written, so there is never dead air.

**Call-ins:** type a message under the now-playing line and press Send (200 characters; the page says how many are
ahead of you). The next story block takes the oldest one: one DJ reads it out in their own words, both react for a
few turns, then they get back to the story. Ten wait at most. The station only listens on this computer, so only you
can call in; there is no word filter, so add one (see `clean_callin` in `station.py`) before opening it to anyone else.

**Captions:** while a story plays, the page shows the whole script and highlights the line being spoken. The timing
is an estimate from each line's word count, so it can drift a little on a long chat. Songs, recordings and stingers clear it.

**Specials:** every SPECIAL_EVERY-th story block (6) is a special, rotating through SPECIALS (top of `station.py`):
Dex's Gadget Gripe, Skye's Crystal Ball and The Rewind, a recap of the last six stories aired (it waits until six have
aired, and the memory is lost on restart). Each is a name, a host ("" = random) and a plan line; copy one to add your
own, and set SPECIAL_EVERY higher for fewer.

**Edit the DJs:** the top of `station.py` has DJS (each DJ's name, Google voice and style,
backup Kokoro voice and personality; Google voices two DJs at most, so a third DJ means Kokoro only), MOVES (the things real hosts do in a chat; each story gets five or six at random, and the model writes the whole chat in one call, so no two stories share a shape),
STATION_NAME, SONG_EVERY, SEGMENT_EVERY, SPECIAL_EVERY and SPECIALS.
Restart the station after editing.

**Check it:** `python station.py --selfcheck` (no LM Studio, voice or network needed).

**Clips:** with the station running, `python clip.py record 600 clips/today` records ten minutes plus the captions the page shows;
`python clip.py make clips/today/station.mp3 clips/today/captions.json clip.mp4 --start 120` then cuts 60 seconds of it into a
captioned vertical video for Reels (`--size 1080x1350` for a 4:5 post, `--bg picture.png` for a background). `python clip.py demo` checks it.
