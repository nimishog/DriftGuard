"""ASGI entrypoint: uvicorn services.serving_api.app.asgi:app"""

import logging

from services.serving_api.app.main import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = create_app()
