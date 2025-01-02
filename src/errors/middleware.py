import traceback
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.errors.base import AppError
from src.errors.http_mapping import error_to_http_status
from src.errors.serializer import serialize_error, serialize_unexpected


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id

        try:
            response = await call_next(request)
            return response
        except AppError as exc:
            status_code = error_to_http_status(exc)
            return JSONResponse(
                status_code=status_code,
                content=serialize_error(exc, request_id=request_id),
            )
        except Exception as exc:
            return JSONResponse(
                status_code=500,
                content=serialize_unexpected(exc, request_id=request_id),
            )
