"""Puts ``scripts/`` on the path so that a test can import the scripts of the repository."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
