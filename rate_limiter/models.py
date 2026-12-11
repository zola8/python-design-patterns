from pydantic import BaseModel


# ==========================================
# 2. Pydantic Models
# ==========================================
class ChatRequest(BaseModel):
    model: str
    messages: list[dict]


class ChatResponse(BaseModel):
    id: str
    object: str
    created: int
    model: str
    choices: list[dict]
