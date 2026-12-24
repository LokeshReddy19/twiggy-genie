from pydantic import BaseModel, ConfigDict, Field


class PlaceOrderRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=20, max_length=100)
