"""Build the two independently usable ZIPs and the coordinator's offline handoff."""

from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from daymark import __version__
from daymark.live.catalog import ensure

from .fieldkit import builder as pilot
from .replication import __main__ as replication

NAME = "DaymarkBench-Study-Kits"
ARCHIVE = NAME + ".zip"
CHECKSUM = ARCHIVE + ".sha256"
ROLES = {"fieldkit": pilot, "replication": replication}
TEMPLATE = Path(__file__).with_suffix(".html")


def _entry(name, data):
    return {"archive": name, "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def _front(index):
    page = TEMPLATE.read_text("utf-8").replace("@@VERSION@@", escape(__version__))
    for key, role in ROLES.items():
        fields = {**index[key], "checksum": role.CHECKSUM}
        for field in ("archive", "checksum", "sha256", "bytes"):
            token = f"@@{key}.{field}@@"
            ensure(token in page, f"missing {token} in handoff")
            page = page.replace(token, escape(str(fields[field])))
    script = page.split("<script>", 1)[1].split("</script>", 1)[0].encode("utf-8")
    page = page.replace("@@HASH@@", b64encode(sha256(script).digest()).decode("ascii"))
    ensure("@@" not in page, "incomplete handoff")
    return page.encode("utf-8")


def _bundle(files, index):
    # Only package the two canonical pairs. Never enumerate a recipient's directory.
    entries = {**files, "START.html": _front(index)}
    result = BytesIO()
    with ZipFile(result, "w", compression=ZIP_STORED) as target:
        for name, data in sorted(entries.items()):
            info = ZipInfo(f"{NAME}/{name}")
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            target.writestr(info, data)
    return result.getvalue()


def _assemble():
    files, index = {}, {}
    with TemporaryDirectory() as tmp:
        for key, module in ROLES.items():
            folder = Path(tmp) / key
            module.build(folder)
            module.verify(folder)
            for name in (module.ARCHIVE, module.CHECKSUM):
                files[name] = (folder / name).read_bytes()
            index[key] = {
                **_entry(module.ARCHIVE, files[module.ARCHIVE]),
                "guide": f"benchmarks/{key}/README.md",
            }
    files[ARCHIVE] = _bundle(files, index)
    index["coordinator"] = _entry(ARCHIVE, files[ARCHIVE])
    checksum = index["coordinator"]["sha256"]
    files[CHECKSUM] = f"{checksum}  {ARCHIVE}\n".encode("ascii")
    return files, index


def build(folder):
    """Publish the handoff and each individual file, in a new directory."""
    folder = Path(folder)
    ensure(not folder.exists() and not folder.is_symlink(), "choose a new directory")
    files, index = _assemble()
    folder.mkdir(exist_ok=False, parents=True)
    for name, data in files.items():
        with (folder / name).open("xb") as stream:
            stream.write(data)
    return index


def verify(path):
    """Match a single combined ZIP or the entire folder. Never open untrusted archives."""
    path = Path(path)
    ensure(path.exists() and not path.is_symlink(), "expected the handoff ZIP or a directory")
    files, index = _assemble()
    if path.is_dir():
        ensure({p.name for p in path.iterdir()} == set(files), "unexpected handoff file list")
        targets = [(path / name, data) for name, data in files.items()]
    else:
        targets = [(path, files[ARCHIVE])]
    for file, expected in targets:
        ensure(
            not file.is_symlink()
            and file.is_file()
            and file.stat().st_size == len(expected)
            and file.read_bytes() == expected,
            "handoff differs from this revision",
        )
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, metavar="NEW_DIR")
    mode.add_argument("--verify", type=Path, metavar="ZIP_OR_DIR")
    args = parser.parse_args(argv)
    try:
        index = build(args.out) if args.out else verify(args.verify)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.error(str(exc))
    for row in index.values():
        print(row["sha256"], row["archive"], sep="  ")


if __name__ == "__main__":
    main()
