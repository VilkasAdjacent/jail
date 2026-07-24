"""Make the ``jail`` package importable without an editable install (so the suite runs
straight from a checkout, matching the reference project's "no setup needed" story)."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
