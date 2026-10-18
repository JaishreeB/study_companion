from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.services.llm import check_ollama_status
from app.core.database import engine, Base

# Import routers
from app.api.auth import router as auth_router
from app.api.subjects import router as subjects_router
from app.api.documents import router as documents_router
from app.api.chat import router as chat_router
from app.api.summaries import router as summaries_router
from app.api.study_aids import router as study_aids_router

# Creates the database tables automatically on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(subjects_router, prefix=settings.API_V1_STR)
app.include_router(documents_router, prefix=settings.API_V1_STR)
app.include_router(chat_router, prefix=settings.API_V1_STR)
app.include_router(summaries_router, prefix=settings.API_V1_STR)
app.include_router(study_aids_router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {"message": "Welcome to the Study Companion API. Go to /docs for Swagger UI."}

@app.get(f"{settings.API_V1_STR}/health")
async def health_check():
    ollama_status = await check_ollama_status()
    return {
        "status": "healthy",
        "database": "sqlite",
        "ollama": ollama_status
    }