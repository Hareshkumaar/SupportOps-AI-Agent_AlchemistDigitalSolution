import os

from dotenv import load_dotenv

load_dotenv()


def required(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing configuration: {name}")
    return value
