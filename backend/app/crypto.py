from cryptography.fernet import Fernet
from .config import settings

_f = Fernet(settings.app_secret_key.encode())

def encrypt(value: str) -> str:
    return _f.encrypt(value.encode()).decode()

def decrypt(token: str) -> str:
    return _f.decrypt(token.encode()).decode()
