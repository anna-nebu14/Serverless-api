from sqlalchemy import ForeignKey
from sqlalchemy import LargeBinary
from sqlalchemy import Engine
from typing import Optional
from sqlmodel import SQLModel, Field
from pydantic import EmailStr, BaseModel
from sqlalchemy import Column, Integer , String, DateTime

from database import Base
from typing import Dict
from datetime import datetime,timezone 
from enum import Enum


class User(SQLModel, table=True):
    __tablename__ = "users"
    email: str = Field(unique=True, index=True)
    hashed_password: str
    id: Optional[int] = Field(default=None, primary_key=True)
    balance: int = Field(default = 0) 
    is_kyc_verified: bool = Field(default=False)

class UserCreate(SQLModel):
    email: EmailStr
    password: str

class MediaContent(SQLModel,table=True):
    __tablename__ = "media_content"

    id: Optional[int] = Field(default=None, primary_key=True)
    title :str
    original_filename :str 
    created_at :datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    user_id : int =Field(foreign_key="users.id")
    file_data :bytes = Field(sa_column=Column(LargeBinary))
    file_type :str 

class ViewLog(SQLModel,table=True):
    __tablename__="view_logs"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    content_id: int = Field(foreign_key="media_content.id")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Follow(SQLModel, table=True):
    __tablename__ = "follows"
    #id: Optional[int] = Field(default=None, primary_key=True)
    follower_id: int = Field(foreign_key="users.id",primary_key=True)
    following_id: int = Field(foreign_key="users.id",primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class MediaContentRead(BaseModel):
    id: int
    title : str
    original_filename : str
    file_type : str
    created_at : datetime
    user_id : int
    
    class Config:
        from_attributes = True

class PayoutStatus(str,Enum):
    REQUESTED ="REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PENDING = "PENDING"
    
class PayoutRequest(SQLModel,table=True):
    __tablename__ = "payout_requests"
    id : Optional[int]= Field(default=None,primary_key=True)
    user_id : int = Field(foreign_key="users.id")
    amount : int
    status : PayoutStatus = Field(default=PayoutStatus.REQUESTED)
    method: str 
    details: str
    created_at: datetime = Field(default_factory=lambda:datetime.now(timezone.utc))
    
    