"""
Loads the .env file relative to this file's location.
Import this module at the top of any entry-point script to ensure
environment variables are available before anything else runs.
"""
from pathlib import Path
from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)
