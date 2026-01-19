
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from src.routes.auth_routes import router as auth_router
# from langchain_ollama import OllamaLLM
import json
import re

from dotenv import load_dotenv
load_dotenv()
import google.generativeai as genai
import os
from pydantic import BaseModel

class Item(BaseModel):
    name: str
    email:str

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("models/gemini-2.5-flash")

# for m in genai.list_models():
#     if "generateContent" in m.supported_generation_methods:
#         print(m.name)

app = FastAPI(title="Purchase Validator API")

# CORS para que el frontend pueda conectarse
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/auth", tags=["auth"])

# Modelo de datos de entrada
class PurchaseRequest(BaseModel):
    department: str
    item: str
    amount: float
    category: str
    justification: str

# Modelo de datos de salida
class ValidationResult(BaseModel):
    decision: str
    reasoning: str
    risk_level: str
    processing_time: str

# Inicializar Ollama ( no usarlo local, ahora usamos Gemini con su key)
# llm = OllamaLLM(model="llama3.2", temperature=0.3)

# Template del prompt para el agente
def create_validation_prompt(department: str, item: str, amount: float, category: str, justification: str) -> str:
    return f"""You are a procurement validation agent for a company. Analyze this purchase requisition:

Department: {department}
Item: {item}
Amount: ${amount}
Category: {category}
Justification: {justification}

Company policies:
- Amounts over $10,000 require special approval
- Justification must be clear and business-related
- Item must be appropriate for the department
- Watch for suspicious patterns (personal use, unclear needs)

Analyze and respond ONLY with a JSON object (no markdown, no extra text):
{{
  "decision": "APPROVED" or "REJECTED" or "NEEDS_REVIEW",
  "reasoning": "brief explanation in 1-2 sentences",
  "risk_level": "low" or "medium" or "high"
}}"""

@app.get("/")
def root():
    return {
        "message": "Purchase Validator API",
        "status": "running",
        "endpoints": {
            "validate": "/validate (POST)",
            "health": "/health (GET)"
        }
    }

@app.get("/status")
def health_check():
    try:
        model.generate_content("ping")
        return {"status": "OK", "gemini": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


@app.post("/validate", response_model=ValidationResult)
async def validate_purchase(request: PurchaseRequest):
    """Validar una requisición de compra usando el agente de IA"""
    
    try:
        # Crear el prompt
        prompt = create_validation_prompt(
            request.department,
            request.item,
            request.amount,
            request.category,
            request.justification
        )
        
        # Llamar al LLM
        response = model.generate_content(prompt)
        cleaned_response = response.text.strip()

        if cleaned_response.startswith("```json"):
           cleaned_response = cleaned_response.replace("```json", "").replace("```", "").strip()
        elif cleaned_response.startswith("```"):
            cleaned_response = cleaned_response.replace("```", "").strip()

        
        # Parsear JSON
        try:
            result = json.loads(cleaned_response)
        except json.JSONDecodeError:
            # Si el LLM no devolvió JSON válido, extraer con regex
            decision_match = re.search(r'"decision":\s*"([^"]+)"', cleaned_response)
            reasoning_match = re.search(r'"reasoning":\s*"([^"]+)"', cleaned_response)
            risk_match = re.search(r'"risk_level":\s*"([^"]+)"', cleaned_response)
            
            result = {
                "decision": decision_match.group(1) if decision_match else "NEEDS_REVIEW",
                "reasoning": reasoning_match.group(1) if reasoning_match else cleaned_response[:200],
                "risk_level": risk_match.group(1) if risk_match else "medium"
            }
        
        return ValidationResult(
            decision=result.get("decision", "NEEDS_REVIEW"),
            reasoning=result.get("reasoning", "Analysis completed"),
            risk_level=result.get("risk_level", "medium"),
            processing_time="< 1 second"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing request: {str(e)}")

# Endpoint adicional para testear sin frontend
@app.post("/validate-test")
async def validate_test():
    """Endpoint de prueba con datos hardcodeados"""
    test_request = PurchaseRequest(
        department="Marketing",
        item="Adobe Creative Cloud License",
        amount=5000.0,
        category="Software",
        justification="Need for Q1 campaign design work"
    )
    
    return await validate_purchase(test_request)

if __name__ == "__main__":
    import uvicorn
    # uvicorn.run(app, host="0.0.0.0", port=8000)
    uvicorn.run(app, host="127.0.0.1", port=8000)