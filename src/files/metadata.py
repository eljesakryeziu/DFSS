
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class FileMetadata:
    file_id: str
    filename: str
    file_size: int
    file_type: str
    owner: str
    upload_date: datetime
    is_deleted: bool = False
    deletion_date: Optional[datetime] = None
    retention_until: Optional[datetime] = None
    chunk_map: Optional[dict] = None
    folder_id: Optional[str] = None
