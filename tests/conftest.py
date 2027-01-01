"""Pytest configuration for bundled skill script tests."""

import sys

# Prevent Python from creating __pycache__/ or *.pyc files under skills/ when
# loading bundled scripts via importlib.
sys.dont_write_bytecode = True
