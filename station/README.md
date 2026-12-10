# Blue Station: live content

This folder feeds the Blue Station homeworld and the public events page. Everything here is published by GitHub Pages at:

- Events page: https://blue0890.github.io/img-repo/station/
- Files the world reads: `https://blue0890.github.io/img-repo/station/<file>`

The images in the top of the repo are untouched. Worlds may be loading them by their links, so don't rename or move them.

## Posting an event

1. Open **Issues → New issue → ⭐ New Blue Star event** (bookmark https://github.com/Blue0890/img-repo/issues/new?template=event.yml on your phone).
2. Fill it in and submit. For a flyer, either attach an image in the Flyer box (wait until a link appears in the box before submitting) or, easier on a phone, **post the image as a comment** on the issue afterwards. The newest image you comment wins, so commenting a new one swaps the flyer.
3. A minute or two later a comment appears on the issue: ✅ if it's on the board, or ⚠️ with what to fix.

- **Change an event:** edit the issue. Paste the instance link in once the instance is open.
- **Take it down:** close the issue.
- Events disappear by themselves after they end.
- The board shows the next 6 events.
- Only events posted by **Blue0890** count. Issues from anyone else are ignored.

## Swapping photos and text (no world re-upload)

- **Photos:** replace a file in `photos/` (`01.jpg` … `08.jpg`) with a new image **of the same name**, cropped to 4:3. Any size works: a robot shrinks it onto a shared sheet for the world (see "How fast changes show").
- **Text:** edit `world.json` (welcome message, a notice banner, the featured group, group taglines and links, photo captions).
### The big posters (Eclipse room, the three light boxes on the right wall)

- Put a picture in `posters/` named `01.jpg`, `02.jpg` or `03.jpg` (PNG works too). `01` is the light box nearest the window end, `03` the one nearest the entrance.
- Posters are tall, 9:16 (for example 1152 × 2048). Any size works; anything bigger than 2048 is shrunk. A picture of another shape is stretched, so crop it first.
- Delete a poster's file and the light box goes back to its built-in art.

### The Cinema lobby's posters (the eight lit poster boxes)
- Same folder, `posters/04.jpg` to `posters/11.jpg`. Numbered going round the lobby to the right as you come in the main door:
  - `04`, `05`: the back wall, right of the main door (`05` is the one by the dumbwaiter)
  - `06`, `07`: the tunnel wall (`06` is nearer the black door)
  - `08`, `09`, `10`: the front wall over the banquette (`08` at the tunnel end)
  - `11`: the back wall, left of the main door (by the lift)
- These boxes are 2:3 (for example 1366 × 2048), not 9:16 like the Eclipse ones. Crop first, or the picture is stretched.
- Delete a file and that box goes back to its built-in art.
- Each poster is downloaded at full size on its own, not shrunk onto a sheet.

### How fast changes show

- You upload single files as always. A robot (the "Update station sheets" action) stitches the photos, the wall of shame and the flyers into a few big pictures in `sheets/` and writes `feed.json`, which tells the world what changed.
- Worlds uploaded since 11-29 check `feed.json` every 90 seconds and swap changed pictures and words in place, for everyone already in the world, no rejoin. Allow about 2 to 12 minutes in all (about a minute for the robot, up to 10 for GitHub Pages' cache).
- They load what's near you first: walk into the Eclipse room and its pictures come next.
- Older uploads of the world still read the single files and only update when someone joins.

### The wall of shame (Eclipse room, by the main door)

- **Photos:** replace a file in `shame/` with a new image **of the same name**. `01.jpg`, `02.jpg` and `03.jpg` are the wide cards (16:9, e.g. 1280 × 720); `04.jpg`, `05.jpg` and `06.jpg` are the tall ones (9:16, e.g. 720 × 1280). A picture of another shape is stretched to fit its card, so crop it first.
- **Words under each photo:** in `world.json`, the `"shame"` list has one line per card (`"slot": "01"` … `"06"`). Type the text between the quotes after `"caption"`. One or two short lines fit; longer text shrinks, then is cut with "…".
- New photos show for people who join after the change. New words show within half an hour for people already in the world.

### Truck-kun's VICTIMS counter (the number plates)

- `truckkun.txt` is one line: `count@time`, the checkpoint the counter starts from. `0@0` means "start from zero".
- The world keeps the real count itself, in every player's VRChat save data. To lock in a checkpoint, copy the line the world shows you behind the Eclipse bar (only you see it) and paste it over this file's one line.
- Checkpointing now and then means a room full of strangers starts from the real number, and keeps everyone's save data small. Hits before the checkpoint are dropped from saves because they're already inside the number.
- Only ever paste the line the world shows. Typing a smaller number just lowers the plates.

Adding *new* slots (another photo frame, a new sign) needs one world re-upload, because VRChat only allows web links that are built into the world.

## How it works (for Claude)

- **Since 11-29 (sheets):** `.github/scripts/build_feed.py` (run by `.github/workflows/sheets.yml` on pushes to `photos/`, `shame/`, `posters/`, `world.json`, and at the end of `events.yml`) writes `feed.json` = `{version: 2, updated, events: [...], world: {world.json}, sheets: {name: {file, v, items: {key: {r: [u, v, w, h], a: aspect}}}}}` and the sheets: `photos-a` (01-04) and `photos-b` (05-08) 2048 × 1536, `shame` 2048 × 1600 (01-03 wide, 04-06 tall), `flyers` 2048 × 2048 (board slots 1-6, shape kept), `poster-01..03` (≤ 2048). `r` is a Unity UV rectangle (v from the bottom), `v` a content hash: the world re-fetches a sheet when its `v` changes. Files are only rewritten when their bytes change. The single files and `events.json`/`world.json` stay for older uploads of the world.

- `.github/ISSUE_TEMPLATE/event.yml`: the event form.
- `.github/workflows/events.yml` runs `.github/scripts/build_events.py` on issue changes and every 3 hours. It rebuilds `events.json` from open issues labelled `event` by allowed authors (`ALLOWED_AUTHORS` in the workflow), resizes flyers to `flyers/1.jpg` … `6.jpg` in board order (cached in `flyers/cache/`), comments the status on the issue and commits as github-actions[bot]; that push makes GitHub Pages republish on its own.
- `events.json`: `events[]` with `title`, `group`, `startUnix`/`endUnix` (UTC seconds), `world`, `worldId`, `instanceId`, `link`, `about`, `flyer` (path relative to this folder, or empty).
- VRChat limits: one string or image download every 5 s per world, images 2048 px max, URLs must be fixed at upload (`*.github.io` is a trusted domain).
