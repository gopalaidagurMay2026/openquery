from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.core.auth import AuthUser, optional_auth

router = APIRouter()


class UserProfile(BaseModel):
    id: str
    email: str
    name: str
    subscription_tier: str
    queries_used: int
    queries_limit: int
    monthly_spend: float


@router.get("/user/profile", response_model=UserProfile)
async def get_user_profile(user: Optional[AuthUser] = Depends(optional_auth)):
    """Get current user profile. Returns demo profile if not authenticated."""
    if user:
        # In a full implementation, we'd query the database here
        return UserProfile(
            id=user.clerk_id,
            email=user.email,
            name=user.name,
            subscription_tier=user.subscription_tier,
            queries_used=0,
            queries_limit=50,
            monthly_spend=0.0,
        )
    # Demo mode
    return UserProfile(
        id="demo_user",
        email="demo@aiqueryrouter.com",
        name="Demo User",
        subscription_tier="FREE",
        queries_used=0,
        queries_limit=50,
        monthly_spend=0.0,
    )


class FeedbackRequest(BaseModel):
    query_id: str
    rating: int  # 1 or -1


@router.post("/feedback")
async def submit_feedback(request: FeedbackRequest, user: Optional[AuthUser] = Depends(optional_auth)):
    """Submit feedback for a query response."""
    return {"status": "success", "user": user.clerk_id if user else "demo"}


@router.get("/auth/status")
async def auth_status(user: Optional[AuthUser] = Depends(optional_auth)):
    """Check if user is authenticated."""
    if user:
        return {
            "authenticated": True,
            "user_id": user.clerk_id,
            "email": user.email,
            "name": user.name,
            "tier": user.subscription_tier,
        }
    return {"authenticated": False, "mode": "demo"}
