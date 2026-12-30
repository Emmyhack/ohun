"""Run:  WORKER_TOKEN=... API_URL=http://localhost:8000 python -m ohun_media

The media worker is always real, even with FAKE_ENGINES=true: consent cannot be faked and still prove anything,
and these checks run on a CPU.
"""

import logging
import os
import sys

from ohun_media.engine import MediaEngine
from ohun_worker.loop import Worker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request lines would include signed links
    token = os.environ.get("MEDIA_WORKER_TOKEN") or os.environ.get("WORKER_TOKEN")
    if not token:
        sys.exit("MEDIA_WORKER_TOKEN is not set")
    Worker(MediaEngine(), os.environ.get("API_URL", "http://localhost:8000"), token).run_forever()


if __name__ == "__main__":
    main()
