"""Run the first-use checks in a fresh interpreter before activating the copy."""
from pathlib import Path
import sys
import launch
if __name__=='__main__':
    launch.check(Path(sys.argv[1]))
