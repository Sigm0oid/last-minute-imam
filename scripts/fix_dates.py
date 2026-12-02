"""Sets each khutbah's `date` to its YouTube upload date. See pipeline/fix_dates.py.

  python scripts/fix_dates.py            # dry run (needs yt-dlp and network)
  python scripts/fix_dates.py --apply    # write content/*/ date lines and data/done.json
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from pipeline import fix_dates  # pylint: disable=g-import-not-at-top,wrong-import-position

if __name__ == "__main__":
  sys.exit(fix_dates.main())
