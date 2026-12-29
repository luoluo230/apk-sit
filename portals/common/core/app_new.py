"""Default WSGI object and direct development entry point."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import Config, load_dotenv
from utils import setup_logging
from services.application import create_app

load_dotenv()
setup_logging()
app = create_app()


if __name__ == "__main__":
    from services.application.runtime import start_services

    start_services()
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, use_reloader=False)
