from typing import Any


def success(data: Any = None, message: str = "") -> dict:
    # One shape for every response, so the frontend parses one thing.
    return {"success": True, "data": data, "message": message}


def error(code: str, message: str, field: str | None = None) -> dict:
    return {"success": False, "error": {"code": code, "message": message, "field": field}}
