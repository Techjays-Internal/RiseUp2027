import logging


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet noisy libraries.
    for name in ("httpx", "httpcore", "pymongo", "urllib3", "huggingface_hub"):
        logging.getLogger(name).setLevel(logging.WARNING)
