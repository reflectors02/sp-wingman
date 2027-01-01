"""The only persistent paths Wingman opens in flight."""
from pathlib import Path

APP=Path(__file__).resolve().parent
HOME=APP.parent
CONTROLLER=HOME/'controller'
RUNS=HOME/'runs'
CONTROLS=HOME.parent/'Wingman-Controls'
PAIRING=HOME.parent/'Wingman-Pairing'
