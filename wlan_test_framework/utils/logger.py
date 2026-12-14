"""
Structured Logging Setup

Configures dual-output logging: formatted console output and
detailed file logging with timestamps for post-analysis.
"""

import logging
import os
from datetime import datetime


def setup_logging(output_dir: str = "reports",
                  level: int = logging.INFO) -> None:
    """
    Configure logging with both console and file handlers.

    Args:
        output_dir: Directory for log files
        level: Logging level
    """
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(output_dir, f"wlan_test_{timestamp}.log")

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Clear existing handlers
    root_logger.handlers.clear()

    # Console handler: concise format
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)-5s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    ))
    root_logger.addHandler(console)

    # File handler: detailed format with module/line info
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)-5s] %(name)s:%(lineno)d - %(message)s"
    ))
    root_logger.addHandler(file_handler)

    logging.getLogger(__name__).info("Logging to: %s", log_file)
