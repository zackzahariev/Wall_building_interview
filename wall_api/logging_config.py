import logging
from .config import TEAM_ACTIVITY_LOG_FILE


def setup_team_logger():
    """Setup team activity logger with proper handler management"""
    logger = logging.getLogger('team_activities')
    logger.setLevel(logging.INFO)

    # Remove existing handlers to prevent duplication
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)

    # Add file handler
    handler = logging.FileHandler(TEAM_ACTIVITY_LOG_FILE)
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.propagate = False

    return logger