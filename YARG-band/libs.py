"""Import this first: also use the libraries already installed for the drum converter (nothing there is changed)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REC = os.path.join(HERE, "..", "YARG-recordings")
sys.path += [os.path.join(REC, ".venv/lib/python3.13/site-packages"), REC, os.path.join(HERE, "..", "YARG-drums")]
import certifi; os.environ.setdefault("SSL_CERT_FILE", certifi.where())
