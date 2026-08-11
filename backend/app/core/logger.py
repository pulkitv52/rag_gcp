import logging
import sys

# Create formatter for detailed yet readable log entries
formatter = logging.Formatter(
    fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# Set up standard output stream handler
handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(formatter)

# Configure the application-wide logger
logger = logging.getLogger("rag_gcp")
logger.setLevel(logging.INFO)
logger.addHandler(handler)

# Prevent log propagation to root logger to avoid duplicated entries in Uvicorn
logger.propagate = False


