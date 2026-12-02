"""Read-only intelligence catalog; no arbitrary or expensive remote execution."""
from fastapi import APIRouter
from .runtime import catalog

router = APIRouter(prefix="/api/intelligence", tags=["research-intelligence"])

@router.get("/models")
def list_intelligence_models():
    data = catalog()
    return {**data, "model_count": len(data["models"]),
            "predictive_validation": False,
            "data_injected": False,
            "runtime_scope": "LOCAL_PYTHON_RESEARCH"}
