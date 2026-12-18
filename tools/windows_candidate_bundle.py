"""Single Windows candidate build route for portable, Setup and upgrade QA.

An earlier workflow edit accidentally changed the historical baseline build
instead of the candidate. All current candidates must pass the same receipt
verification, and historical revisions keep their original build command.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(repo=ROOT, *, runner=subprocess.run):
    repo = Path(repo)
    def step(*args):
        runner([sys.executable, "-m", *args], cwd=repo, check=True)
    step("tools.build_product_icon")
    step("tools.personal_worlds_bundle")
    step("PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
         "--name", "ShiftMe", "--paths", ".", "--icon", "build/product-brand/ShiftMe.ico",
         "--add-data", "branding;branding", "--add-data", "build/personal-worlds;personal-worlds",
         "packaging/windows/launch.py")
    step("tools.personal_worlds_bundle", "--verify-bundle", "dist/ShiftMe")


if __name__ == "__main__":
    run()
