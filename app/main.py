from fastapi import FastAPI
from app.routes.router import api_router

app = FastAPI(
    title="SNIP API",
    description="SNIP Backend API",
)

app.include_router(api_router)


@app.get("/", tags=["09. Health Check"])
def home():
    return {
        "message": "SNIP API is running successfully",
        "status": "healthy",
        "docs": "/docs"
    }