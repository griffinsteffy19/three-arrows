from functools import lru_cache
from pathlib import Path

from django.conf import settings


@lru_cache(maxsize=1)
def _read_version() -> str:
    try:
        return (Path(settings.BASE_DIR) / ".VERSION").read_text().strip()
    except FileNotFoundError:
        return "dev"


def app_version(request):
    return {"APP_VERSION": _read_version(), "INSTANCE_LABEL": settings.INSTANCE_LABEL}
