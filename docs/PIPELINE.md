# Mossy Hollow Friends: production runbook

This is the exact procedure a scheduled run follows. The runs are unattended: **never ask the
user a question, fix problems yourself**, and record what you fixed so it shows on the
dashboard. Read `docs/BIBLE.md` (show rules) and `config/channel.json` (IDs) before starting.

## Constants

| What | Value |
|---|---|
| Dashboard artifact (db + assets) | slug `72cae208-959f-4100-818b-66ec49d614b2` (https://claude.ai/artifact/FB9w1KPZQWMrFm9XdkVRQD) |
| Metricool brand | blogId `8591430`, brand timezone `Asia/Seoul`, YouTube channel `UCDVy2bX-riGCHGNJKFXRcxQ` |
| Audience timezone | `America/New_York` (slots are US Eastern) |
| Cast reference image (Higgsfield media) | `69f27178-130e-458c-8bb3-73edf3a8f27f` |
| Character sheet job IDs | `config/channel.json` → `higgsfield.character_sheet_jobs` |
| Credit reserve | keep at least 40 credits after a run |
| Episode 1 spec (format example) | `episodes/2026-12-05/story.json` |

Schedule: `Mossy Hollow · daily episode` runs at 13:23 US Eastern and produces the next open slot
(normally one or two days ahead, so a failure has a full day to be repaired);
`Mossy Hollow · watchdog` runs at 05:43 US Eastern (section W). The dashboard's "지금 1편 만들기"
button fires the daily task with `kind=manual`. Both tasks fire into the setup session, which holds
the connectors.

Tools used: Higgsfield (`balance`, `generate_image_batch`, `generate_video_batch`, `jobs_wait`,
`show_generation_by_ids`, `media_upload`, `media_confirm`, `estimate_video_cost`, `sandbox_exec`),
Metricool (`createScheduledPost`, `getScheduledPosts`, `getAnalyticsDataByMetrics`,
`getBestTimeToPostByNetwork`), Claude artifacts (`db_get`, `db_query`, `db_write`, `upload_asset`),
and Bash with ffmpeg. If a tool's schema is not loaded, load it with ToolSearch first.

## Data the dashboard reads (artifact db)

Every write to a document that exists needs `ifVersion` from your latest read of it. On a
version conflict, read again and resend. Send one `db_write` at a time.

- `settings/main`: `weekdaySlot`, `weekendSlot` ("HH:MM" US Eastern), `tier` (`economy`|`premium`),
  `paused` (bool), `castEnabled` {key: bool}, `writerNotes`, `avoid`, `insights` (your weekly notes),
  `triggers` {daily, watchdog}.
- `episodes/<YYYY-MM-DD>` (the US-Eastern date of the slot): `date, title, logline, cast` (display
  names), `lead, premise, setting, season, emotion, status` (`producing|scheduled|published|failed`),
  `publishAt` (UTC ISO), `startedAt` (ms), `credits, tier, videoUrl, metricoolPostId, metricoolUrl,
  thumb, preview` (`/_blob/...` asset URLs), `jobs`, `story` (the full story spec).
- `runs/<YYYYMMDD-HHMM>-<kind>` (ET clock): `kind` (`daily|watchdog|manual`), `status`
  (`running|ok|fixed|failed|skipped`), `startedAt, finishedAt` (ms), `episode`, `summary` (one
  Korean sentence), `stepStatus` {story, keyframes, clips, assemble, schedule, log:
  `pending|running|done|failed|skipped`}, `fixes` (Korean strings, one per self-repair),
  `creditsBefore, creditsAfter`.
- `ideas/<auto>`: `text, status` (`queued|used`), `createdAt`, `usedFor`.
- `cast/<key>`, `brand/main`: reference data, leave as is.

Write the dashboard texts (`summary`, `fixes`) in Korean; everything that goes to YouTube in English.

## 0. Start

1. Workspace: if `docs/PIPELINE.md` is not in the working directory, attach the repository with
   `add_repo` (owner `jjihoon0102-prog`, repo `kids-yt`), clone it as the tool says, check out
   branch `claude/clever-lovelace-itvzit`, and work from there. Do not commit or push from a run.
2. `which ffmpeg ffprobe || apt-get install -y ffmpeg`. If that fails, use the Higgsfield sandbox
   (`sandbox_exec`, it has ffmpeg and curl) for step 6.
3. Create the run record: `db_write` set `runs/<id>` with `status:"running"`, all steps `pending`,
   `startedAt` now, `kind` (from the trigger text; a message containing `kind=manual` is manual).
4. `db_get settings/main`. If `paused` is true: set the run `status:"skipped"`, `summary:"일시정지 상태라 건너뜀"`, stop.

## 1. Pick the slot

1. `db_query` collection `episodes`, `orderBy {field:"date",direction:"desc"}`, limit 60. Save the
   documents' data as a JSON list and `settings/main` data as JSON in a scratch folder.
2. `python3 scripts/slot.py --settings S.json --episodes E.json --mode <daily|watchdog|manual>`.
3. `target_date` null: nothing to produce. The watchdog continues with its own checks (section W);
   otherwise set the run `skipped`, `summary:"다음 업로드 슬롯까지 이미 예약됨"`, stop.
4. If an `episodes/<target_date>` document exists with status `failed` or a stale `producing`,
   you are redoing it: reuse what already succeeded (its `jobs`) when possible.

## 2. Credits and tier

`balance` → `credits`. Cost per episode: economy ≈ 33 (2 keyframes + 2 × 15 s clips), premium ≈ 78,
lite ≈ 17 (1 keyframe + 1 × 15 s clip). Need `cost + 40`.

- Tier from settings. If credits are short for premium, use economy and add the fix
  `"크레딧이 부족해 이코노미 품질로 제작"`.
- Short for economy: use lite and add the fix `"크레딧이 부족해 15초 단편으로 제작"`.
- Short even for lite: mark the run `failed`, `summary:"Higgsfield 크레딧 부족: 충전 필요 (잔액 N)"`,
  the episode `failed`, stop. This is the only case where the user has to act.

## 3. Story (step `story`)

Write a story spec in the shape of `episodes/2026-12-05/story.json`.

1. Inputs: the oldest `ideas` document with `status=="queued"` (`db_query` where status == queued,
   orderBy createdAt asc, limit 1); `writerNotes`, `avoid`, `castEnabled`, `insights` from settings;
   the last 30 episodes (lead, premise, setting, title).
2. Follow the story engine in `docs/BIBLE.md`: hook (0-2 s) → curiosity → twist → warm payoff,
   ending on an image that echoes the opening (loop). If there is a queued idea, build the
   episode on it (adapt it to the rules; translate Korean ideas). Use only enabled characters.
   Lead: the enabled character with the fewest leads in the last 7 episodes (Nutmeg may lead
   twice a week). 2-4 characters on screen. Never repeat a premise + lead + setting combination
   from the last 30 episodes, and never reuse a title. Season and calendar from the US date
   (December-February winter and snow, March-May spring, June-August summer, September-November
   autumn); generic holidays only, nothing religious.
3. Safety (made for kids): no danger a child could copy, no fire, no eating wild plants, no water
   peril, no meanness, no humans, no text, no brands, nothing scary beyond a mild "oops",
   prosocial ending.
4. Economy: 2 keyframes and 2 clips of 15 s. Keyframe 1 is the opening frame of clip 1 (the hook).
   Keyframe 2 is the opening frame of clip 2 and must continue exactly where clip 1 ends (same
   place, light, time of day, character positions). Lite: 1 keyframe, 1 clip (hook → twist →
   payoff squeezed into 15 s). Premium: 1 keyframe and 1 clip of 30 s.
5. Prompts, built like Episode 1:
   - Keyframe: `Vertical 9:16 frame from a cozy feature-length 3D animated film for young children.`
     + scene, action and expressions, each character described by its look and named by its
     reference position ("the fluffy white bunny ... from the second reference sheet") + `Same
     rendering, fluffy fur, colours and soft warm lighting as the last reference image.` + camera +
     `No text, no letters, no logos, no humans.` References: the sheets of the characters on screen,
     in the order the prompt mentions them, then the cast reference image last.
   - Clip: `Wordless cozy 3D animated cartoon for young children, vertical, feature-film quality,
     soft fluffy fur, <light>.` + `Keep the <characters> exactly on-model with their reference
     sheets.` + timed beats (`0-3 s: ... 3-7 s: ...`) with clear, big, readable actions and
     expressions + a gentle camera line + `Sound: no speech, no words, no singing; only <animal
     sounds from the bible>, <foley>, <instrument> music.`
6. Metadata per `docs/BIBLE.md`: title ≤ 60 characters with 1-2 emoji, description (teaser
   question, series line, hashtags starting `#shorts #kidscartoon #forestfriends #cuteanimals`),
   10-15 tags.
7. `db_write` set (or merge with ifVersion) `episodes/<date>` with `status:"producing"`,
   `startedAt`, the metadata, `cast` (display names), `lead, premise, setting, season, emotion,
   tier`, `story` (the spec). If an idea was used, merge it `{status:"used", usedFor:<date>}`.
   Set `stepStatus.story` done.

## 4. Keyframes (step `keyframes`)

`generate_image_batch`, one request per keyframe:
`{"model":"nano_banana_2","resolution":"2k","aspect_ratio":"9:16","medias":[{"value":<sheet job id>,"role":"image_references"}, ..., {"value":"69f27178-130e-458c-8bb3-73edf3a8f27f","role":"image_references"}],"prompt":...}`.
Wait with `jobs_wait` (`timeout_seconds` ≤ 15, repeat until done). Download each image and look at
it (Read tool): right characters, recognisably on-model, correct count, no text, no humans,
vertical. If one is wrong, fix the prompt and regenerate that keyframe once (fix:
`"키프레임 N 재생성: <이유>"`). Store the job IDs.

## 5. Clips (step `clips`)

`generate_video_batch`, one request per clip:
`{"model":"seedance_2_0_mini","duration":15,"resolution":"720p","aspect_ratio":"9:16","generate_audio":true,"genre":"comedy","medias":[{"value":<keyframe job id>,"role":"start_image"},{"value":<sheet job id>,"role":"image_references"}, ...],"prompt":...}`
(at most 9 medias in total). Premium: `{"model":"magi_2","duration":30,"aspect_ratio":"9:16","generate_audio":true,...}`
(check the parameters with `estimate_video_cost` first; if magi_2 refuses them, use economy and
record a fix).

Wait with `jobs_wait` (≤ 15 s per call; clips take 3-12 minutes). Get each result URL (the job
result, or `show_generation_by_ids`). Download the clips to `episodes/<date>/clip0.mp4`,
`clip1.mp4`. Extract a frame every 3 s (`ffmpeg -i clipN.mp4 -vf fps=1/3,scale=360:-2 f_%02d.jpg`)
and look at them: on-model, no text or humans, no distorted or scary faces, the story beats are
readable. A clip that fails QC, fails, or is still pending after 30 minutes: rephrase (drop any
word that could trip moderation) and generate it once more. If `seedance_2_0_mini` keeps failing,
fall back to `seedance_2_5_flash` (720p, 15 s, same medias; estimate the cost first). Record each fix.

## 6. Assemble (step `assemble`)

`python3 scripts/assemble.py episodes/<date>/final.mp4 episodes/<date>/clip0.mp4 [episodes/<date>/clip1.mp4]`
(set `MIN_DUR=14` for lite). It prints JSON; `ok` must be true (audio present, 1080x1920, length in
range). Look at the five `qc_*.jpg` frames. If `ok` is false: re-download a truncated clip, or
regenerate a clip without audio. Without local ffmpeg or network, run the same script in the
Higgsfield sandbox with the clip URLs as inputs.

## 7. Upload and schedule (step `schedule`)

1. `media_upload` (`filename:"mossy_hollow_<date>.mp4"`, `content_type:"video/mp4"`), then
   `curl -X PUT -H "Content-Type: video/mp4" -H "If-None-Match: *" --data-binary @final.mp4 '<upload_url>'`
   (must return 200), then `media_confirm` (`type:"video"`). Check the returned
   `https://d2ol7oe51mr4n9.cloudfront.net/...mp4` URL answers 200 with the right content-length.
2. Idempotency: `getScheduledPosts` (brandId `8591430`, timezone `Asia/Seoul`, the slot's KST day
   ±1, `extendedRange:true`). If a YouTube post with the same title or at the same time already
   exists, do not create another: reuse its id.
3. `createScheduledPost` with `blogId:"8591430"`, `date:<metricool_date from slot.py>` and `info`:

```json
{"autoPublish": true, "descendants": [], "draft": false, "firstCommentText": "", "hasNotReadNotes": false,
 "media": ["<final url>"], "mediaAltText": [], "providers": [{"network": "youtube"}],
 "publicationDate": {"dateTime": "<metricool_datetime_kst>", "timezone": "Asia/Seoul"},
 "shortener": false, "smartLinkData": {"ids": []}, "text": "<description>",
 "youtubeData": {"title": "<title>", "type": "short", "privacy": "public", "tags": [...],
   "category": "FILM_ANIMATION", "madeForKids": true, "isAiGeneratedContent": false}}
```

   On error: a time in the past → schedule for now + 20 minutes; a media error → upload again and
   retry once; a YouTube connection or permission error → the run fails with
   `summary:"Metricool의 YouTube 연결을 확인해 주세요"` (the user has to reconnect it).

## 8. Log (step `log`)

1. Make `final_preview.mp4` and `final_thumb.jpg` (assemble.py already wrote them) and
   `upload_asset` them to the dashboard artifact (names `ep-<date>-preview.mp4`,
   `ep-<date>-thumb.jpg`). A failure here is not fatal.
2. `db_write` merge `episodes/<date>`: `status:"scheduled"`, `publishAt` (UTC ISO), `credits`
   (balance before minus after), `videoUrl`, `metricoolPostId`, `metricoolUrl` (the `plannerUrl`),
   `thumb`, `preview`, `jobs`.
3. Finish the run: `status` `ok` (or `fixed` if `fixes` is not empty), `finishedAt`,
   `creditsBefore/After`, all steps done, `summary` like
   `"12/6 (일) 08:00 ET 예약: Pip Finds a Glowing Pebble ✨"`.

If anything fails beyond the repairs above: set the failing step `failed`, the episode `failed`,
the run `failed` with a Korean summary of what broke and what you tried. The next run picks the
slot up again.

## W. Watchdog only (kind `watchdog`, daily at 05:43 ET)

Run these before section 1, then run sections 1-8 with `--mode watchdog` (it only fills today and
tomorrow, so it does nothing when the daily run already produced them).

1. Status sync: for each episode with `status:"scheduled"` whose `publishAt` is more than 20 minutes
   ago, call `getScheduledPosts` around that time. Not listed any more → merge
   `status:"published"`. Still listed with an error status, or still pending an hour after the
   slot → create the post again for now + 20 minutes with the same data, update
   `metricoolPostId`, and record the fix `"Metricool 게시 실패로 재예약"`.
2. Mondays (US Eastern) only, weekly review: `getAnalyticsDataByMetrics` (brandId `8591430`,
   last 7 days, metrics `YTEV02` views, `YTEV01` subscribers, `YTEV05` gained, plus the per-video
   `YTVP` metrics). Rank the week's episodes by views; write 3-5 short English lines into
   `settings/main.insights` (what premises, leads and settings did best and worst). After 28 days
   of uploads, also call `getBestTimeToPostByNetwork` for YouTube: if its best hours in US Eastern
   fall inside the kid windows (weekdays 14:00-18:00, weekends 07:00-11:00) and differ from the
   current slot by an hour or more, update `weekdaySlot`/`weekendSlot` and record the fix
   `"업로드 시간 조정: 평일 HH:MM, 주말 HH:MM (Metricool 최적 시간)"`. Put a one-line Korean summary
   of the week in the run's `summary`.
