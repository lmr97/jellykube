import os
from pathlib import Path

from pydantic import BaseModel

JELLYKUBE_DIR = Path.home() / ".jellykube"
STATE_FILE_NAME = "staging_area.json"
STATE_FILE_PATH = JELLYKUBE_DIR / STATE_FILE_NAME
MUSIC_FILE_EXTENSIONS = [".wav", ".mp3", ".m4a", ".aif", ".aiff", ".aifc"]

class Config(BaseModel):
    api_key: str = os.environ["JELLYFIN_API_KEY"]
    jellyfin_url: str = os.environ["JELLYFIN_URL"]
    jellyfin_user: str = os.getenv("JELLYFIN_USER_NAME") or os.environ["JELLYFIN_USER_NAME"]