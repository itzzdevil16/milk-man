"""
Milk Distributor ERP Runner
===========================
Starts the unified FastAPI + PostgreSQL backend & frontend server
for PC & mobile browser access.
"""

import os
import sys
import webbrowser
import socket
import uvicorn
from dotenv import load_dotenv

# Reconfigure stdout for UTF-8 on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

DIRECTORY = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIRECTORY)
load_dotenv(os.path.join(DIRECTORY, ".env"))

PORT = int(os.getenv("API_PORT", "8000"))
HOST = os.getenv("API_HOST", "0.0.0.0")

def get_ip_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def main():
    os.chdir(DIRECTORY)
    local_ip = get_ip_address()

    print("=" * 60)
    print(">> Nikhil Milk Dairy ERP - Production Server Started")
    print(">> Backend Engine: FastAPI + PostgreSQL 18")
    print("=" * 60)
    print(f"PC / Local Access   : http://localhost:{PORT}")
    print(f"Admin Dashboard     : http://localhost:{PORT}/admin/")
    print(f"Phone / Wi-Fi Access: http://{local_ip}:{PORT}")
    print("=" * 60)
    print("Press Ctrl + C anytime to stop the server.")
    print("-" * 60)

    try:
        webbrowser.open(f"http://localhost:{PORT}")
    except Exception:
        pass

    try:
        uvicorn.run("backend.server:app", host=HOST, port=PORT, reload=False, log_level="info")
    except KeyboardInterrupt:
        print("\nServer stopped.")
    except Exception as e:
        print(f"\nError running server on port {PORT}: {e}")

if __name__ == "__main__":
    main()
