import logging
import sys

def setup_logging(level=logging.INFO):
    """
    Configures a basic logger for the application pipeline.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)-8s] [%(name)s]  %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )