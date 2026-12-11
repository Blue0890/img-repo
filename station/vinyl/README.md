# The Crate: records for the Fifth Star listening room

Every record on the listening room's wall and turntable comes from here. The public crate page is
https://blue0890.github.io/img-repo/station/vinyl/

## Adding a record

1. Open **Add a record** on the crate page, or go straight to
   https://github.com/Blue0890/img-repo/issues/new?template=record.yml (bookmark it on your phone).
2. Fill in the title, the artist and the song's **soundcloud.com** link.
3. Drag the **sleeve** (the cover) into the Sleeve box and the **disc art** into the Disc box. Wait until a link appears
   in each box before you submit. Pick what the disc art is: a full picture disc, a centre label, or none.
4. Submit. A minute or two later a comment on the page says which slot the record got, or what to fix.

- **Change a record:** edit its page. Or post a picture as a comment: a comment that says "disc" swaps the disc art,
  any other picture swaps the sleeve. The newest one wins.
- **Take a record out:** close its page.
- Square pictures work best. Anything else is cropped from the middle; disc art is cropped to a circle.
- The crate holds **200** records. Slots are numbered 001 to 200 and a record keeps its slot.
- Only the accounts listed in `ALLOWED_AUTHORS` can add records (Blue0890 now; King once his GitHub name is added); pages from anyone else are ignored. To let someone in, add their
  GitHub name to `ALLOWED_AUTHORS` in `.github/workflows/records.yml`.

## What updates by itself, and what waits for a world upload

- **By itself (no upload):** the sleeves, the disc art, the titles and the artists. The world reads them from here.
- **After Blue's next world upload:** new or changed **songs**. VRChat only plays links that were built into the world
  when it was uploaded (or pasted in by someone in the world), so the song list is baked in at each upload.
  Until then a new record shows its art but has no song.
- **Why SoundCloud:** VRChat's video players play soundcloud.com links for everyone. YouTube works too but keeps
  breaking players. Links from other sites, or song files uploaded here, are blocked in public instances.

## For the world (technical)

- `records.json`: `records[]` with `slot`, `title`, `artist`, `song`, `disc` (`picture` / `label` / `none`),
  `sleeve` and `discArt` (paths here, 1024 x 1024 JPEG), `v` (changes when a picture changes), `sheet` and `r`
  (the sleeve's spot on its sheet as a Unity UV rect, v from the bottom). `sheets[]`: `file`, `v` (empty = nothing
  on it yet, don't fetch), `slots`.
- `sheets/sleeves-1.jpg` to `-4.jpg`: every sleeve at 256 x 256, 8 x 8 to a 2048 sheet (slots 1-64, 65-128, ...),
  so the record wall needs 4 downloads, not 200 (VRChat allows one every 5 seconds).
- A freed slot is given out again only once all 200 have been used. Even so, the world should compare each slot's
  baked song with `song` in `records.json` and not play a baked song that no longer matches.
- Built by `.github/scripts/build_records.py`, run by `.github/workflows/records.yml`. `state.json` is the robot's
  own notes; don't edit it.
