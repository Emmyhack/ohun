"""Run a worker:  WORKER_TOKEN=... API_URL=http://localhost:8000 python -m ohun_worker --engine qwen"""

import argparse
import logging
import os
import sys

from ohun_worker.fake import FakeEngine
from ohun_worker.loop import Worker

ENGINES = ("qwen", "seedvc", "naija", "media")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True, choices=ENGINES)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request lines would include signed links (section 9)
    token = os.environ.get("WORKER_TOKEN")
    if not token:
        sys.exit("WORKER_TOKEN is not set")
    if os.environ.get("FAKE_ENGINES", "true").lower() != "true":
        sys.exit("only fake engines exist so far; the real ones arrive in their own phases")
    Worker(FakeEngine(args.engine), os.environ.get("API_URL", "http://localhost:8000"), token).run_forever()


if __name__ == "__main__":
    main()
