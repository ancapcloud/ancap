from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SpliceSettlement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_acp: Decimal = Field(gt=0, le=100000, decimal_places=2)