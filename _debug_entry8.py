import sys
import os
import threading
import time

bundle_dir = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
src_dir = os.path.join(bundle_dir, 'src')
if os.path.exists(src_dir):
    sys.path.insert(0, src_dir)

from yoraito_model_diff.web.app import app
import uvicorn

def run_server():
    print("Thread starting uvicorn...", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=17865, log_level="info")
    print("Thread uvicorn exited", flush=True)

t = threading.Thread(target=run_server, daemon=True)
t.start()
print("Thread started, waiting...", flush=True)
time.sleep(15)
print("Done waiting", flush=True)
