"""GamesBai Launcher entrypoint. Delegates to the modular `gamesbai` package."""
import tempfile  # noqa: F401  (kept at top-level for test harnesses patching launcher.tempfile)

from gamesbai.constants import APP_DISPLAY_NAME, APP_NAME, APP_VERSION  # noqa: F401
from gamesbai.main_window import main, run_gui_smoke_test, signal_existing_instance  # noqa: F401


def run_self_tests() -> int:
    from gamesbai.selftest import run_self_tests as _run_self_tests
    return _run_self_tests()


if __name__ == "__main__":
    main()
