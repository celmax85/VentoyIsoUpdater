import os
import sys

# Allow `python -m gui_qt` from the project root as well as from elsewhere.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gui_qt.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
