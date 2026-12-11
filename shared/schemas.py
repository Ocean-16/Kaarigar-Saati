
from dataclasses import dataclass, field
from typing import ContextManager, Optional, Protocol


@dataclass
class ProductData:
    name: Optional[str] = None
    material: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    quantity: Optional[int] = None
    category: Optional[str] = None
    dimensions: Optional[str] = None
    image_path: Optional[str] = None
    handmade: Optional[bool] = None


@dataclass
class AgentState:
    session_id: str
    language: str = "en"

    product: ProductData = field(default_factory=ProductData)
    history: list = field(default_factory=list)

    stage: str = "collecting_details"
    goal: str = "publish_listing"
    plan: list = field(default_factory=list)

    missing_fields: list = field(default_factory=list)
    confirmed_fields: list = field(default_factory=list)

    pending_action: Optional[str] = None
    permissions: dict = field(default_factory=dict)

    image_approved: bool = False
    camera_request: Optional[dict] = None  # UI directive, not camera permission

    listing: Optional[dict] = None
    listing_approved: bool = False

    marketplace: Optional[str] = None

    submission_payload: Optional[dict] = None
    submission_result: Optional[dict] = None
    submission_approved: bool = False

    error_count: int = 0
    human_required: bool = False

    public_subject: str = ""


@dataclass
class AgentResponse:
    message: str
    action: Optional[str] = None
    data: dict = field(default_factory=dict)
    requires_permission: bool = False


class AgentStorage(Protocol):
    """Person 2 adapter boundary. Serialize edits per authenticated session."""

    def edit(self, session_id: str) -> ContextManager[AgentState]: ...
