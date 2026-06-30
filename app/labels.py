"""
PDF label renderer — adapted from render_labels_presta_94207.py.
Now supports multiple Avery templates and includes genre/style info.
"""

import io
import re
import unicodedata
from pathlib import Path
from typing import Optional

from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.label_templates import get_template

SUFFIX_RE = re.compile(r"\s+\(\d+\)\s*$", re.IGNORECASE)
VARIOUS_SET = {"various", "various artists"}
UNKNOWN_SET = {"unknown", "unknown artist"}

PTS = 72  # points per inch


def _normalize(s: str) -> str:
    return unicodedata.normalize("NFC", (s or "").strip())


def _clean_name(s: str) -> str:
    s = _normalize(s)
    return SUFFIX_RE.sub("", s).strip() if s else ""


def _is_various(artist: str) -> bool:
    return (artist or "").strip().lower() in VARIOUS_SET | UNKNOWN_SET


def _find_fonts() -> tuple[str, str]:
    candidates = [
        "/Library/Fonts/NotoSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/NotoSans-Regular.ttf",
        "/Library/Fonts/DejaVuSans.ttf",
    ]
    bold_candidates = [
        "/Library/Fonts/NotoSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/NotoSans-Bold.ttf",
        "/Library/Fonts/DejaVuSans-Bold.ttf",
    ]

    reg = next((p for p in candidates if Path(p).exists()), None)
    if not reg:
        return "Helvetica", "Helvetica-Bold"

    try:
        pdfmetrics.registerFont(TTFont("LabelFont", reg))
    except Exception:
        return "Helvetica", "Helvetica-Bold"

    bold = next((p for p in bold_candidates if Path(p).exists()), None)
    if bold:
        try:
            pdfmetrics.registerFont(TTFont("LabelFont-Bold", bold))
            return "LabelFont", "LabelFont-Bold"
        except Exception:
            pass

    return "LabelFont", "LabelFont"


BODY_FONT, TITLE_FONT = _find_fonts()


def _clamp(text: str, font: str, size: float, max_w: float) -> str:
    text = _normalize(text)
    if stringWidth(text, font, size) <= max_w:
        return text
    ell = "…"
    lo, hi = 0, len(text)
    best = ell
    while lo <= hi:
        mid = (lo + hi) // 2
        c = text[:mid].rstrip() + ell
        if stringWidth(c, font, size) <= max_w:
            best = c
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def _wrap(text: str, font: str, size: float, max_w: float, max_lines: int = 2) -> list[str]:
    text = _normalize(text)
    words = text.split()
    if not words:
        return [""]
    lines, cur = [], ""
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
    if len(consumed) < len(words) and lines:
        lines[-1] = _clamp(lines[-1], font, size, max_w)
    return lines[:max_lines]


def _fmt_bpm(val) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    try:
        f = float(s)
        return str(int(round(f))) if abs(f - round(f)) < 0.01 else f"{f:.1f}"
    except Exception:
        return s


def _draw_label_standard(c: canvas.Canvas, x: float, y: float, label_w: float, label_h: float,
                         release: dict, max_tracks: int):
    """Draw a single label for standard 2"×4" or larger templates."""
    pad = 6
    inner_x = x + pad
    inner_w = label_w - pad * 2

    title = _clean_name(release.get("title", ""))
    artist = _clean_name(release.get("artist", ""))
    label_name = _clean_name(release.get("label", ""))
    rid = release.get("release_id", "")
    genres = release.get("genres", [])
    styles = release.get("styles", [])
    tracks = release.get("tracklist", [])

    # Title
    title_size = min(12, max(8, int(label_h / 14)))
    c.setFont(TITLE_FONT, title_size)
    title_lines = _wrap(title, TITLE_FONT, title_size, inner_w, max_lines=2)
    title_top = y + label_h - pad - title_size
    for i, line in enumerate(title_lines):
        c.drawCentredString(x + label_w / 2, title_top - i * (title_size + 1), line)
    title_block = len(title_lines) * (title_size + 1)

    # Meta line: artist // label // ID
    meta_size = max(5, min(7, int(label_h / 22)))
    if _is_various(artist) or not artist:
        meta = f"Label: {label_name} // ID: {rid}"
    else:
        meta = f"Artist: {artist} // Label: {label_name} // ID: {rid}"
    meta_y = y + label_h - pad - title_block - 10
    c.setFont(BODY_FONT, meta_size)
    c.drawString(inner_x, meta_y, _clamp(meta, BODY_FONT, meta_size, inner_w))

    # Genre/style line
    genre_str = ", ".join(genres[:3] + styles[:2])
    if genre_str:
        genre_y = meta_y - (meta_size + 3)
        c.setFont(BODY_FONT, meta_size)
        c.drawString(inner_x, genre_y, _clamp(f"Genre: {genre_str}", BODY_FONT, meta_size, inner_w))
        table_top = genre_y - 6
    else:
        table_top = meta_y - 8

    # Track table
    row_size = max(5, min(8, int(label_h / 20)))
    row_h = row_size + 2

    col_pos_w = 24
    col_len_w = 26
    col_bpm_w = 26
    col_rating_w = 26
    col_notes_w = 50
    col_title_w = inner_w - col_pos_w - col_len_w - col_bpm_w - col_rating_w - col_notes_w

    x_pos = inner_x
    x_track = inner_x + col_pos_w
    x_len = x_track + col_title_w
    x_bpm = x_len + col_len_w
    x_rating = x_bpm + col_bpm_w
    x_notes = x_rating + col_rating_w

    # Header line
    c.setLineWidth(0.5)
    c.line(inner_x, table_top, inner_x + inner_w, table_top)
    header_size = max(5, min(8, int(label_h / 20)))
    c.setFont(BODY_FONT, header_size)
    header_y = table_top - (header_size + 2)
    c.drawString(x_pos, header_y, "Pos")
    c.drawString(x_track, header_y, "Track")
    c.drawString(x_len, header_y, "Len")
    c.drawString(x_bpm, header_y, "BPM")
    c.drawString(x_rating, header_y, "Rtg")
    c.drawString(x_notes, header_y, "Notes")
    c.line(inner_x, header_y - 3, inner_x + inner_w, header_y - 3)

    start_y = header_y - (row_h + 4)
    box_w = 20
    box_h = row_h

    for i in range(min(len(tracks), max_tracks)):
        tr = tracks[i]
        ry = start_y - i * row_h

        if ry < y + pad:
            break

        pos = _normalize(tr.get("position", ""))
        name = _normalize(tr.get("title", ""))
        duration = _normalize(tr.get("duration", ""))

        c.setFont(BODY_FONT, row_size)
        c.drawString(x_pos, ry, _clamp(pos, BODY_FONT, row_size, col_pos_w - 2))
        c.drawString(x_track, ry, _clamp(name, BODY_FONT, row_size, col_title_w - 4))

        # Duration text
        if duration:
            c.setFont(BODY_FONT, max(5, row_size - 1))
            c.drawString(x_len, ry, _clamp(duration, BODY_FONT, max(5, row_size - 1), col_len_w - 2))

        # BPM box
        c.rect(x_bpm, ry - 2, box_w, box_h, stroke=1, fill=0)
        bpm_val = tr.get("bpm", "")
        bpm_txt = _fmt_bpm(bpm_val)
        if bpm_txt:
            c.setFont(BODY_FONT, max(5, row_size - 1))
            c.drawCentredString(x_bpm + box_w / 2, ry, bpm_txt)

        # Rating box
        c.rect(x_rating, ry - 2, box_w, box_h, stroke=1, fill=0)
        rating_val = (tr.get("rating") or "").strip()
        if rating_val:
            c.setFont(BODY_FONT, max(5, row_size - 1))
            c.drawCentredString(x_rating + box_w / 2, ry, _clamp(rating_val, BODY_FONT, max(5, row_size - 1), box_w - 2))

        # Notes — plain text, no box
        notes_val = (tr.get("notes") or "").strip()
        if notes_val:
            notes_size = max(4, row_size - 2)
            c.setFont(BODY_FONT, notes_size)
            c.drawString(x_notes, ry, _clamp(notes_val, BODY_FONT, notes_size, col_notes_w - 2))


