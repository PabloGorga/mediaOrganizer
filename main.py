import os
import re
import json
import subprocess
from pathlib import Path
from shutil import move
from datetime import datetime
from PIL import Image
from PIL.ExifTags import TAGS
from mutagen import File as AudioFile


# --- Date Parsing Utility ---
def parse_date(value):
    """Try multiple formats, fallback to year-only."""
    if not value:
        return None
    formats = [
        '%Y:%m:%d %H:%M:%S',
        '%Y-%m-%d %H:%M:%S',
        '%Y:%m:%d',
        '%Y-%m-%d',
        '%Y%m%d_%H%M%S',
        '%Y%m%d',
        '%Y'
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(str(value).strip(), fmt)
            if fmt == '%Y':
                return datetime(dt.year, 1, 1)
            return dt
        except ValueError:
            continue
    return None


# --- Metadata extractors ---
def get_image_date(file_path):
    try:
        img = Image.open(file_path)
        exif_data = img._getexif()
        if not exif_data:
            return None
        for tag_id, value in exif_data.items():
            tag = TAGS.get(tag_id)
            if tag == "DateTimeOriginal":
                return parse_date(value)
    except:
        return None
    return None


def get_audio_date(file_path):
    try:
        audio = AudioFile(file_path)
        if audio and audio.tags:
            for tag in ['TDRC', 'TDAT', 'TORY', 'DATE', 'YEAR']:
                if tag in audio.tags:
                    val = audio.tags[tag]
                    if hasattr(val, 'text'):
                        val = val.text[0]
                    return parse_date(str(val))
    except:
        return None
    return None


def get_video_date(file_path):
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_entries',
             'format_tags=creation_time', str(file_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        data = json.loads(result.stdout)
        if 'format' in data and 'tags' in data['format'] and 'creation_time' in data['format']['tags']:
            date_str = data['format']['tags']['creation_time']
            date_str = date_str.split('.')[0].replace('T', ' ')
            return parse_date(date_str)
    except:
        return None
    return None


# --- Filename date detection ---
def get_date_from_filename(filename):
    """
    Try to detect dates in filenames like:
    IMG_20220315_102030.jpg
    VID-2020-12-31.mp4
    20210403_113355.jpg
    """
    name = os.path.basename(filename)
    patterns = [
        r'(\d{4})[-_]?(\d{2})[-_]?(\d{2})[T_ -]?(\d{2})?(\d{2})?(\d{2})?',  # flexible date/time patterns
    ]
    for pattern in patterns:
        match = re.search(pattern, name)
        if match:
            y, m, d, H, M, S = match.groups(default='00')
            try:
                return datetime(int(y), int(m), int(d), int(H), int(M), int(S))
            except:
                continue
    return None


# --- Unified date resolver ---
def get_file_date(file_path):
    ext = file_path.suffix.lower()

    # Step 1: Metadata by file type
    if ext in ['.jpg', '.jpeg', '.png', '.tiff', '.heic', '.webp']:
        date = get_image_date(file_path)
    elif ext in ['.mp3', '.flac', '.m4a', '.wav', '.aud']:
        date = get_audio_date(file_path)
    elif ext in ['.mp4', '.mov', '.avi', '.mkv', '.wmv', '.3gp']:
        date = get_video_date(file_path)
    else:
        date = None

    # Step 2: Filename pattern
    if not date:
        date = get_date_from_filename(file_path.name)

    # Step 3: Filesystem fallback (with caution)
    if not date:
        ts = file_path.stat().st_mtime
        candidate = datetime.fromtimestamp(ts)
        current_year = datetime.now().year
        if candidate.year != current_year:
            date = candidate
        else:
            date = None

    return date


# --- Organizer ---
def organize_media(root_dir):
    root = Path(root_dir)
    media_dir = root / "_Media"
    missing_dir = root / "_missingInfo"
    media_dir.mkdir(exist_ok=True)
    missing_dir.mkdir(exist_ok=True)

    for file_path in root.rglob('*.*'):
        if not file_path.is_file():
            continue

        date = get_file_date(file_path)

        if date:
            dest_dir = media_dir / date.strftime('%Y-%m-%d')
        else:
            # build missing info subfolder preserving structure
            rel_parent = file_path.parent.relative_to(root)
            dest_dir = missing_dir / rel_parent
            dest_dir.mkdir(parents=True, exist_ok=True)

        dest_dir.mkdir(exist_ok=True)
        target_path = dest_dir / file_path.name

        if target_path.exists():
            base, ext = os.path.splitext(file_path.name)
            counter = 1
            while target_path.exists():
                target_path = dest_dir / f"{base}_{counter}{ext}"
                counter += 1

        move(str(file_path), str(target_path))
        status = "Moved" if date else "Missing info"
        print(f"{status}: {file_path} -> {target_path}")


if __name__ == "__main__":
    organize_media("C:/path/to/your/media")
