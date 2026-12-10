"""Captions of recorded lectures: an index file and one subtitle file per recording.

`index.csv` has a row per recording, with the columns Week, Lecture, Title, Caption file and
Panopto link, and optionally Week title. Rows with the same week and lecture make one block.

The transcript is marked about once a minute, so that drafting can say where each objective is
taught. The model names a marker; the link and time come from here. Like any upload, nothing here
writes to disk or logs any of the content.
"""

import csv
import io
import re
from dataclasses import dataclass, field

INDEX = "index.csv"
COLUMNS = ("Week", "Lecture", "Title", "Caption file", "Panopto link")
MARKER_SECONDS = 60
# A two-hour lecture is about 100 KB. This stays well under the model's higher price.
MAX_TEXT_BYTES = 120_000
MIN_WORDS = 50
MOST_LECTURES = 60

# Only Panopto's viewer: these links are shown to students.
_PANOPTO = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.panopto\.(?:eu|com)/Panopto/Pages/Viewer\.aspx"
                      r"\?id=[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_TIMES = re.compile(r"(\d+):(\d\d):(\d\d)[,.]\d+\s*-->")
MARKER = re.compile(r"\[#\d+\]")


class CaptionError(Exception):
    """The message is shown to the creator, so it must never include file content."""


@dataclass
class Lecture:
    week: int
    number: int
    title: str
    week_title: str
    text: str = ""
    # For marker n (from 1), at n - 1: [link, time label].
    moments: list = field(default_factory=list)


def read(files):
    """`files` maps each uploaded name to its bytes. Returns the lectures and notes on any left out."""
    index = next((data for name, data in files.items() if name.lower() == INDEX), None)
    if index is None:
        raise CaptionError("There is no index.csv among the files.")
    rows = _rows(index)

    grouped = {}
    for row in rows:
        grouped.setdefault((row["week"], row["number"]), []).append(row)
    if len(grouped) > MOST_LECTURES:
        raise CaptionError(f"At most {MOST_LECTURES} lectures can be imported at once.")

    lectures, left_out = [], []
    for (week, number), parts in grouped.items():
        name = f"Week {week}, lecture {number}"
        recordings = [p for p in parts if p["file"]]
        if not recordings:
            left_out.append(f"{name}: no recording.")
            continue
        if any(p["file"] not in files for p in recordings):
            left_out.append(f"{name}: a caption file named in index.csv was not chosen.")
            continue
        if not all(_PANOPTO.fullmatch(p["link"]) for p in recordings):
            left_out.append(f"{name}: its link is not a Panopto viewer link.")
            continue
        lecture = Lecture(week, number, _title(number, parts), parts[0]["week_title"])
        _transcribe(lecture, [(p["link"], files[p["file"]]) for p in recordings])
        if len(lecture.text.split()) < MIN_WORDS:
            left_out.append(f"{name}: hardly any captions.")
        elif len(lecture.text.encode()) > MAX_TEXT_BYTES:
            left_out.append(f"{name}: too long for one block.")
        else:
            lectures.append(lecture)
    if not lectures:
        raise CaptionError("No lecture could be imported. " + " ".join(left_out[:5]))
    return lectures, left_out


def _rows(data):
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        if not set(COLUMNS) <= set(reader.fieldnames or ()):
            raise CaptionError("index.csv needs the columns " + ", ".join(COLUMNS) + ".")
        rows = []
        for row in reader:
            value = {key: (row.get(key) or "").strip() for key in (*COLUMNS, "Week title")}
            week, number = int(value["Week"]), int(value["Lecture"])
            if not (0 <= week <= 60 and 0 <= number <= 200):
                raise ValueError
            rows.append({"week": week, "number": number, "title": value["Title"], "file": value["Caption file"],
                         "link": value["Panopto link"], "week_title": value["Week title"][:120]})
    except (UnicodeDecodeError, ValueError, csv.Error):
        raise CaptionError("index.csv could not be read. Week and Lecture must be whole numbers.") from None
    return rows


def _title(number, parts):
    """Without a lecturer's initials or "Part 1", and naming each topic once."""
    topics = []
    for part in parts:
        topic = re.sub(r"\s*\([A-Z]{2,4}\)\s*$", "", part["title"])
        topic = re.sub(r"^Part\s+\d+\s+", "", topic).strip()
        if topic and topic not in topics:
            topics.append(topic)
    named = "; ".join(topics)
    return (f"Lecture {number}: {named}" if named else f"Lecture {number}")[:200]


def _transcribe(lecture, recordings):
    pieces = []
    for part, (link, data) in enumerate(recordings, start=1):
        due = 0
        for block in re.split(r"\n\s*\n", data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")):
            lines = block.strip().split("\n")
            at = next((i for i, line in enumerate(lines) if _TIMES.search(line)), None)
            if at is None:
                continue
            hours, minutes, seconds = map(int, _TIMES.search(lines[at]).groups())
            start = hours * 3600 + minutes * 60 + seconds
            # Nothing said may pass for a marker.
            words = MARKER.sub("", " ".join(line.strip() for line in lines[at + 1:] if line.strip()))
            if not words:
                continue
            if start >= due:
                clock = f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"
                label = f"part {part}, {clock}" if len(recordings) > 1 else clock
                lecture.moments.append([f"{link}&start={start}", label])
                pieces.append(f"\n[#{len(lecture.moments)}]")
                due = start + MARKER_SECONDS
            pieces.append(words)
    lecture.text = " ".join(pieces).strip()
