import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Optional

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# -------- Template: Presta 94207 (2" x 4", 10 per sheet) --------
PAGE_W, PAGE_H = letter

LABEL_W = 4.0 * 72
LABEL_H = 2.0 * 72

MARGIN_LEFT_RIGHT = 0.156 * 72
MARGIN_TOP_BOTTOM = 0.5 * 72

COLS = 2
ROWS = 5

GAP_X = (PAGE_W - (2 * MARGIN_LEFT_RIGHT) - (COLS * LABEL_W)) / (COLS - 1)
GAP_Y = (PAGE_H - (2 * MARGIN_TOP_BOTTOM) - (ROWS * LABEL_H)) / (ROWS - 1)

PAD = 6

# Sizes
TITLE_SIZE = 12
META_SIZE = 7
HEADER_SIZE = 8
ROW_SIZE = 8
BPM_TEXT_SIZE = 7  # printed inside BPM box

# Rules
MAX_TRACKS_PER_RELEASE = 8
ROWS_PER_LABEL = 8
ROW_H = 10

# Column widths: [Pos | Track | BPM | Rating]
COL_POS = 34
COL_BPM = 34
COL_RATING = 44
COL_TITLE = int(LABEL_W - (PAD * 2) - COL_POS - COL_BPM - COL_RATING)

# Handwriting boxes
BPM_BOX_W = 28
RATING_BOX_W = 28
BOX_H = 10

# Remove Discogs suffixes like "Artist (2)"
SUFFIX_RE = re.compile(r"\s+\(\d+\)\s*$", re.IGNORECASE)

VARIOUS_SET = {"various", "various artists"}
UNKNOWN_SET = {"unknown", "unknown artist"}


def normalize_text(s: str) -> str:
    return unicodedata.normalize("NFC", (s or "").strip())


def clean_discogs_name(s: str) -> str:
    s = normalize_text(s)
    if not s:
        return ""
    return SUFFIX_RE.sub("", s).strip()


def is_various_or_unknown(artist_clean: str) -> bool:
    a = (artist_clean or "").strip().lower()
    return a in VARIOUS_SET or a in UNKNOWN_SET


def find_unicode_font() -> Optional[tuple[str, str]]:
    candidates = [
        "/Library/Fonts/NotoSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/NotoSans-Regular.ttf",
        "/Library/Fonts/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/DejaVu Sans.ttf",
        "/Library/Fonts/Arial Unicode MS.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    bold_candidates = [
        "/Library/Fonts/NotoSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/NotoSans-Bold.ttf",
        "/Library/Fonts/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/DejaVu Sans Bold.ttf",
    ]

    reg_path = next((p for p in candidates if Path(p).exists()), None)
    if not reg_path:
        return None

    reg_name = "LabelFont"
    pdfmetrics.registerFont(TTFont(reg_name, reg_path))

    bold_path = next((p for p in bold_candidates if Path(p).exists()), None)
    if bold_path:
        bold_name = "LabelFont-Bold"
        pdfmetrics.registerFont(TTFont(bold_name, bold_path))
    else:
        bold_name = reg_name

    return reg_name, bold_name


_unicode = find_unicode_font()
if _unicode:
    BODY_FONT, TITLE_FONT = _unicode[0], _unicode[1]
else:
    BODY_FONT, TITLE_FONT = "Helvetica", "Helvetica-Bold"


def clamp_text(text: str, font: str, size: int, max_w: float) -> str:
    text = normalize_text(text)
    if stringWidth(text, font, size) <= max_w:
        return text
    ell = "…"
    lo, hi = 0, len(text)
    best = ""
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = text[:mid].rstrip() + ell
        if stringWidth(candidate, font, size) <= max_w:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best or ell


def wrap_text(text: str, font: str, size: int, max_w: float, max_lines: int = 2) -> list[str]:
    text = normalize_text(text)
    words = text.split()
    if not words:
        return [""]

    lines = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        if stringWidth(test, font, size) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break

    if len(lines) < max_lines and cur:
        lines.append(cur)

    consumed = " ".join(lines).split()
    if len(consumed) < len(words):
        lines[-1] = clamp_text(lines[-1], font, size, max_w)

    return lines[:max_lines]


