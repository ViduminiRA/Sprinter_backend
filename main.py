from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from datetime import timedelta
import joblib
import pandas as pd

from models import (
    UserSignUp, UserSignIn, Token, UserResponse,
    PredictRequest, PredictResponse
)
from auth import (
    hash_password, verify_password, create_access_token, get_current_user
)
from database import users_collection, predictions_collection
from config import (
    MODEL_PATH, FEATURES_PATH, BENCHMARK_TIME,
    ACCESS_TOKEN_EXPIRE_MINUTES
)

# Initialize FastAPI
app = FastAPI(
    title="Sprinter Prediction API",
    version="2.0.0",
    description="ML-powered sprinter performance prediction with authentication"
)

# CORS - Allow mobile app to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your mobile app domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load ML model at startup
model = joblib.load(MODEL_PATH)
feature_cols = joblib.load(FEATURES_PATH)

# ==================== AUTH ENDPOINTS ====================

@app.post("/signup", response_model=Token, status_code=status.HTTP_201_CREATED)
def signup(user: UserSignUp):
    # Check if user exists
    if users_collection.find_one({"email": user.email}):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    # Create user
    user_dict = {
        "name": user.name,
        "email": user.email,
        "password": hash_password(user.password),
        "created_at": pd.Timestamp.utcnow()
    }
    users_collection.insert_one(user_dict)

    # Create token
    access_token = create_access_token(
        data={"sub": user.email},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/signin", response_model=Token)
def signin(user: UserSignIn):
    db_user = users_collection.find_one({"email": user.email})

    if not db_user or not verify_password(user.password, db_user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    # Create token
    access_token = create_access_token(
        data={"sub": user.email},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/me", response_model=UserResponse)
def get_profile(current_user: dict = Depends(get_current_user)):
    return current_user

# ==================== PREDICTION ENDPOINT ====================

def build_feature_row(req: PredictRequest) -> pd.DataFrame:
    row = {col: 0 for col in feature_cols}

    if "Days" in row:
        row["Days"] = 1

    for col in feature_cols:
        if col.startswith("SP_"):
            row[col] = req.today_time

    wt_col = f"Weather_Type_{req.weather_type}"
    tt_col = f"Track_Type_{req.track_type}"
    if wt_col in row:
        row[wt_col] = 1
    if tt_col in row:
        row[tt_col] = 1

    return pd.DataFrame([row])[feature_cols]

def calculate_verdict(gap: float) -> tuple[float, str]:
    if gap <= 0.05:
        prob = 0.95
    elif gap <= 0.1:
        prob = 0.75
    elif gap <= 0.2:
        prob = 0.5
    elif gap <= 0.3:
        prob = 0.3
    else:
        prob = 0.1

    if gap <= 0.1:
        verdict = "Likely Winner"
    elif gap <= 0.3:
        verdict = "Top 3 Potential"
    else:
        verdict = "Needs Improvement"

    return prob, verdict

@app.post("/predict", response_model=PredictResponse)
def predict(
        req: PredictRequest,
        current_user: dict = Depends(get_current_user)
):
    try:
        features_df = build_feature_row(req)
        pred_time = float(model.predict(features_df)[0])
        gap = pred_time - BENCHMARK_TIME
        prob, verdict = calculate_verdict(gap)

        # Build response
        response = PredictResponse(
            predicted_time=round(pred_time, 4),
            benchmark=BENCHMARK_TIME,
            gap=round(gap, 4),
            probability=prob,
            verdict=verdict
        )

        # Optional: Save prediction history
        predictions_collection.insert_one({
            "user_id": current_user["id"],
            "user_email": current_user["email"],
            "input": req.dict(),
            "output": response.dict(),
            "timestamp": pd.Timestamp.utcnow()
        })

        return response

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Prediction failed: {str(e)}"
        )

# ==================== HEALTH CHECK ====================

@app.get("/")
def root():
    return {
        "message": "Sprinter Prediction API",
        "status": "running",
        "version": "2.0.0"
    }

@app.get("/health")
def health():
    return {"status": "healthy"}