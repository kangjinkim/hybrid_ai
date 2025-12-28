import logging
from logger_config import setup_logging

print("--- Running Logger Configuration Diagnostic ---")
print("This test will use logger_config.py to see if it can produce colored output.")

# Initialize the logging system using the exact same function as the main script.
# We set the level to DEBUG to ensure all message types are processed.
setup_logging(logging.DEBUG)

# Get a logger instance.
logger = logging.getLogger(__name__)

# Log messages at each level to test the ColoredFormatter.
print("\n--- Logging Test Messages ---")
logger.debug("This is a debug message. It should be grey.")
logger.info("This is an info message. It should be the default terminal color.")
logger.warning("This is a warning message. It should be yellow.")
logger.error("This is an error message. It should be red.")
logger.critical("This is a critical message. It should be bold red.")

print("\n--- Diagnostic Complete ---")

