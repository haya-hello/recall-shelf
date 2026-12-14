"""Local, bounded recall for an explicitly selected private directory."""

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile


KINDS = ("decision", "project", "principle", "procedure", "case", "tool", "template", "preference")
SOURCES = ("confirmed", "observed", "reference", "inferred")
STATES = ("draft", "active", "retired")
MARKER = ".recall-shelf"
VERSION = "recall-shelf/1\n"
FIELDS = {"id", "kind", "source", "title", "tags", "project", "status", "until", "created", "updated"}
SECRET = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}"
                    r"""|(?:password|api[_-]?key|token|secret)["']?\s*[:=]\s*\S+|bearer\s+\S{8,}""", re.I)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def slug(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value)
            and len(value) <= 64 and not re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", value),
            "Expected a portable lowercase slug (1-64 characters).")
    return value


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def today():
    return datetime.now(timezone.utc).date().isoformat()


def plain(path):
    # 同时拒绝 Windows 重解析点。 Reject Windows reparse points as well as links.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024,
            "Links and reparse points are not supported.")
    require(stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
            "Expected a regular file or directory.")


def location(value):
    path = Path(value).expanduser()
    require(path.is_absolute() and ".." not in path.parts, "Choose an absolute private path.")
    for part in [*reversed(path.parents), path]:
        plain(part)
        require(not os.path.lexists(part / ".git"), "Keep the store outside Git worktrees.")
    path = path.resolve()
    require(not path.is_relative_to(Path(__file__).resolve().parents[1]),
            "Keep the store outside the installed skill.")
    return path


def replace(path, text):
    plain(path)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False,
                                     encoding="utf-8", newline="\n") as stream:
        tmp = Path(stream.name)
        stream.write(text)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def session(root, command):
    if command == "init":
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(not any(root.iterdir()), "Initialization requires an empty directory.")
    else:
        plain(root / MARKER)
        require((root / MARKER).read_text(encoding="utf-8") == VERSION, "Unknown store version.")
    lock = root / ".lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError("Store busy. Check for an interrupted command before clearing .lock.") from None
    try:
        for name in ("cards", "manifest.json", "index.md", "audit.jsonl", ".gitignore", MARKER):
            plain(root / name)
            if name != "cards":
                require(not (root / name).is_dir(), "Expected a store file, found a directory.")
        if command == "init":
            (root / "cards").mkdir(mode=0o700)
            replace(root / ".gitignore", "*\n")
            replace(root / MARKER, VERSION)
        require((root / "cards").is_dir(), "Missing cards directory.")
        require((root / ".gitignore").read_text(encoding="utf-8").strip() == "*",
                "Restore the private store's wildcard .gitignore.")
        yield
    finally:
        lock.rmdir()


def validate(note):
    require(isinstance(note, dict) and set(note) == FIELDS, "Invalid card fields.")
    slug(note["id"])
    if note["project"] is not None:
        slug(note["project"])
    require(note["kind"] in KINDS and note["source"] in SOURCES and note["status"] in STATES,
            "Invalid kind, source or status.")
    require(note["status"] != "active" or note["source"] != "inferred",
            "Record confirmed evidence in a new card before activating an inference.")
    tags = note["tags"]
    require(isinstance(tags, list) and len(tags) <= 12, "Use at most 12 tags.")
    for value in [note["title"], *tags]:
        require(isinstance(value, str) and value.isprintable() and value.strip() and len(value) <= 140,
                "Titles and tags must be short, printable and nonempty.")
    for field in ("created", "updated", "until"):
        value = note[field]
        if field != "until" or value is not None:
            require(date.fromisoformat(value).isoformat() == value, "Expected YYYY-MM-DD.")
    require(not SECRET.search(encode(note)), "Possible credential in metadata. Remove it.")


def card_text(note, body):
    validate(note)
    require(0 < len(body.strip()) <= 16000 and "\x00" not in body, "Supply 1-16000 characters on stdin.")
    require(not SECRET.search(body), "Possible credential in body. Remove it.")
    return "---\n" + encode(note) + "\n---\n\n" + body.strip() + "\n"


def load_card(path):
    plain(path)
    raw = path.read_bytes()
    header, body = raw.decode("utf-8-sig").replace("\r\n", "\n").split("\n---\n", 1)
    require(header.startswith("---\n"), "Malformed card header.")
    note = json.loads(header[4:])
    card_text(note, body)
    require(path.name == note["id"] + ".md", "Filename and card ID disagree.")
    return {**note, "sha256": sha256(raw).hexdigest()}, body.strip()


def build(root):
    items = []
    for path in sorted((root / "cards").iterdir()):
        require(path.suffix == ".md", "Unexpected file in cards. Inspect the store.")
        items.append(load_card(path)[0])
    lines = ["# Recall Shelf", "", "Generated from cards. Check status and UTC expiry before use.", ""]
    for row in items:
        lines.append(f'- [{row["id"]}](cards/{row["id"]}.md) · {row["kind"]} · '
                     f'{row["project"] or "*"} · {row["status"]} · {row["until"] or "-"}')
    return {"manifest.json": encode(items) + "\n", "index.md": "\n".join(lines) + "\n"}


