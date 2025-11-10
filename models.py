from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime

# Auth Models
class UserSignUp(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)

class UserSignIn(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UserResponse(BaseModel):
    id: str
    name: str
    email: str

# Prediction Models
class PredictRequest(BaseModel):
    today_time: float = Field(..., gt=0, example=12.85)
    weather_type: str = Field(..., example="Sunny")
    track_type: str = Field(..., example="Grass")

class PredictResponse(BaseModel):
    predicted_time: float
    benchmark: float
    gap: float
    probability: float
    verdict: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)