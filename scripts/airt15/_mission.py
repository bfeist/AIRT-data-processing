"""Apollo 15 web edition. Keep the historical playback limits separate from flight time."""
from pathlib import Path
import sys

SCRIPTS = str(Path(__file__).resolve().parents[1])
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
from airt import Mission

APOLLO = Mission(15)
GET_ZERO_UTC = "1971-07-26T13:34:00Z"
START, END = -43667, 1069165  # nearest whole GET seconds in historical_delivery.tsv
FLIGHT_END = "295:11:53"
