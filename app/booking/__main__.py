"""Dedicated offline rehearsal. No live adapter or credential unlock."""
import os

from app.__main__ import main
from .routes import Booking

if __name__ == "__main__":
    os.environ.setdefault("GROWTH_PORT", "8770")
    os.environ["BB_RESEARCH_STAGE"] = "0"
    main(booking=Booking())
