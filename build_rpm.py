#!/usr/bin/env python3
# File: build_rpm.py
#
# Costruisce il pacchetto RPM del dock (packaging/dock-launcher.spec).
#
#   python3 build_rpm.py          versione di version.py, release 1
#   python3 build_rpm.py --wip    versione di prova: X.Y.Z~wip<n>, con n il numero
#                                 di commit; quella definitiva la sostituisce
#
# Usa i file dell'ultimo commit (git archive), non le modifiche in sospeso.
# Serve rpmbuild (Fedora: sudo dnf install rpm-build). Risultato in build/rpm/.

import glob
import os
import shutil
import subprocess
import sys

from version import __version__

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "build", "rpm")


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=HERE, check=True, capture_output=True, text=True).stdout.strip()


def main(argv) -> int:
    if argv not in ([], ["--wip"]):
        print("uso: build_rpm.py [--wip]")
        return 1
    ver = __version__ + (f"~wip{git('rev-list', '--count', 'HEAD')}" if argv else "")
    top = os.path.join(OUT, "work")
    shutil.rmtree(top, ignore_errors=True)
    src = os.path.join(top, "SOURCES")
    os.makedirs(src)
    git("archive", "-o", os.path.join(src, "dock-launcher.tar"), "HEAD")
    subprocess.run([
        "rpmbuild", "-bb", "--define", f"_topdir {top}", "--define", f"dock_version {ver}",
        "--define", "dock_release 1", os.path.join(HERE, "packaging", "dock-launcher.spec"),
    ], check=True)
    for path in glob.glob(os.path.join(top, "RPMS", "noarch", "*.rpm")):
        print("pacchetto:", shutil.copy(path, OUT))
    shutil.rmtree(top)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