def iter_label_positions():
    for r in range(ROWS):
        y = PAGE_H - MARGIN_TOP_BOTTOM - LABEL_H - (r * (LABEL_H + GAP_Y))
        for ccol in range(COLS):
            x = MARGIN_LEFT_RIGHT + (ccol * (LABEL_W + GAP_X))
            yield x, y


def draw_headers(c: canvas.Canvas, inner_x: float, inner_w: float,
                 table_top: float, x_pos: float, x_track: float, x_bpm: float, x_rating: float) -> float:
    c.setLineWidth(0.5)
    c.line(inner_x, table_top, inner_x + inner_w, table_top)

    c.setFont(BODY_FONT, HEADER_SIZE)
    header_y = table_top - 12
    c.drawString(x_pos, header_y, "Pos")
    c.drawString(x_track, header_y, "Track")
    c.drawString(x_bpm, header_y, "BPM")
    c.drawString(x_rating, header_y, "Rating")
    c.line(inner_x, header_y - 4, inner_x + inner_w, header_y - 4)
    return header_y


def build_meta_line(artist_clean: str, label_clean: str, release_id: str) -> str:
    # If artist is Various/Unknown: omit artist and start with label.
    if is_various_or_unknown(artist_clean) or not artist_clean:
        return f"Label: {label_clean} // ID: {release_id}"
    return f"Artist: {artist_clean} // Label: {label_clean} // ID: {release_id}"


def fmt_bpm(val: str) -> str:
    """
    Format bpm nicely: '124.0' -> '124', '124.56' -> '124.6'
    """
    s = (val or "").strip()
    if not s:
        return ""
    try:
        f = float(s)
        if abs(f - round(f)) < 0.01:
            return str(int(round(f)))
        return f"{f:.1f}".rstrip("0").rstrip(".")
    except Exception:
        return s


def draw_label(c: canvas.Canvas, x: float, y: float,
               album_title: str, artist: str, label: str, release_id: str, tracks: list[dict]):
    inner_x = x + PAD
    inner_w = LABEL_W - PAD * 2

    # Column anchors
    x_pos = inner_x
    x_track = inner_x + COL_POS
    x_bpm = x_track + COL_TITLE
    x_rating = x_bpm + COL_BPM

    # Title (wrap to 2 lines)
    c.setFont(TITLE_FONT, TITLE_SIZE)
    title_lines = wrap_text(clean_discogs_name(album_title), TITLE_FONT, TITLE_SIZE, inner_w, max_lines=2)

    title_top_y = y + LABEL_H - PAD - TITLE_SIZE
    for i, line in enumerate(title_lines):
        c.drawCentredString(x + LABEL_W / 2, title_top_y - (i * (TITLE_SIZE + 1)), line)

    title_block_h = len(title_lines) * (TITLE_SIZE + 1)

    # Meta line BELOW title
    artist_clean = clean_discogs_name(artist)
    label_clean = clean_discogs_name(label)
    meta = build_meta_line(artist_clean, label_clean, release_id)
    meta = clamp_text(meta, BODY_FONT, META_SIZE, inner_w)

    meta_y = y + LABEL_H - PAD - title_block_h - 10
    c.setFont(BODY_FONT, META_SIZE)
    c.drawString(inner_x, meta_y, meta)

    # Headers below meta
    table_top = meta_y - 8
    header_y = draw_headers(c, inner_x, inner_w, table_top, x_pos, x_track, x_bpm, x_rating)

    # Rows
    start_y = header_y - 14

    for i in range(min(len(tracks), ROWS_PER_LABEL)):
        tr = tracks[i]
        ry = start_y - (i * ROW_H)

        pos = normalize_text((tr.get("track_position") or "").strip())
        name = normalize_text((tr.get("track_title") or "").strip())

        c.setFont(BODY_FONT, ROW_SIZE)
        c.drawString(x_pos, ry, clamp_text(pos, BODY_FONT, ROW_SIZE, COL_POS - 2))
        c.drawString(x_track, ry, clamp_text(name, BODY_FONT, ROW_SIZE, COL_TITLE - 4))

        # Boxes aligned to header anchors
        bpm_box_x = x_bpm
        bpm_box_y = ry - 2
        c.rect(bpm_box_x, bpm_box_y, BPM_BOX_W, BOX_H, stroke=1, fill=0)

        rating_box_x = x_rating
        rating_box_y = ry - 2
        c.rect(rating_box_x, rating_box_y, RATING_BOX_W, BOX_H, stroke=1, fill=0)

        # --- Print BPM if we have it ---
        bpm_val = tr.get("track_bpm") or tr.get("Track BPM") or tr.get("bpm") or ""
        bpm_txt = fmt_bpm(bpm_val)
        if bpm_txt:
            c.setFont(BODY_FONT, BPM_TEXT_SIZE)
            # center inside the BPM box
            c.drawCentredString(
                bpm_box_x + (BPM_BOX_W / 2),
                bpm_box_y + 2,   # slight vertical nudge
                bpm_txt
            )


