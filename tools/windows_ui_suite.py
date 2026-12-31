"""Run the full Windows suite; unexpected native dialogs cannot hang CI."""
import faulthandler
import gc
import sys
import unittest
from unittest.mock import patch
from tkinter import messagebox


class BoundedResult(unittest.TextTestResult):
    def startTest(self, test):
        # Each UI test owns a distinct Tcl interpreter. The previous test's
        # stack has unwound here, so collect any retired Tcl/Python callback
        # cycles on their creating thread before another worker is launched.
        # No test is skipped, and normal GC stays enabled during runtime.
        gc.collect()
        super().startTest(test)
        # A single stuck GUI test must yield its native/Python thread stacks
        # and a nonzero process status, not exhaust the hosted runner budget.
        faulthandler.dump_traceback_later(90, exit=True)

    def stopTest(self, test):
        faulthandler.cancel_dump_traceback_later()
        super().stopTest(test)


def unexpected_dialog(title=None, message=None, *args, **kwargs):
    raise AssertionError(f"Unexpected unmocked modal: {title!r}: {message!r}")


def main():
    suite=unittest.defaultTestLoader.discover("tests")
    with patch.object(messagebox,"_show",side_effect=unexpected_dialog):
        result=unittest.TextTestRunner(verbosity=2,resultclass=BoundedResult).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
