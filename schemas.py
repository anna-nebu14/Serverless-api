from pydantic import BaseModel
import datetime
from typing import Dict 


class MediaMetadata(BaseModel):
    id: int
    title: str
    original_filename: str
    created_at: datetime.datetime
    user_id: int
    file_type: str
    urls: Dict[str,str]

    class Config:
        from_attributes = True
