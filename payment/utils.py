import os
import json
import uuid
import logging
import requests
from typing import Optional, Tuple, Dict, Any
from requests.auth import HTTPBasicAuth
from datetime import datetime, timedelta
from django.conf import settings

# --- KPay configuration (see API guide) ---
# Live  : https://pay.esicia.rw
# Sandbox: https://pay.esicia.com
# Auth: Basic (username, password), IP whitelisting
KPAY_BASE_URL = os.getenv("KPAY_BASE_URL", "https://pay.esicia.com").rstrip("/")
KPAY_USERNAME = os.getenv("KPAY_USERNAME", "")
KPAY_PASSWORD = os.getenv("KPAY_PASSWORD", "")
KPAY_RETAILER_ID = os.getenv("KPAY_RETAILER_ID", "")
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")  # Customer number at processor level (if provided)

# Bank codes (from KPay doc)
BANK_IDS = {
    "mtn": "63510",
    "airtel": "63514",
    "card": "000",        # Visa/Mastercard
    "spenn": "63502",
    "smartcash": "63501",
}
# Timeouts for gateway calls
HTTP_TIMEOUT = (10, 30)  # (connect, read)

def build_refid() -> str:
    """Create a unique refid for KPay (used as our invoice_number)."""
    return uuid.uuid4().hex

def _kpay_post(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """
    POST a JSON payload to KPay root endpoint using Basic Auth.
    Returns (status_code, json_data).
    """
    url = f"{KPAY_BASE_URL}/"
    try:
        resp = requests.post(
            url,
            json=payload,
            auth=HTTPBasicAuth(KPAY_USERNAME, KPAY_PASSWORD),
            timeout=HTTP_TIMEOUT,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            data = resp.json()
        except ValueError:
            data = {"error": "Invalid JSON from KPay", "text": resp.text[:1000]}
        return resp.status_code, data
    except requests.RequestException as e:
        logging.exception("KPay network error")
        return 503, {"error": "Network error", "detail": str(e)}

def initiate_payment(
    *,
    refid: str,
    amount: int,
    description: str,
    email: str,
    cname: str,
    pmethod: str,
    bankid: str,
    returl: str,
    redirecturl: str,
    msisdn: Optional[str] = None,
    cnumber: Optional[str] = None,
    currency: str = "RWF",
    logourl: Optional[str] = None,
) -> Tuple[int, Dict[str, Any]]:
    """
    Initiate a payment with KPay (action='pay').
    Returns (status_code, response_json). On success retcode=0 and possibly a 'url' for card checkout,
    and a 'tid' for the created transaction. (See KPay docs.)  :contentReference[oaicite:8]{index=8}
    """
    assert pmethod in ("momo", "cc", "bank", "spenn", "smartcash")
    payload = {
        "action": "pay",
        "msisdn": msisdn or "",                  # required for MoMo
        "email": email,
        "details": description,
        "refid": refid,                          # your unique reference
        "amount": int(amount),
        "currency": currency,
        "cname": cname,
        "cnumber": cnumber or KPAY_CNUMBER or str(uuid.uuid4().int)[:9],
        "pmethod": pmethod,
        "retailerid": KPAY_RETAILER_ID,
        "returl": returl,                        # webhook
        "redirecturl": redirecturl,              # final redirect
        "bankid": bankid,
    }
    if logourl:
        payload["logourl"] = logourl

    return _kpay_post(payload)

def check_status(*, refid: Optional[str] = None, tid: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
    """
    Check transaction status with KPay (action='checkstatus').
    KPay recommends relying on checkstatus for the source of truth.  :contentReference[oaicite:9]{index=9}
    """
    payload = {"action": "checkstatus"}
    if tid:
        payload["tid"] = tid
    if refid:
        payload["refid"] = refid
    return _kpay_post(payload)

def map_kpay_status_to_app(statusid: Optional[str]) -> str:
    """
    Map KPay statusid to our app status.
    - '01' => success
    - '02' => failed
    - '03' or None/others => pending
    (KPay error/status codes reference.) :contentReference[oaicite:10]{index=10}
    """
    if statusid == "01":
        return "success"
    if statusid == "02":
        return "failed"
    return "pending"
