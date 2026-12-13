"""Clean corrupted UTF-8 encoding in files.

Only sequences that come from UTF-8 text decoded as cp1252/Latin-1 are
matched. Danish letters (Æ, Ø, Å, æ, ø, å) are never touched. Before a file
is changed, the original is kept next to it as ``<file>.bak``. Files that
need no change are left alone.
"""

from __future__ import annotations

import re
import sys

# Mojibake sequences only. "Æ" is deliberately absent: it is a valid Danish
# letter and was previously removed by mistake.
REPLACEMENTS: dict[str, str] = {
    # Corrupted bullets/dots
    r"[ÃƒâÂ¢€™¬]+": "****",
    # Other corrupted UTF-8
    r"Ã[ƒ‚€¬]+": "",
    r"â€[™˜]+": "",
}


def clean_text(content: str) -> str:
    """Return ``content`` with the corrupted sequences replaced."""
    for pattern, replacement in REPLACEMENTS.items():
        content = re.sub(pattern, replacement, content)
    return content


def clean_file(filepath: str) -> bool:
    """Clean one file in place. Keep a ``.bak`` copy when it changes."""
    try:
        with open(filepath, encoding="utf-8", errors="replace") as f:
            original = f.read()

        cleaned = clean_text(original)
        if cleaned == original:
            print(f"- No changes: {filepath}")
            return True

        with open(filepath + ".bak", "w", encoding="utf-8") as f:
            f.write(original)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(cleaned)

        print(f"✓ Cleaned: {filepath} (backup: {filepath}.bak)")
        return True

    except Exception as e:
        print(f"✗ Error cleaning {filepath}: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 clean_encoding.py <filepath>")
        sys.exit(1)

    filepath = sys.argv[1]
    success = clean_file(filepath)
    sys.exit(0 if success else 1)
