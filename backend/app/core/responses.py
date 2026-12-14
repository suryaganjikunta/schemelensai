from typing import Any

from fastapi.responses import JSONResponse


def envelope(data: Any, success: bool = True) -> dict[str, Any]:
    """Standard response body: {"success": bool, "data": ...}."""
    return {"success": success, "data": data}


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Standard error body: {"success": false, "error": {"code", "message", "details"}}."""
    body = {"success": False, "error": {"code": code, "message": message, "details": details}}
    return JSONResponse(status_code=status_code, content=body, headers=headers)
