import asyncio
import random
import httpx
from config import IAMI_AUTHENTICATE_URL, IAMI_CLIENT_ID, DEMO_MODE


async def call_web_authenticate(
    id_string: str,
    client_id: str = IAMI_CLIENT_ID,
    message: str = None,
) -> str:
    """
    Calls I Am I /WebAuthenticate endpoint asynchronously.
    Returns: "grant", "deny", "unregistered", "timeout", or "error"

    In DEMO_MODE: simulates a response with a 2-second async delay.
    """
    if DEMO_MODE:
        await asyncio.sleep(2)
        roll = random.random()
        if roll < 0.70:
            return "grant"
        elif roll < 0.90:
            return "deny"
        else:
            return "timeout"

    payload = {"id_string": id_string, "client_id": client_id}
    if message:
        payload["message"] = message

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(IAMI_AUTHENTICATE_URL, json=payload)
            resp.raise_for_status()
            return resp.json().get("result", "error")
    except httpx.TimeoutException:
        return "timeout"
    except httpx.HTTPError:
        return "error"
