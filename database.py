import os

from sqlmodel import Session, SQLModel
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

load_dotenv()


DATABASE_URL = os.getenv("DATABASE_URL")
#if not DATABASE_URL:
   # raise ValueError("DATABASE_URL not found in environment variables")


engine = create_engine(
    DATABASE_URL, 
    echo=True,
    pool_recycle=3600,
    connect_args={"sslmode": "require"} 
)

def create_db_and_tables():
    
    SQLModel.metadata.create_all(engine)

def get_session():
    
    with Session(engine) as session:
        yield session

def get_db():
    db = Session(engine)
    try:
        yield db
    finally:
        db.close()