from pydantic import BaseModel, ConfigDict


class ImportRowError(BaseModel):
    row: int
    field: str
    message: str


class ProductImportSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_rows: int
    successful_rows: int
    skipped_rows: int
    errors: list[ImportRowError]