def sync(root, write=False):
    for name, content in build(root).items():
        if write:
            replace(root / name, content)
        else:
            require((root / name).read_bytes() == content.encode("utf-8"),
                    "Index drift. Inspect the cards before running reindex.")


def candidates(root):
    rows = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    require(isinstance(rows, list), "Invalid manifest.")
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and "sha256" in row, "Invalid manifest row.")
        validate({k: v for k, v in row.items() if k != "sha256"})
        require(row["id"] not in seen, "Duplicate ID.")
        seen.add(row["id"])
    return rows


def expired(row):
    return row["until"] is not None and row["until"] < today()


def visible(row, project):
    return row["status"] == "active" and not expired(row) and row["project"] in (None, project)


def checked_body(root, row):
    actual, body = load_card(root / "cards" / (row["id"] + ".md"))
    require(actual == row, "Card changed. Inspect it before reindexing.")
    return body


def search(rows, args):
    terms = set(args.query.casefold().split())
    require(terms, "Provide one or more search terms.")
    ranked = []
    for row in rows:
        if not visible(row, args.project):
            continue
        keys = [row["id"], row["kind"], *row["tags"]]
        exact = {key.casefold() for key in keys}
        text = " ".join([*keys, row["title"]]).casefold()
        score = sum(3 if term in exact else int(term in text) for term in terms)
        if score:
            ranked.append((-score, row["project"] is None, row["id"], row))
    return [item[-1] for item in sorted(ranked)[:args.limit]]


def execute(root, args):
    cmd = args.command
    if cmd in ("init", "verify", "reindex"):
        sync(root, write=cmd != "verify")
        return {"ok": True}
    if cmd in ("find", "read", "review"):
        rows = candidates(root)
        if cmd == "find":
            hits = search(rows, args)
            for row in hits:
                checked_body(root, row)
            return hits
        if cmd == "review":
            require(args.offset >= 0, "Expected a nonnegative offset.")
            pending = [r for r in rows if r["project"] in (None, args.project) and
                       (r["status"] == "draft" or (r["status"] == "active" and expired(r)))]
            page = pending[args.offset:args.offset + 5]
            for row in page:
                checked_body(root, row)
            return page
        for row in rows:
            allowed = visible(row, args.project)
            if args.draft:
                allowed = row["status"] == "draft" and row["project"] in (None, args.project)
            if row["id"] == args.id and allowed:
                return {**row, "body": checked_body(root, row)}
        raise ValueError("No matching card in this scope.")
    sync(root)
    path = root / "cards" / (args.id + ".md")
    if cmd == "add":
        require(not path.exists(), "ID in use. Choose a new ID and keep the original evidence.")
        note = dict(id=args.id, title=args.title, source=args.source, tags=args.tag, kind=args.kind,
                    project=args.project, until=args.until, created=today(), updated=today(),
                    status="active" if args.confirmed else "draft")
        body = sys.stdin.read(16002)
        require(len(body) <= 16001, "Card too long.")
        body = body.strip()
    else:
        note, body = load_card(path)
        note.pop("sha256")
        require(note["project"] == args.project, "Specify the card's exact project to change its status.")
        require(note["status"] != "retired", "Retired cards are immutable.")
        if cmd == "activate":
            require(note["status"] == "draft" and not expired(note), "Expected an unexpired draft.")
        note.update(status="active" if cmd == "activate" else "retired", updated=today())
    replace(path, card_text(note, body))
    sync(root, write=True)
    return {"id": args.id, "project": note["project"], "status": note["status"]}


def parse():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "verify", "reindex"):
        commands.add_parser(name)
    review = commands.add_parser("review")
    review.add_argument("--offset", type=int, default=0)
    add = commands.add_parser("add", allow_abbrev=False, help="Read a UTF-8 Markdown body from stdin.")
    add.add_argument("--id", required=True, type=slug)
    add.add_argument("--kind", required=True, choices=KINDS)
    add.add_argument("--title", required=True)
    add.add_argument("--source", required=True, choices=SOURCES)
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--until")
    add.add_argument("--confirmed", action="store_true")
    find = commands.add_parser("find")
    find.add_argument("query")
    find.add_argument("--limit", type=int, choices=range(1, 6), default=3)
    read = commands.add_parser("read")
    read.add_argument("--draft", action="store_true")
    for sub in (read, commands.add_parser("activate"), commands.add_parser("retire")):
        sub.add_argument("id", type=slug)
        sub.add_argument("--project", type=slug)
    for sub in (add, find, review):
        sub.add_argument("--project", type=slug)
    return parser.parse_args()


def main():
    args = parse()
    root = location(args.root)
    with session(root, args.command):
        result = execute(root, args)
        # 只记成功动作和数量。 Log only successful operations and counts.
        event = dict(day=today(), action=args.command, count=len(result) if isinstance(result, list) else 1)
        with (root / "audit.jsonl").open("a", encoding="utf-8", newline="\n") as log:
            log.write(encode(event) + "\n")
    print(encode(result))


if __name__ == "__main__":
    for channel in (sys.stdin, sys.stdout, sys.stderr):
        channel.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Recall Shelf: {exc}", file=sys.stderr)
        sys.exit(1)
