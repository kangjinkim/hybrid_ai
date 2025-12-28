import logging
import sys

class ColoredFormatter(logging.Formatter):
    """
    A custom logging formatter to add colors to console output based on log level.
    """
    # ANSI color codes
    GREY = "\033[90m"
    CYAN = "\033[96m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BOLD_RED = "\033[1;91m"
    GREEN = "\033[92m"
    RESET = "\033[0m"

    # Format strings for each log level
    FORMATS = {
        logging.DEBUG: GREY + "%(message)s" + RESET,
        logging.INFO: "%(message)s",  # Info messages are clean
        logging.WARNING: YELLOW + "WARNING: %(message)s" + RESET,
        logging.ERROR: RED + "ERROR: %(message)s" + RESET,
        logging.CRITICAL: BOLD_RED + "CRITICAL: %(message)s" + RESET,
    }

    def __init__(self):
        super().__init__()
        self.formatters = {
            level: logging.Formatter(fmt) for level, fmt in self.FORMATS.items()
        }

    def format(self, record):
        formatter = self.formatters.get(record.levelno)
        return formatter.format(record) if formatter else super().format(record)

def setup_logging(level=logging.INFO):
    """
    Configures the root logger for the application.
    This should be called once at the beginning of the application.
    """
    logger = logging.getLogger()

    # Be assertive: clear any handlers that may have been set by other libraries
    if logger.hasHandlers():
        logger.handlers.clear()

    logger.setLevel(level)

    # Add our custom handler
    handler = logging.StreamHandler(sys.stdout)
    formatter = ColoredFormatter()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
