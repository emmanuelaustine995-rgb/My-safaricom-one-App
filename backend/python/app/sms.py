import httpx
from fastapi import HTTPException

from .settings import settings


async def send_sms(recipient: str, message: str) -> dict:
    """Send one transactional SMS through TalkSasa using Render environment settings."""
    if not settings.talksasa_api_key or not settings.talksasa_sender_id:
        raise HTTPException(status_code=503, detail="TalkSasa SMS is not configured")

    base_url = settings.talksasa_base_url.rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(status_code=503, detail="TalkSasa API URL must use HTTPS")

    payload = {
        "recipient": recipient,
        "sender_id": settings.talksasa_sender_id,
        "type": "plain",
        "message": message,
    }
    headers = {
        "Authorization": f"Bearer {settings.talksasa_api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{base_url}/sms/send",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            try:
                result = response.json()
            except ValueError:
                result = {"provider_response": response.text[:500]}
            return {"accepted": True, "provider": "talksasa", "result": result}
    except httpx.HTTPStatusError as exc:
        # Do not expose the API token or raw request headers in logs/responses.
        raise HTTPException(
            status_code=502,
            detail=f"TalkSasa rejected the SMS request (HTTP {exc.response.status_code})",
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not connect to TalkSasa SMS gateway")