def _draw_label_compact(c: canvas.Canvas, x: float, y: float, label_w: float, label_h: float,
                        release: dict, max_tracks: int):
    """Draw a compact label for small templates like Avery 5160."""
    pad = 3
    inner_x = x + pad
    inner_w = label_w - pad * 2

    title = _clean_name(release.get("title", ""))
    artist = _clean_name(release.get("artist", ""))
    genres = release.get("genres", [])
    tracks = release.get("tracklist", [])

    # Title — single line, 8pt
    c.setFont(TITLE_FONT, 8)
    c.drawString(inner_x, y + label_h - pad - 8, _clamp(title, TITLE_FONT, 8, inner_w))

    # Artist + genre — single line, 6pt
    info = artist
    if genres:
        info += f" [{', '.join(genres[:2])}]"
    c.setFont(BODY_FONT, 6)
    c.drawString(inner_x, y + label_h - pad - 17, _clamp(info, BODY_FONT, 6, inner_w))

    # Tracks — compact list
    ty = y + label_h - pad - 27
    for i in range(min(len(tracks), max_tracks)):
        tr = tracks[i]
        if ty < y + pad:
            break
        duration = (tr.get("duration") or "").strip()
        line = f"{tr.get('position', '')} {tr.get('title', '')}"
        if duration:
            line += f" ({duration})"
        c.setFont(BODY_FONT, 5.5)
        c.drawString(inner_x, ty, _clamp(line, BODY_FONT, 5.5, inner_w))
        ty -= 7


def generate_labels_pdf(releases: list[dict], template_id: str) -> bytes:
    """
    Generate a PDF of labels for the given releases.
    Returns PDF bytes.
    """
    tmpl = get_template(template_id)
    page_w, page_h = letter  # all templates use letter for now

    label_w = tmpl["label_w"] * PTS
    label_h = tmpl["label_h"] * PTS
    cols = tmpl["cols"]
    rows = tmpl["rows"]
    margin_lr = tmpl["margin_left_right"] * PTS
    margin_tb = tmpl["margin_top_bottom"] * PTS
    max_tracks = tmpl["max_tracks"]

    gap_x = (page_w - 2 * margin_lr - cols * label_w) / max(cols - 1, 1)
    gap_y = (page_h - 2 * margin_tb - rows * label_h) / max(rows - 1, 1)

    is_compact = label_h < 1.5 * PTS  # less than 1.5 inches tall

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)

    def label_positions():
        for r in range(rows):
            ly = page_h - margin_tb - label_h - r * (label_h + gap_y)
            for col in range(cols):
                lx = margin_lr + col * (label_w + gap_x)
                yield lx, ly

    pos_iter = label_positions()

    for release in releases:
        try:
            lx, ly = next(pos_iter)
        except StopIteration:
            c.showPage()
            pos_iter = label_positions()
            lx, ly = next(pos_iter)

        if is_compact:
            _draw_label_compact(c, lx, ly, label_w, label_h, release, max_tracks)
        else:
            _draw_label_standard(c, lx, ly, label_w, label_h, release, max_tracks)

    c.save()
    return buf.getvalue()
