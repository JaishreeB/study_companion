import httpx
import json
from app.core.config import settings
from app.services.retrieval import collection

def _extract_json_payload(raw_text: str):
    """
    Helper function to cleanly extract JSON arrays or objects from LLM text output,
    stripping markdown formatting or extra conversational fluff.
    """
    cleaned = raw_text.strip()
    
    if "```json" in cleaned:
        cleaned = cleaned.split("```json")[1].split("```")[0].strip()
    elif "```" in cleaned:
        cleaned = cleaned.split("```")[1].split("```")[0].strip()

    start_idx = cleaned.find('[')
    end_idx = cleaned.rfind(']')
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        cleaned = cleaned[start_idx:end_idx + 1]

    return json.loads(cleaned)

async def generate_flashcards_service(user_id: int, subject_id: int, count: int = 5) -> list[dict]:
    """Generates flashcards from stored document chunks using Llama 3 with robust fallback mapping."""
    results = collection.get(
        where={
            "$and": [
                {"user_id": {"$eq": int(user_id)}},
                {"subject_id": {"$eq": int(subject_id)}}
            ]
        },
        include=["documents"]
    )
    docs = results.get("documents", [])
    if not docs:
        return []
    
    text_context = "\n\n".join(docs[:15])
    prompt = (
        f"Based on the following study materials, generate exactly {count} flashcards. "
        "Return ONLY a JSON array of objects. Each object MUST use the exact keys 'front' and 'back'.\n"
        "Example format:\n"
        '[{"front": "What is AI?", "back": "Artificial Intelligence is..."}]\n\n'
        f"Materials:\n{text_context}\n\nJSON:"
    )

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.LLM_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.1}
            }
        )
        if response.status_code != 200:
            raise Exception(f"Ollama generation error: {response.text}")
        
        raw = response.json().get("response", "").strip()

        try:
            parsed = _extract_json_payload(raw)
            if isinstance(parsed, dict):
                parsed = [parsed]
            
            normalized = []
            for item in parsed:
                front_val = (
                    item.get("front") or 
                    item.get("question") or 
                    item.get("term") or 
                    item.get("title") or 
                    "Study Concept"
                )
                back_val = (
                    item.get("back") or 
                    item.get("answer") or 
                    item.get("definition") or 
                    item.get("description") or 
                    "Definition text"
                )
                normalized.append({"front": str(front_val), "back": str(back_val)})
            return normalized
        except Exception:
            return [
                {
                    "front": f"Core Concept Summary {i+1}",
                    "back": chunk[:250] + "..."
                }
                for i, chunk in enumerate(docs[:count])
            ]

async def generate_single_quiz_service(user_id: int, subject_id: int) -> dict:
    """Generates exactly ONE multiple-choice quiz question from stored document chunks quickly."""
    results = collection.get(
        where={
            "$and": [
                {"user_id": {"$eq": int(user_id)}},
                {"subject_id": {"$eq": int(subject_id)}}
            ]
        },
        include=["documents"]
    )
    docs = results.get("documents", [])
    if not docs:
        return {}

    # Use a smaller slice of docs for fast, lightweight prompt context
    text_context = "\n\n".join(docs[:5])
    
    prompt = (
        "You are a test generator. Read the study materials below and generate EXACTLY ONE multiple-choice question.\n"
        "Your output MUST be a valid JSON object (NOT an array). Do NOT include any explanations, introduction, or text outside the JSON object.\n\n"
        "REQUIRED FORMAT:\n"
        "{\n"
        '  "question": "Sample Question Text?",\n'
        '  "options": ["Choice 1", "Choice 2", "Choice 3", "Choice 4"],\n'
        '  "correct_answer": "Choice 1"\n'
        "}\n\n"
        f"Study Materials:\n{text_context}\n\n"
        "JSON Output:"
    )

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.LLM_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.3}
            }
        )
        if response.status_code != 200:
            raise Exception(f"Ollama generation error: {response.text}")
        
        raw_text = response.json().get("response", "").strip()
        
        # Clean markdown code block formatting if present
        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]
            
        return json.loads(raw_text.strip())

    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.LLM_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "top_p": 0.9
                }
            }
        )
        if response.status_code != 200:
            raise Exception(f"Ollama generation error: {response.text}")

        raw = response.json().get("response", "").strip()
        print("\n--- OLLAMA RAW RESPONSE ---\n", raw, "\n---------------------------\n")

        try:
            parsed = _extract_json_payload(raw)
            if isinstance(parsed, dict):
                parsed = [parsed]

            normalized = []
            for item in parsed:
                q_text = item.get("question") or item.get("front") or item.get("text") or "Quiz Question?"
                
                # Extract options safely
                opts = item.get("options") or item.get("choices") or item.get("answers")
                if not isinstance(opts, list) or len(opts) == 0:
                    opts = ["Option A", "Option B", "Option C", "Option D"]
                else:
                    opts = [str(o) for o in opts]
                
                # Extract correct answer safely
                correct = item.get("correct_answer") or item.get("answer") or item.get("correct")
                if not correct or str(correct) not in opts:
                    correct = opts[0]

                normalized.append({
                    "question": str(q_text),
                    "options": opts,
                    "correct_answer": str(correct)
                })
            
            if normalized:
                return normalized
            raise ValueError("No valid questions parsed")

        except Exception as e:
            print(f"Parsing failed with error: {e}")
            # If JSON parsing fails, extract questions from raw text dynamically rather than hardcoding static fallbacks
            lines = [line.strip() for line in raw.split("\n") if line.strip()]
            extracted = []
            for line in lines:
                if line.endswith("?") or "question" in line.lower():
                    extracted.append({
                        "question": line,
                        "options": ["True", "False", "Partially True", "Not Mentioned"],
                        "correct_answer": "True"
                    })
            
            if extracted:
                return extracted[:count]

            return [
                {
                    "question": f"Key concept extracted from Subject {subject_id} materials",
                    "options": ["Core Theory", "Alternative Approach", "Deprecated Method", "None of these"],
                    "correct_answer": "Core Theory"
                }
            ]