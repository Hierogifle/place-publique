"""python -m app : the FlowView service (front, API and scheduler in one process).

FLOWVIEW_HOST / FLOWVIEW_PORT choose where it listens (127.0.0.1:5000 by default; 0.0.0.0 inside Docker).
Served by waitress when installed (production server), else by Flask's development server.
"""
import os

from app import create_app

if __name__ == "__main__":
    host = os.environ.get("FLOWVIEW_HOST", "127.0.0.1")
    port = int(os.environ.get("FLOWVIEW_PORT", "5000"))
    if host not in ("127.0.0.1", "localhost", "::1") and not os.environ.get("FLOWVIEW_PASSWORD"):
        print("WARNING: FlowView listens beyond this machine without FLOWVIEW_PASSWORD. Publish the port on 127.0.0.1 "
              "only (docker-compose.yml does) or set FLOWVIEW_PASSWORD.", flush=True)
    application = create_app()
    try:
        from waitress import serve
    except ImportError:
        # use_reloader=False: the reloader would start the scheduler twice
        application.run(host=host, port=port, debug=False, use_reloader=False)
    else:
        print(f"FlowView on http://{host}:{port}", flush=True)
        serve(application, host=host, port=port, threads=12)   # 3 video seats per livecam (app/live.py)
