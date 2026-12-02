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
            # TalkSasa v3 commonly returns status="success" with a queued message.
            # Other account/API versions return status=true and responseCode 0200/0201.
            if isinstance(result, dict):
                status_value = result.get("status")
                status_text = str(status_value).strip().lower()
                code = str(result.get("responseCode", result.get("response_code", ""))).strip()
                success = (
                    status_value is True
                    or status_text in ("success", "successful", "queued", "accepted")
                    or code in ("0200", "0201")
                )
                if success:
                    nested = result.get("data") if isinstance(result.get("data"), dict) else {}
                    return {
                        "accepted": True,
                        "provider": "talksasa",
                        "message_id": result.get("messageId") or result.get("message_id") or nested.get("messageId") or nested.get("message_id"),
                        "result": result,
                    }
                if status_value is False or status_text in ("error", "failed", "failure", "rejected") or (code and code not in ("0200", "0201")):
                    reason = str(result.get("message") or result.get("error") or "SMS request was not accepted")[:240]
                    raise HTTPException(status_code=502, detail=f"TalkSasa did not accept the SMS: {reason}")
            # An unrecognised response is not proof that the provider queued the SMS.
            raise HTTPException(status_code=502, detail="TalkSasa returned an unrecognised response; check the API response format")
    except httpx.HTTPStatusError as exc:
        # Do not expose the API token or raw request headers in logs/responses.
        raise HTTPException(
            status_code=502,
            detail=f"TalkSasa rejected the SMS request (HTTP {exc.response.status_code})",
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not connect to TalkSasa SMS gateway")
