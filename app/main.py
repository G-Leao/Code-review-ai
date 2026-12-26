from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.routes import router
from app.limits import UsageLimitMiddleware

INDEX = Path(__file__).parent / "static" / "index.html"

app = FastAPI(title="Code Review AI")
app.add_middleware(UsageLimitMiddleware)
app.include_router(router)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(INDEX)
