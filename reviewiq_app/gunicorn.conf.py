# One worker + threads: the app keeps its dataset/AI-audit state in process memory, so workers must share a process.
import os
bind = "0.0.0.0:" + os.environ.get("PORT", "10000")
workers = 1
threads = 8
timeout = 120
preload_app = True
