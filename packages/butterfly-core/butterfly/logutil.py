# coding: utf-8
"""Logging utilities for butterfly-core."""
import logging


def get_logger(name):
    """Get a logger configured with a NullHandler to avoid noisy output."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.addHandler(logging.NullHandler())
    return logger
