"""Run:  WORKER_TOKEN=... API_URL=http://localhost:8000 FAKE_ENGINES=false python -m ohun_qwen

With FAKE_ENGINES=true use the fake worker instead:  python -m ohun_worker --engine qwen
"""

import logging
import os
import sys

from ohun_qwen.engine import QwenEngine
from ohun_worker.loop import Worker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request lines would include signed links
    if os.environ.get("FAKE_ENGINES", "true").lower() == "true":
        sys.exit("FAKE_ENGINES is true: run the fake worker (python -m ohun_worker --engine qwen) instead")
    token = os.environ.get("WORKER_TOKEN")
    if not token:
        sys.exit("WORKER_TOKEN is not set")
    Worker(QwenEngine(), os.environ.get("API_URL", "http://localhost:8000"), token).run_forever()


if __name__ == "__main__":
    main()
