"""Review changes between two Python wheels without installing either one."""

import argparse
import configparser
import json
import re
import struct
import sys
import zipfile
import zlib
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from typing import Dict, FrozenSet

__version__ = "0.1.0"
MAX_METADATA = 2 * 1024 * 1024


@dataclass(frozen=True)
class Wheel:
    name: str
    version: str
    files: FrozenSet[str]
    requirements: FrozenSet[str]
    python: str
    tags: FrozenSet[str]
    entries: Dict[str, str]


def read_text(archive, member):
    if archive.getinfo(member).file_size > MAX_METADATA:
        raise ValueError(f"{member} exceeds the metadata limit")
    return archive.read(member).decode("utf-8")


def read_headers(archive, member):
    message = BytesHeaderParser().parsebytes(read_text(archive, member).encode())
    if message.defects:
        raise ValueError(f"malformed headers in {member}")
    return message


def single(headers, field, optional=False):
    values = headers.get_all(field, [])
    if not values and optional:
        return ""
    if len(values) != 1 or not values[0].strip():
        raise ValueError(f"expected one nonempty {field} header")
    return values[0].strip()


def read_wheel(path):
    with zipfile.ZipFile(path) as archive:
        members = [item.filename for item in archive.infolist() if not item.is_dir()]
        names = set(members)
        if len(members) != len(names):
            raise ValueError("duplicate archive member")
        metadata = [p for p in names if re.fullmatch(r"[^/]+\.dist-info/METADATA", p)]
        if len(metadata) != 1:
            raise ValueError("expected one top-level .dist-info/METADATA")
        root = metadata[0].split("/")[0]
        wheel_path = root + "/WHEEL"
        if wheel_path not in names:
            raise ValueError("missing WHEEL")
        headers = read_headers(archive, metadata[0])
        tags = read_headers(archive, wheel_path).get_all("Tag", [])
        if not tags or any(not tag.strip() for tag in tags):
            raise ValueError("missing wheel tag")

        entries = {}
        entry_path = root + "/entry_points.txt"
        if entry_path in names:
            parser = configparser.ConfigParser(interpolation=None, delimiters=("=",),
                                               default_section="\0")
            parser.optionxform = str
            parser.read_string(read_text(archive, entry_path))
            for group in parser.sections():
                for key, value in parser.items(group):
                    entries[f"[{group}] {key}"] = value.strip()

        # Ignore packaging bookkeeping and remove the version from the data root.
        data = root[:-len(".dist-info")] + ".data/"
        files = frozenset(
            ".data/" + name[len(data):] if name.startswith(data) else name
            for name in names if not name.startswith(root + "/")
        )
        return Wheel(
            single(headers, "Name"), single(headers, "Version"), files,
            frozenset(r.strip() for r in headers.get_all("Requires-Dist", [])),
            single(headers, "Requires-Python", optional=True),
            frozenset(t.strip() for t in tags), entries,
        )


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def compare(old, new):
    if canonical(old.name) != canonical(new.name):
        raise ValueError("different distributions")
    changes = []

    def record(level, category, key, before=None, after=None):
        changes.append(dict(level=level, category=category, key=key,
                            before=before, after=after))

    if old.python != new.python:
        record("review", "python", "Requires-Python", old.python, new.python)
    for key in sorted(old.entries.keys() | new.entries.keys()):
        before, after = old.entries.get(key), new.entries.get(key)
        if before != after:
            level = "removed" if after is None else "added" if before is None else "review"
            record(level, "entry", key, before, after)
    for kind, a, b in (
        ("file", old.files, new.files),
        ("dependency", old.requirements, new.requirements),
        ("tag", old.tags, new.tags),
    ):
        for item in sorted(a - b):
            record("removed" if kind == "file" else "review", kind, item, item)
        for item in sorted(b - a):
            record("added" if kind == "file" else "review", kind, item, after=item)
    return dict(schema=1, name=new.name, baseline=old.version, candidate=new.version,
                changes=changes)


def render(report):
    quote = lambda s: json.dumps(s, ensure_ascii=True)
    lines = ["{}  {} -> {}".format(*(quote(report[k]) for k in
                                     ("name", "baseline", "candidate")))]
    for change in report["changes"]:
        line = "{level:7} {category:10} ".format(**change) + quote(change["key"])
        if change["category"] in ("entry", "python"):
            line += "  {} -> {}".format(quote(change["before"]), quote(change["after"]))
        elif change["level"] == "review":
            line += "  (-)" if change["after"] is None else "  (+)"
        lines.append(line)
    if len(lines) == 1:
        lines.append("No tracked changes.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--json", action="store_true", help="write a JSON report")
    parser.add_argument("--fail-on", choices=["removed", "review", "any", "never"],
                        default="removed", help="CI threshold (default: removed)")
    args = parser.parse_args(argv)
    try:
        report = compare(read_wheel(args.baseline), read_wheel(args.candidate))
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, EOFError,
            configparser.Error, struct.error, zlib.error) as exc:
        print("wheelglance: " + ascii(str(exc)), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else render(report))
    levels = {"never": set(), "removed": {"removed"}, "review": {"removed", "review"},
              "any": {"removed", "review", "added"}}
    return int(any(c["level"] in levels[args.fail_on] for c in report["changes"]))


if __name__ == "__main__":
    sys.exit(main())
