"""Run the full Windows suite; unexpected native dialogs cannot hang CI."""
import faulthandler
import sys
import unittest
from unittest.mock import patch
from tkinter import messagebox


class BoundedResult(unittest.TextTestResult):
    def startTest(self, test):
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
