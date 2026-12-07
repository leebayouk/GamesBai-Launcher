"""GamesBai Launcher entrypoint. Delegates to the modular `gamesbai` package."""
import tempfile  # noqa: F401  (kept at top-level for test harnesses patching launcher.tempfile)

from gamesbai import *  # noqa: F401,F403
from gamesbai.selftest import run_self_tests  # noqa: F401
from gamesbai.main_window import main, signal_existing_instance  # noqa: F401


if __name__ == "__main__":
    main()
