from fastapi import HTTPException
from starlette.responses import JSONResponse

from app.services.git_service import MAX_ZIP_SIZE_BYTES


class UploadBodyLimit:
    """Apply the multipart request cap even when the server is used without Nginx."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"].rstrip("/") != "/api/repos/upload-zip":
            return await self.app(scope, receive, send)
        maximum = MAX_ZIP_SIZE_BYTES + 1024 * 1024
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > maximum:
            return await JSONResponse({"detail": "Upload exceeds the request limit."}, 413)(scope, receive, send)

        size = 0
        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > maximum:
                raise HTTPException(413, "Upload exceeds the request limit.")
            return message

        return await self.app(scope, bounded_receive, send)
