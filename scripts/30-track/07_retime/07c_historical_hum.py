"""Compatibility entry point for the combined 07c/08 final delivery stage."""
import importlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bootstrap import install
install()

main = importlib.import_module('08_normalize').main

if __name__ == '__main__':
    raise SystemExit(main())
