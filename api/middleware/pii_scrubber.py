"""PII scrubbing middleware — ensures no PII leaks in API responses.

This is a safety net. Primary scrubbing happens at the service layer
before text goes to LLM. This middleware catches any PII that might
slip through in API response bodies.
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


class PiiScrubberMiddleware(BaseHTTPMiddleware):
    """Middleware placeholder for response-level PII scrubbing.

    For now, this is a pass-through. The actual PII scrubbing happens
    in services/pii_service.py before data is stored or sent to LLM.

    Future: scan response bodies for PII patterns as a safety net.
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        # TODO: For high-security endpoints, scan response body for PII
        # This is expensive, so only enable for specific routes
        return response
