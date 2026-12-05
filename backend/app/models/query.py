from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Text, Boolean
from app.core.database import Base


class Query(Base):
    __tablename__ = "queries"

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=True, index=True)
    query_text = Column(Text, nullable=False)
    response_text = Column(Text, nullable=True)
    provider = Column(String, nullable=False)
    model = Column(String, nullable=False)
    cost = Column(Float, default=0.0)
    latency = Column(Float, default=0.0)
    tokens_used = Column(Integer, default=0)
    quality_score = Column(Float, nullable=True)
    cached = Column(Boolean, default=False)
    synthesis_used = Column(Boolean, default=False)
    status = Column(String, default="completed")
    created_at = Column(DateTime, default=datetime.utcnow)
