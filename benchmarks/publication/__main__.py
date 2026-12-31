"""Compare the published stable SDK and site with local copies of the release files."""

import argparse
from pathlib import Path

from . import receipts, verify_downloads


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--downloads", type=Path, help="folder with the wheel, results zip and checksums"
    )
    parser.add_argument(
        "--pages", type=Path, help="optional checkout of the archived Pages revision"
    )
    args = parser.parse_args(argv)
    try:
        if args.pages is not None and args.downloads is None:
            parser.error("--pages requires --downloads")
        if args.downloads is not None:
            result = verify_downloads(args.downloads, args.pages)
            print("Verified published wheel and site", result)
        else:
            report = receipts()
            print("Archived checksums match for", report["sdk"]["release"])
            print("Download the files and pass --downloads to compare their contents.")
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
