from fastapi import APIRouter

router = APIRouter()
@router.get("/login")
def status():
    return {"status": "Authentication service is running"}

