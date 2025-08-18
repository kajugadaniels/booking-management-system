# payment/utils.py
import os
import json
import uuid
import logging
import requests
from typing import Optional, Tuple, Dict, Any
from requests.auth import HTTPBasicAuth

# ------------------------------------------------------------------
# KPay configuration (env-driven)
# Live  : https://pay.esicia.rw
# Sandbox: https://pay.esicia.com
# ------------------------------------------------------------------
KPAY_BASE_URL = os.getenv("KPAY_BASE_URL", "https://pay.esicia.com").rstrip("/")
KPAY_USERNAME = os.getenv("KPAY_USERNAME", "")
KPAY_PASSWORD = os.getenv("KPAY_PASSWORD", "")
KPAY_RETAILER_ID = os.getenv("KPAY_RETAILER_ID", "")
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")  # optional default customer number
KPAY_LOGO_URL = os.getenv("KPAY_LOGO_URL", "")

# Bank IDs (override via .env; sensible defaults provided)
BANK_IDS: Dict[str, str] = {
    "mtn":       os.getenv("KPAY_BANK_ID_MTN", "63510"),
    "airtel":    os.getenv("KPAY_BANK_ID_AIRTEL", "63514"),
    "card":      os.getenv("KPAY_BANK_ID_CARDS", "000"),   # Visa/Mastercard
    "spenn":     os.getenv("KPAY_BANK_ID_SPENN", "63502"),
    "smartcash": os.getenv("KPAY_BANK_ID_SMARTCASH", "63501"),
}

# Timeouts (connect, read)
HTTP_TIMEOUT = (10, 30)


def build_refid() -> str:
    """Create a unique refid for KPay (used as our invoice_number)."""
    return uuid.uuid4().hex


def _kpay_post(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """
    POST a JSON payload to the KPay root endpoint using Basic Auth.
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
    pmethod: str,         # 'momo' | 'cc' | 'bank' | 'spenn' | 'smartcash'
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
    On success KPay returns { retcode: 0, tid: "...", url: "..."? }.
    """
    assert pmethod in ("momo", "cc", "bank", "spenn", "smartcash")

    payload: Dict[str, Any] = {
        "action": "pay",
        "msisdn": msisdn or "",                # required for MoMo
        "email": email or "",
        "details": description,
        "refid": refid,                        # our unique reference
        "amount": int(amount),
        "currency": currency,
        "cname": cname or "Guest",
        "cnumber": cnumber or KPAY_CNUMBER or str(uuid.uuid4().int)[:9],
        "pmethod": pmethod,
        "retailerid": KPAY_RETAILER_ID,
        "returl": returl,                      # webhook
        "redirecturl": redirecturl,            # final redirect
        "bankid": bankid,
    }

    logo = (logourl or KPAY_LOGO_URL or "").strip()
    if logo:
        payload["logourl"] = logo

    return _kpay_post(payload)


def check_status(*, refid: Optional[str] = None, tid: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
    """Check transaction status with KPay (action='checkstatus')."""
    payload: Dict[str, Any] = {"action": "checkstatus"}
    if tid:
        payload["tid"] = tid
    if refid:
        payload["refid"] = refid
    return _kpay_post(payload)


def map_kpay_status_to_app(statusid: Optional[str], statusdesc: Optional[str] = None) -> str:
    """
    Map KPay status to our app's tri-state: 'success' | 'failed' | 'pending'.

    Primary mapping is by statusid (from KPay docs):
      - '01' => success
      - '02' => failed
      - '03' / None / others => pending

    As a convenience, we also look at human-readable status description to
    catch common cases:
      - contains 'success'/'approved' -> success
      - contains 'invalid pin'/'declined'/'rejected'/'expired' -> failed
    """
    sid = (statusid or "").strip()
    if sid == "01":
        return "success"
    if sid == "02":
        return "failed"
    if sid == "03":
        return "pending"

    d = (statusdesc or "").lower()
    if any(w in d for w in ("success", "approved")):
        return "success"
    if any(w in d for w in ("invalid pin", "declined", "rejected", "expired", "reversed", "failed")):
        return "failed"

    return "pending"
