"""Container entrypoint — Cloud Run sets $PORT (default 8080).

distroless has no shell, so we read PORT in Python rather than via shell expansion.
Run: python -m radicalgraph
"""
import os
import uvicorn

if __name__ == "__main__":
    uvicorn.run("radicalgraph.api:app", host="0.0.0.0",
                port=int(os.environ.get("PORT", "8080")), workers=1)
