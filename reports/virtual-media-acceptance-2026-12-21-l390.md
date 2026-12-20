# Virtual-media acceptance — 2026-12-21 (prawn-l390)

Verdict: **PASS (virtual media only)**. This is not a physical SD-card or
DaVinci Resolve import acceptance. All source fixtures, the card facsimile,
and app state/cache were isolated from user data.

## Media and corpus inspection

Commands run (read-only):

```bash
hostnamectl
lsblk -o NAME,TRAN,RM,RO,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINTS
findmnt -rno SOURCE,TARGET,FSTYPE,OPTIONS
find /home/bryan/Projects/shotsift /home/bryan/Downloads /home/bryan/Pictures \
  /home/bryan/Documents -xdev -type f \
  \( -iname '*.img' -o -iname '*.iso' -o -iname '*.dmg' -o -iname '*.dd' -o -iname '*.raw' \)
```

- Host: `prawn-l390` (ThinkPad L390, Debian 13).
- `lsblk` showed only the internal `nvme0n1` (`RM=0`); no SD, USB, or other
  removable block device was attached. `/media/*` entries were empty/stale
  local directories, not mounted media.
- No local card image/copy or card-shaped directory was found in the inspected
  project, Downloads, Pictures, or Documents paths. This is deliberately not a
  claim about unmounted or uninspected network storage. Bounded read-only
  searches of the mounted `data-drive` and `repos-drive` CIFS fleet shares
  produced no candidate before their 20-second limits; their contents therefore
  remain inconclusive rather than cleared.
- Corpus used: `tests/fixtures/raw/`, ten CC0 RAW fixtures (238,694,716 bytes).
  Each fixture's SHA-256 matches `scripts/raw_samples.toml`.

## Virtual-card workflow

The acceptance was run through the local FastAPI API using `TestClient`, with
`Settings(data_dir=<mktemp>/app-data, cache_dir=<mktemp>/app-cache, workers=1)`.
Each fixture was copied with `shutil.copy2` into
`<mktemp>/virtual-card/DCIM/100VIRT`; the committed corpus was only read.

| Check | Actual result |
| --- | --- |
| Scan | `done`; 10/10 RAW photos listed |
| Cull | 2 rejected; 8 explicitly rated 4 stars |
| Finish | 2 files moved to `_rejected/`; no errors |
| Restore | 2 files restored; no errors |
| Hash safety | Virtual-card pre/post SHA-256 listings identical (10 entries); source corpus pre/post listings identical (10 entries) |
| RAW export | `done`; 8 rated RAWs copied with hashes matching their card sources; manifest and `SHOTSIFT-EXPORT.txt` present; 11 total export artifacts; no failures |
| Runtime | 20.14 seconds |

The app's export event directory was
`<mktemp>/exports/Virtual_Card_Acceptance`; it was verified before cleanup.
The temporary root was `/tmp/shotsift-vmedia-s6yft0i1`, and it no longer
exists. An earlier equivalent temporary root, `/tmp/shotsift-vmedia-4sownjki`,
also no longer exists. No originals, user data directories, or application code
were written.

## DaVinci Resolve routes

1. **Installed executable:** `resolve`, `davinci-resolve`, and
   `DaVinci_Resolve` were absent from `PATH`; no Resolve/Blackmagic package was
   installed. `/opt/resolve`, `/usr/lib/resolve`, `/usr/local/resolve`, and the
   normal per-user Resolve data locations were absent.
2. **Project/automation traces:** no Resolve installation, scripting tree, or
   project trace was present in the inspected standard paths, so no import
   automation route existed to run.
3. **Official download/install:** Blackmagic's current Resolve 21 Linux page
   requires registration fields including first name, last name, email, phone,
   country, street, and city before download. That does not satisfy the
   requested no-credentials/no-user-details condition, so no form was submitted,
   package downloaded, or software installed. Consequently, real Resolve import
   remains blocked on a user-provided installation or approval to supply the
   required registration details.

The only observed runtime messages were FastAPI's `TestClient` deprecation
warning and an OpenCV graph-engine target warning; neither changed the API
result or caused a failure.
