from pydantic import BaseModel


class HealthOut(BaseModel):
    status: str
    database: bool
    opensearch: bool
    broker: bool
    search_indexes: dict[str, bool]
