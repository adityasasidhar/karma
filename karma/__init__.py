"""Karma: the to-do list you never have to update."""

import sys

if sys.version_info < (3, 11):  # said here, before anything an older Python can't read
    sys.exit("Karma needs Python 3.11 or newer, and this is %d.%d. Get a newer one from https://www.python.org/downloads/" % sys.version_info[:2])
