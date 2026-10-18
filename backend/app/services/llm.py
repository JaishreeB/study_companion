import httpx
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)

async def check_ollama_status() -> dict:
    """Checks if Ollama is running and verifies if required models are pulled."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if response.status_code != 200:
                return {"status": "error", "message": "Ollama is reachable but returned a non-200 status."}
            
            models = response.json().get("models", [])
            model_names = [m.get("name", "") for m in models]
            
            # Check for exact or base model matches (e.g. 'llama3:latest' or 'llama3')
            has_llama3 = any("llama3" in name for name in model_names)
            has_embedding = any(settings.EMBEDDING_MODEL in name for name in model_names)
            
            return {
                "status": "connected",
                "models_available": model_names,
                "llama3_ready": has_llama3,
                "embedding_ready": has_embedding
            }
        except httpx.ConnectError:
            return {"status": "offline", "message": "Could not connect to Ollama. Make sure Ollama desktop app is running."}
        except Exception as e:
            return {"status": "error", "message": str(e)}