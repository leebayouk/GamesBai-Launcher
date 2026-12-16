"""GamesBai Launcher modular package."""
from .constants import APP_DISPLAY_NAME, APP_NAME, APP_VERSION
from .main_window import main, run_gui_smoke_test, signal_existing_instance


def run_self_tests() -> int:
    from .selftest import run_self_tests as _run_self_tests
    return _run_self_tests()


__all__ = [
    "APP_DISPLAY_NAME",
    "APP_NAME",
    "APP_VERSION",
    "main",
    "run_gui_smoke_test",
    "run_self_tests",
    "signal_existing_instance",
]
