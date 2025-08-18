import json
import logging
import requests
from django.conf import settings
from typing import Optional, Dict, Any
from requests.auth import HTTPBasicAuth

logger = logging.getLogger(__name__)

class KPayError(Exception):
    pass

class KPayClient:
    def __init__(self):
        self.base_url = settings.KPAY_BASE_URL.rstrip("/") + "/"
        self.auth = HTTPBasicAuth(settings.KPAY_USERNAME, settings.KPAY_PASSWORD)
        self.timeout = (settings.KPAY_CONNECT_TIMEOUT, settings.KPAY_READ_TIMEOUT)

    def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        All KPay calls are POSTed as JSON with HTTP Basic Auth. (Guide)
        """
        # Basic Authorization header + JSON POST per guide
        # Live: pay.esicia.rw; Sandbox: pay.esicia.com
        # Authentication via Basic Auth. :contentReference[oaicite:4]{index=4}
        headers = {"Content-Type": "application/json"}
        resp = requests.post(self.base_url, json=payload, auth=self.auth, headers=headers, timeout=self.timeout)
        try:
            data = resp.json()
        except Exception:
            logger.exception("Failed to parse KPay response: %s", resp.text[:500])
            raise KPayError("Invalid KPay response")

        # Surface remote errors nicely
        if resp.status_code != 200:
            raise KPayError(f"KPay HTTP {resp.status_code}: {data}")

        return data

    def pay(self, *, msisdn: str, email: str, details: str, refid: str, amount: int,
            cname: str, cnumber: str, pmethod: str, bankid: str) -> Dict[str, Any]:
        """
        Initiate a payment (momo or cc). Required fields per spec. :contentReference[oaicite:5]{index=5} :contentReference[oaicite:6]{index=6}
        """
        payload = {
            "action": "pay",
            "msisdn": msisdn,
            "email": email,
            "details": details,
            "refid": refid,
            "amount": amount,
            "currency": "RWF",
            "cname": cname,
            "cnumber": cnumber,
            "pmethod": pmethod,  # 'momo' or 'cc'
            "retailerid": settings.KPAY_RETAILER_ID,
            "returl": settings.KPAY_RETURL,          # webhook (postback) :contentReference[oaicite:7]{index=7}
            "redirecturl": settings.KPAY_REDIRECT_URL,  # browser redirect after card payments :contentReference[oaicite:8]{index=8}
            "bankid": bankid,  # e.g. 63510 (MTN), 63514 (Airtel), 000 (Visa/MasterCard) :contentReference[oaicite:9]{index=9}
        }
        logger.debug("KPay pay payload: %s", json.dumps(payload))
        return self._post(payload)

    def check_status(self, *, refid: Optional[str] = None, tid: Optional[str] = None) -> Dict[str, Any]:
        """
        Poll transaction status (use either tid or refid). :contentReference[oaicite:10]{index=10}
        """
        payload: Dict[str, Any] = {"action": "checkstatus"}  # required action :contentReference[oaicite:11]{index=11}
        if refid:
            payload["refid"] = refid
        if tid:
            payload["tid"] = tid
        return self._post(payload)

def guess_bankid_for_msisdn(msisdn: str) -> str:
    """
    Simple helper to select bankid by Rwandan MoMo prefix.
    MTN prefixes (e.g. 078/079) => 63510; Airtel (072/073) => 63514. (Your UI hints match this.)
    """
    normalized = msisdn.strip()
    # Allow numbers like "250788..." or "0788..." or "788..."
    if normalized.startswith("+"):  # drop plus
        normalized = normalized[1:]
    if normalized.startswith("250"):
        national = normalized[3:]
    else:
        national = normalized

    if national.startswith(("078", "079")):
        return "63510"  # MTN MOBILE MONEY :contentReference[oaicite:12]{index=12}
    if national.startswith(("072", "073")):
        return "63514"  # AIRTEL MONEY :contentReference[oaicite:13]{index=13}
    # Default to MTN if unknown
    return "63510"
