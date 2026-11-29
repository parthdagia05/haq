import os, tempfile
os.environ["HAQ_DATA_DIR"] = tempfile.mkdtemp()
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("SARVAM_API_KEY", None)