def main():
    # Prefer BPM-enriched CSV if it exists
    src_with_bpm = Path("output/discogs_labels_with_bpm.csv")
    src_fallback = Path("output/discogs_labels_source.csv")
    src = src_with_bpm if src_with_bpm.exists() else src_fallback

    out = Path("output/presta_94207_labels.pdf")
    tmp = Path("output/presta_94207_labels.tmp.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)

    if not src.exists():
        raise SystemExit(f"Missing {src}. Run your Discogs export first.")

    by_release = defaultdict(list)
    meta = {}

    with src.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise SystemExit(f"No headers found in {src}")

        for row in reader:
            rid = (row.get("release_id") or "").strip()
            if not rid:
                continue

            by_release[rid].append(row)
            meta[rid] = {
                "album_title": row.get("album_title") or "Untitled",
                "artist": row.get("artist") or "",
                "label": row.get("label") or "",
                "release_id": rid,
            }

    # Build payloads and sort:
    # - If artist is Various/Unknown => sort by label
    # - else sort by artist
    payloads = []
    skipped = 0

    for rid, tracks in by_release.items():
        real_tracks = [
            t for t in tracks
            if (t.get("track_position") or "").strip() or (t.get("track_title") or "").strip()
        ]
        if real_tracks:
            tracks = real_tracks

        track_count = len([t for t in tracks if (t.get("track_title") or "").strip()])
        if track_count > MAX_TRACKS_PER_RELEASE:
            skipped += 1
            continue

        m = meta[rid]
        artist_clean = clean_discogs_name(m["artist"])
        label_clean = clean_discogs_name(m["label"])

        if is_various_or_unknown(artist_clean) or not artist_clean:
            sort_key = (label_clean or "").lower()
        else:
            sort_key = (artist_clean or "").lower()

        payloads.append((sort_key, m["album_title"], m["artist"], m["label"], m["release_id"], tracks))

    payloads.sort(key=lambda x: x[0])

    c = canvas.Canvas(str(tmp), pagesize=letter)

    pos_iter = iter_label_positions()
    printed = 0

    for _, album_title, artist, label, release_id, tracks in payloads:
        try:
            x, y = next(pos_iter)
        except StopIteration:
            c.showPage()
            pos_iter = iter_label_positions()
            x, y = next(pos_iter)

        draw_label(c, x, y, album_title, artist, label, release_id, tracks)
        printed += 1

    c.save()
    tmp.replace(out)

    print(f"Source CSV: {src}")
    print(f"Wrote: {out}")
    print(f"Printed labels: {printed}")
    print(f"Skipped releases (> {MAX_TRACKS_PER_RELEASE} tracks): {skipped}")
    if _unicode:
        print(f"Font: {BODY_FONT} (Unicode TTF)")
    else:
        print("Font: Helvetica (fallback)")


if __name__ == "__main__":
    main()
