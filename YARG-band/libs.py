"""Import this first: also use the libraries already installed for the drum converter (nothing there is changed)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REC = os.path.join(HERE, "..", "YARG-recordings")
sys.path += [os.path.join(REC, ".venv/lib/python3.13/site-packages"), REC, os.path.join(HERE, "..", "YARG-drums")]
import certifi; os.environ.setdefault("SSL_CERT_FILE", certifi.where())

def edited(folder):
    """Was this song changed by hand in the chart editor? Then it isn't written over"""
    return os.path.isdir(os.path.join(HERE, "..", "YARG-studio", "backups", os.path.basename(os.path.normpath(folder))))

def ours(folder):
    """Was this song made from a recording by these programs, and not from a tab or by someone else?"""
    try: return "charter = rec2yarg" in open(os.path.join(folder, "song.ini"), encoding="utf-8-sig").read()
    except OSError: return False
