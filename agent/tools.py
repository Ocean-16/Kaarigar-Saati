
from dataclasses import dataclass
from typing import Callable, Optional
from uuid import uuid4


# P1: Voice and multilingual features

def mock_transcribe(audio, language="en"):
    if not isinstance(audio, str):
        raise ValueError("Mock transcription expects text")

    return audio


def mock_speak(text, language="en"):
    return text


# P2: Application and backend

def mock_capture_image():
    return f"mock_images/{uuid4()}.jpg"


def mock_save_product(data):
    return {
        "success": True,
        "product_id": str(uuid4()),
        "simulated": True
    }


def mock_submit_listing(payload, approval_id):
    if not approval_id:
        raise PermissionError("Approval is required")

    return {
        "success": True,
        "listing_id": str(uuid4()),
        "simulated": True
    }


# P3: Product intelligence

def mock_analyse_image(image):
    return {
        "attributes": {},
        "image_path": image,
        "simulated": True
    }


def mock_check_image_quality(image):
    return {
        "acceptable": True,
        "issues": [],
        "simulated": True
    }


def mock_generate_listing(product_data):
    preview = {
        "title": product_data.name,
        "description": product_data.description,
        "material": product_data.material,
        "price": product_data.price,
        "quantity": product_data.quantity,
        "category": product_data.category,
        "image_path": product_data.image_path,
        "simulated": True
    }
    for attribute in ("dimensions", "handmade"):
        value = getattr(product_data, attribute)
        if value is not None:
            preview[attribute] = value
    return preview


def mock_recommend_price(product_data):
    return {
        "recommended_price": None,
        "reason": "Market pricing data unavailable",
        "simulated": True
    }


def mock_prepare_payload(listing, marketplace):
    return {
        "marketplace": marketplace,
        "product": listing,
        "simulated": True
    }


# Tool registry

@dataclass
class AgentTools:

    transcribe: Callable = mock_transcribe
    speak: Callable = mock_speak

    capture_image: Optional[Callable] = mock_capture_image
    save_product: Callable = mock_save_product
    submit_listing: Callable = mock_submit_listing

    analyse_image: Callable = mock_analyse_image
    check_image_quality: Callable = mock_check_image_quality
    generate_listing: Callable = mock_generate_listing
    recommend_price: Callable = mock_recommend_price
    prepare_payload: Callable = mock_prepare_payload
    # Bind this callback to the authenticated Person 2 request identity.
    authorize: Optional[Callable] = None


    def check_access(self, action, session_id, context, approval_id=None):
        if self.authorize is None or self.authorize(
            action, session_id, context, approval_id
        ) is not True:
            raise PermissionError(f"Backend denied {action}")


tools = AgentTools()
