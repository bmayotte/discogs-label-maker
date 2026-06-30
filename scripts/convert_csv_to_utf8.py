from pathlib import Path

SRC = Path("output/discogs_labels_source.csv")
DST = Path("output/discogs_labels_source.utf8.csv")

CANDIDATES = [
    "utf-8-sig",   # UTF-8 (with/without BOM)
    "utf-16",      # will auto-handle LE/BE if BOM exists
    "utf-16le",
    "utf-16be",
    "cp1252",      # Windows-1252
    "latin-1",     # ISO-8859-1 (never fails, last resort)
]

def main():
    data = SRC.read_bytes()

    for enc in CANDIDATES:
        try:
            text = data.decode(enc)  # strict by default
            # Quick sanity: should contain header delimiters and newlines
            if ("," not in text) or ("\n" not in text and "\r" not in text):
                # Could still be valid, but this is a good heuristic to avoid false positives
                pass
            DST.write_text(text, encoding="utf-8", newline="\n")
            print(f"Converted using {enc} -> UTF-8")
            print(f"Wrote: {DST}")
            return
        except UnicodeDecodeError:
            continue

    raise SystemExit("Could not decode file with common encodings. File may be corrupted or binary.")

if __name__ == "__main__":
    main()
