import uvicorn
from fastapi import FastAPI

from anthropic_routes import router as anthropic_router
from openai_routes import router as openai_router

app = FastAPI(title="Agy API (OpenAI & Anthropic Compatible)")
app.include_router(openai_router)
app.include_router(anthropic_router)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
