from fastapi import FastAPI
from app.routes import stocks

app = FastAPI(
    title="Stock Sense AI",
    description="AI-powered stock analysis for the Indian stock market.",
    version="1.0.0"
)

app.include_router(stocks.router, prefix="/api/v1")

@app.get("/")
def read_root():
    return {"message": "Welcome to Stock Sense AI API"}
