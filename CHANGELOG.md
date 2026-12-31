# Changelog

What each version changes, and anything to do when upgrading. How to upgrade: the end of [Troubleshooting and upgrading](docs/about/troubleshooting.md#upgrading).

## 1.3.1 (2026-12-31)

**Fixed**

- **The brand is drawn in white or black, whichever reads better against the corner.** It was light or dark grey, chosen by the corner's red channel alone, so a warm brown corner that was dark overall got dark grey and the brand was nearly invisible. The colour is now chosen by the brightness of the pixels the text sits on. Images already branded keep their stamps; to re-brand one, pick its original from the drop folder again in Edit Record.

## 1.3.0 (2026-12-30)

**Added**

- **Model Viewer Link**, under Tools: choose a work that has a 3D model (newest first, by title) and get the address of its 3D viewer on your collection's site, such as `http://visualartsdna.org/modelviewer?work=work:…`, to copy onto your website.

**Fixed**

- **A file swapped out in Edit Record is no longer left behind to be distributed.** Choosing a file with a different name made the record cite the new one and left the old one in the sandbox, citing nothing, to go out with your next distribution. Now, when a save stops citing a file:
  - a file never distributed and cited by no other record is removed, and Discard changes brings it back;
  - a file already distributed, or still cited by another record, is kept.

  The review says which happened to each file.

## 1.2.0 (2026-12-30)

If you have ffmpeg, videos you enter from now on are made smaller as they come in. To keep them as they are, set `video.reduce_on_ingest` to `"none"`.

**Added**

- **A video is made smaller as it comes in from the drop folder.** A new setting, `video.reduce_on_ingest`, says how:
  - `"small"`, the default: H.264 CRF 28, with some softening in fine detail. A one-minute 54 MB clip became 11.8 MB.
  - `"high"`: CRF 23, which looks the same, at about half the size.
  - `"none"`: the video goes in unchanged.

  The review says which videos were reduced and their size before and after. The file in your drop folder is never changed. This needs ffmpeg; without it, videos go in as they are. A video that would come out no smaller is kept as it was.

**Changed**

- **The 50 MB limit on a single file applies after a video's reduction.** It stays 50 MB, because cwva-py serves to phones, and `quotas.max_file_bytes` raises it if you need more.

## 1.1.1 (2026-12-30)

**Fixed**

- **A file larger than the sandbox's size limit no longer causes an Internal Server Error.** Entering a work with a video over the limit (50 MB unless configured) failed with a server error and left the work's other files, already copied in, waiting to be distributed with your next approval. The form now says which file is too large and keeps what you typed, and nothing from that submit is kept. Edit Record behaves the same way.
- **`quotas.max_file_bytes` in your configuration now takes effect** for files coming in from the drop folder. It was read by nothing, so raising it changed nothing.

## 1.1.0 (2026-12-29)

Nothing to do beyond the usual upgrade.

**Added**

- **A work can have several images and several videos.** On a profile's entry form, the image and video pickers now take more than one file (ctrl-click, or cmd-click on a Mac). Each video becomes its own entry on the record, with its duration read from its own file and the same upload date.
- **A new work's images are recorded the way its videos are**: each is its own entry, with the file, a title taken from the file name, and the date it was added, which is what cwva-py orders a work's images by, newest first. Existing works keep their images as they are, and an image added to one in Edit Record arrives in the new form, so a work can hold both. Entities' images are unchanged.
- **Edit Record shows every image and every video** a work has, each with its own picker and a choice to remove it, plus one more picker to add another. Each video has its own description box.

**Changed**

- **A typed video description or duration is refused when several videos are chosen**, because it would describe each of them with words meant for one. Leave them empty: durations are read from the files, and each video can be described in Edit Record.

**Fixed**

- **Edit Record no longer drops a work's second video.** It showed only the first, so changing the video on a record that had two (one loaded with Load TTL, say) kept only one.

## 1.0.13 (2026-12-18)

Nothing to do beyond the usual upgrade.

**Changed**

- **Thumbnails in the Storage and Register reports** are the ones a record states (`schema:thumbnailUrl`), or else the image itself, shown small. Before, a thumbnail address was made by changing `/images/` to `/thumbnails/` in the image's address, which names nothing the record says.

**Fixed**

- **Records, profiles, tags and files are now found by their whole address**, never by its last part or by a file name. Each lookup was right while every record shared one address base, and would have picked the wrong thing once a second one appeared: a class called `Watercolor` from another vocabulary counted as a work; an image's brand could come from a different profile whose address ended the same way; Supersede's check page could show the wrong record for a tag; the provenance check accepted a file named after a work without reading what it held; and a document, photo or tag elsewhere with the same name as one of yours was treated as yours.

## 1.0.12 (2026-12-18)

Nothing to do beyond the usual upgrade.

**Added**

- **Load TTL brings in the photos its files cite.** To add a pigment, put the updated vocabulary file in the staging folder and the swatch photo in the drop folder, under exactly the name the Turtle gives it. The page shows the photo beside the term that cites it, and both go in together as drafts. The photo is copied; the drop folder keeps its own.

**Changed**

- **Load TTL refuses a file that newly cites a photo it cannot find**, and says which file comes close when one does. Before, such a vocabulary file loaded and passed the checks, and its picture was missing once published. It also refuses a photo the collection already has under another name, and two terms in a file citing the same picture.

**Fixed**

- **A draft now includes the photos and documents it cites.** Drafts listed a photo apart from its record, under "Not attributable to a record", and Discard draft left it behind to go out with the next distribution. The photo is now named beside its record and discarded with it, unless another draft cites it too.

## 1.0.11 (2026-12-14)

Nothing to do beyond the usual upgrade. The notice on a superseded record's page needs cwva-py 5.2.1; with an earlier cwva-py the same facts appear as ordinary rows, and nothing else changes.

**Added**

- **Supersede Entity**, a new hub card. When a document is revised after its entity has been through DTS, make a new entity from the revised document and supersede the old one with it. The old entity is kept, marked deprecated, with a history note and a link to its replacement, so nothing that cites it breaks and its published page tells a reader where the current version is. Nothing is deleted. Entities only: a revised work is an edit.
- **Supersede shows both records in full before anything is written**: title, document, date, DTS status, the work each is tagged to, and the whole record, with the words that differ between the two titles highlighted. It warns when the titles are identical, and refuses if either record changed after you checked it.

**Changed**

- A superseded entity is left out of the DTS queues, the workflow board's criticism and DTS steps, and the "pending concept extraction" list. Edit Record still lists it, marked "(superseded)".

## 1.0.10 (2026-12-08)

**Requires cwva-py 5.2.0 or later.** Upgrade cwva-py first, then the dashboard (see [Troubleshooting and upgrading](docs/about/troubleshooting.md#upgrading)).

**Changed**

- **Monitoring sends its token only in a request header.** cwva-py 5.2.0 accepts it nowhere else, and a header stays out of the server's log. With cwva-py 5.1.x, Monitoring would answer "unauthorized".
- **A collection under your own domain displays completely** in cwva-py 5.2.0, so the warnings about nearly empty pages are gone from Installing, Configuration and Troubleshooting.

**Tests**

- The `domain` rule shared with cwva-py (`tests/shared/domain.json`) runs in both projects.

## 1.0.9 (2026-12-08)

Nothing to do beyond the usual upgrade.

**Fixed**

- **On an installation with an environment banner, the hub's first card showed the banner** in place of the Workflows card (from 1.0.8, which fills that card in after the hub appears).

## 1.0.8 (2026-12-08)

Nothing to do beyond the usual upgrade.

**Fixed**

- **The hub and the Workflows page were slow** (5 to 8 seconds on a full collection), because every visit worked out the whole workflow board again. The board's queries are now kept until a record file changes, and a query that two workflows share runs once. The hub no longer waits for the board at all: it appears at once and its Workflows card fills in a moment later.

## 1.0.7 (2026-12-07)

Nothing to do beyond the usual upgrade.

**Fixed**

- **The hub (Content) was slow to open**, because two cards re-read every record on each visit. Their answers are now kept until a record file changes, so an unchanged collection opens the hub in a fraction of a second, and a change still shows at once.

**Added**

- The audit log records how long each tool call took (`elapsed_ms`), so a slow page can be traced to the call behind it.

## 1.0.6 (2026-12-04)

Fixes for a fresh install, found by installing both projects from scratch. If an existing installation works, nothing changes for it; upgrading is still recommended, and `pip install -e .` picks up the corrected dependencies.

**Fixed**

- **Every page answered "Internal Server Error" on a fresh install.** FastAPI 0.142 and later fail with the current OpenTelemetry library on every request. The dashboard now requires a FastAPI below 0.142 until that is fixed upstream.
- **No new work could be published on a fresh install**: the `qrcode` package, which makes the QR code every work cites, was never listed as a dependency, so the QR image was never made and the check before publishing refused the work.
- **Copying an example configuration**, as Installing says (`cp config/examples/folder.rson config/config.rson`), left it pointing at a base file that was not there. It now finds `base.rson` from either place.
- **The first sync of a completely empty collection** stopped with "nothing to commit" before fetching the ontology and thesaurus. It now records an empty starting point and continues.

**Documentation**

- The README and *What the dashboard is* say plainly that every CWVA deployment should pair cwva-py with the dashboard.

## 1.0.5 (2026-12-02)

Fixes from a review of how the dashboard and cwva-py work together. cwva-py 5.1.8 is now the minimum; 5.1.9 is recommended, and the dashboard uses what it adds when it is there.

**Fixed**

- **Edit Record ignored a change that only removed spaces around a label**, so a stored trailing space could not be deleted: the edit was saved and distributed with the old label. A label is now compared exactly.
- **A Monitoring target for the retired Groovy server** is left off Monitoring with a console message, rather than accepted.
- **Labels follow one rule, the same as cwva-py's**: 1 to 100 characters, not beginning or ending with a space, no `<`, no line breaks. Every form, Edit Record, Load TTL and the concepts the AI proposes apply it; a label the dashboard builds itself, such as a criticism's, is shortened to fit.
- **A value containing `#`** (a secrets phrase, a URL with a fragment) is read whole in configuration files; it used to be cut off as a comment.
- **Monitoring** sends its token in a request header, so it stays out of cwva-py's log, and shows "a refresh is already in progress" as such instead of as a failure.
- **The cwva-py view** asks cwva-py to listen on this computer only, shows provenance (cwva-py 5.1.9 loads it only there), and no longer fails to start on a new collection that is missing a folder.
- **A configuration whose folder map leaves out a kind** is refused at start, naming the missing ones; the missing kind used to land where cwva-py never looks.
- The dashboard answers only on its own port as well as only to `localhost`.

## 1.0.4 (2026-12-02)

A security fix. Nothing to do beyond the usual upgrade, unless you reach the dashboard under a name other than `localhost`: then list that name in `allowed_hosts` (see [Configuration](docs/about/configuration.md)).

**Fixed**

- **Other web pages could make the dashboard act.** Any page open in the same browser could send it requests: write files into the sandbox, refresh it (discarding drafts), or delete records as drafts. It could not approve a distribution, but a file it planted would go out with your next approval. The dashboard now refuses requests sent from another site, including from the cwva-py view, and takes tool calls only as JSON.
- **A page could read the dashboard through a name that points at your computer** (DNS rebinding). The dashboard now answers only to `localhost`, `127.0.0.1` and `[::1]`, and to names you list in `allowed_hosts`.
- `/api/refresh` answers only POST. As a GET, an image on any page could trigger it.

## 1.0.3 (2026-11-29)

Nothing to do beyond the usual upgrade.

**Added**

- **Delete Record**, under Content: find records in the data folder, see every statement elsewhere that still cites or describes them, and delete them as a draft only when there are none. Several can go together. Preview Staged then lists each file the distribution deletes, and Discard puts them back.
- **Load TTL**, an optional card under Content › Immediate Actions for records written by hand. It checks every `.ttl` file in a staging folder before loading any, copies them into the sandbox as drafts for the usual review, and moves the originals to `loaded/` in the same folder. Off unless `ttl_load.path` is set; see `docs/OPERATIONS.md`.

**Fixed**

- **Preview Staged names the files it deletes.** It gave only a count.
- `scripts/migrate_dts_vocabulary.py` declares `the:srcEntity` with the range `rdfs:Resource`, as the distributed ontology now does, so rerunning it no longer restores `the:Entity`.

## 1.0.2 (2026-11-25)

If the dashboard now refuses to start because of `domain`, the message says what to write. If you already made records under that domain, ask for help before changing it.

**Fixed**

- **Installing.** The step that installed cwva-py with `pip` failed and was never needed; it is gone. cwva-py gets a `.venv` of its own, which the cwva-py view uses. If you have none, see [Installing](docs/about/installing.md#1-get-the-code).
- **The sample collection** is now unpacked from the zip cwva-py ships; the old command copied a folder that is not there. It needs cwva-py 5.1.6 for its works to show in the gallery.
- **An unusable `domain` is refused** when the dashboard starts: no `http://`, a path, capital letters, and the like. Records made under one are very hard to correct.
- **A shared background picked under your own domain** was recorded as one of your own records, which does not exist. The picker now names the record it shows.

**Known limit**

- cwva-py before 5.2.0 shows records under your own domain with most of their page missing. The records themselves are correct.

**Documentation**

- Hand-written works need `vad:CreativeWork` beside their own type to appear in cwva-py's gallery.

## 1.0.1 (2026-11-25)

Nothing to do beyond the usual upgrade.

**Fixed**

- **Annotating the wrong work.** The workflow board's Annotate link named no work, and the Annotate page then opened on the first work by title, so saving could rewrite that work's paints and techniques. The board's links now carry their work, and Annotate with no work named asks you to choose one and refuses until you do.
- **A criticism labelled with another work's title.** Naming the right work when generating an entity from a criticism corrected its tag but not its label. The label now follows the work you name.
- **A recording lost on restart.** A recorded session was held only in memory. Each step is now saved as it happens, and the dashboard resumes an open recording when it starts.

**Documentation**

- The assistant guide is now [START_HERE.md](START_HERE.md), at the top of the repository.
- The design and planning notes left the repository; the reference documents that remain are in `docs/`.

## 1.0.0 (2026-11-22)

The first public release.
