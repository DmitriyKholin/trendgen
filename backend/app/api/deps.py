"""
Общие FastAPI-зависимости.
Единая точка для get_current_user / oauth2_scheme.
"""
from app.api.auth import get_current_user, oauth2_scheme

__all__ = ["get_current_user", "oauth2_scheme"]
