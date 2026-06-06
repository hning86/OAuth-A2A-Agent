import sys
import os
import asyncio

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from client_app import client_app

if __name__ == "__main__":
    asyncio.run(client_app.main())
