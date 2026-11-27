import os
import tempfile
os.environ.setdefault("SC_DATA_DIR", tempfile.mkdtemp(prefix="sc_test_"))
os.environ["SC_NO_TRENDS"] = "1"
from worker import db
db.init()
