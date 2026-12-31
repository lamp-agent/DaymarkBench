"""Command-line entry point for the public observation release."""

import argparse
import json
from pathlib import Path

from . import export, verify


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="create a new dataset directory")
    mode.add_argument("--verify", type=Path, help="check a clean export against the simulators")
    options = parser.parse_args(argv)
    try:
        if options.out is not None:
            export(options.out)
        manifest = verify(options.out or options.verify)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "version": manifest["version"],
                "total_rows": manifest["total_rows"],
                "rows_per_split": manifest["rows_per_split"],
                "data_sha256": manifest["data_sha256"],
                "legacy_data_sha256": manifest["legacy"]["data_sha256"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
