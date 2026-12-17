# SPDX-License-Identifier: GPL-3.0-or-later
"""Install a verified animation extension into this CLI checkout only."""

import argparse
from pathlib import Path
import sys
from zipfile import BadZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'blenderctl'))
from animation_package import install
from protocol import Failure


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('extension_zip', type=Path)
    try:
        print(install(parser.parse_args().extension_zip))
    except (BadZipFile, Failure, OSError, ValueError) as exc:
        parser.error(str(exc))
