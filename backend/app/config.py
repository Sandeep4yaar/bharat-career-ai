import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./bharat_career_ai.db")
INGESTION_API_KEY = os.getenv("INGESTION_API_KEY", "dev-ingestion-key-bharat-career-ai")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "*").split(",")
    if origin.strip()
]
