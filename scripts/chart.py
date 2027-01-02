"""Writes the drum notes of songs again after a change to the converter, and checks them. The songs themselves stay as they are.

    chart.py WORKFOLDER..."""

import os
import sys
from concurrent.futures import ProcessPoolExecutor

import converter
from report import check


def chart(work):
    converter.write_notes(work)
    return os.path.basename(os.path.normpath(work)), check(work)


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as workers:
        for name, result in workers.map(chart, sys.argv[1:]):
            print(name, result)
