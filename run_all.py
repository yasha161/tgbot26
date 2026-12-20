"""
Single-process launcher for 24/7 cloud hosting (Railway / Render / VPS).
Runs both:
  1. FastAPI Admin Dashboard on 0.0.0.0:$PORT (default 8787) with /health
  2. Money Monk Telegram Bot (@monymonkearn_bot) in long-polling mode
"""
from __future__ import annotations

import logging
import os
import threading

import uvicorn

from config import BOT_TOKEN, DASHBOARD_PORT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("money_monk_runner")


def _run_dashboard() -> None:
    port = int(os.getenv("PORT", str(DASHBOARD_PORT)))
    host = os.getenv("DASHBOARD_HOST", "0.0.0.0")
    logger.info("Starting Dashboard on http://%s:%s", host, port)
    uvicorn.run("dashboard:app", host=host, port=port, log_level="warning")


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("ERROR: BOT_TOKEN environment variable is missing.")
    # Start dashboard web server in a background daemon thread
    t = threading.Thread(target=_run_dashboard, daemon=True, name="dashboard-server")
    t.start()
    # Run Telegram bot on the main thread (signals handled cleanly)
    import bot as bot_module
    bot_module.main()


if __name__ == "__main__":
    main()
