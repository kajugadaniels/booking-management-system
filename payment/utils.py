"""
KPay client utilities for Pluto Booking.

- Builds public callback URLs using SITE_URL (so webhooks work in dev with ngrok).
- Normalizes MSISDN (Rwanda): accepts 07... or 2507..., strips non-digits.
- Picks bank/operator for MoMo; auto-falls back to cards if phone isn't a valid Rwandan MoMo.
- Provides create_kpay_payment(...) and check_kpay_status(...).
"""

import os
import json
import logging
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urljoin

import requests
from django.urls import reverse

# ----- Environment / Config -----
KPAY_BASE_URL = os.getenv("KPAY_BASE_URL", "https://pay.esicia.com").rstrip("/") + "/"
KPAY_USERNAME = os.getenv("KPAY_USERNAME", "")
KPAY_PASSWORD = os.getenv("KPAY_PASSWORD", "")
KPAY_RETAILER_ID = os.getenv("KPAY_RETAILER_ID", "")  # e.g. "01", "02"
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")          # Provided by KPay (NOT a placeholder)
KPAY_LOGO_URL = os.getenv("KPAY_LOGO_URL", "")        # Optional logo on KPay checkout

# Bank/operator codes (override via .env if needed)
BANK_MTN = os.getenv("KPAY_BANK_ID_MTN", "63510")
BANK_AIRTEL = os.getenv("KPAY_BANK_ID_AIRTEL", "63514")
BANK_CARDS = os.getenv("KPAY_BANK_ID_CARDS", "000")

# Public base URL for callbacks (use an https tunnel in dev)
SITE_URL = os.getenv("SITE_URL")  # e.g. https://abcd-123.ngrok-free.app

# Requests session with Basic Auth
SESSION = requests.Session()
SESSION.auth = (KPAY_USERNAME, KPAY_PASSWORD)
SESSION.headers.update({"Content-Type": "application/json", "Accept": "application/json"})

# Default network timeout (seconds)
HTTP_TIMEOUT = 20


# ----- URL helpers -----
def _full_url(path: str = "/") -> str:
    """KPay endpoint: guide shows POSTing to the base host with action in payload."""
    return urljoin(KPAY_BASE_URL, path.lstrip("/"))


def _abs_url(request, url_name: str) -> str:
    """
    Build an absolute HTTPS URL for webhooks/redirects.
    If SITE_URL is set, we prefer it (works with tunnels in dev).
    """
    rel = reverse(url_name)
    if SITE_URL:
        return urljoin(SITE_URL.rstrip("/") + "/", rel.lstrip("/"))
    return request.build_absolute_uri(rel)


# ----- Phone and bank picking -----
def normalize_msisdn(raw: Optional[str]) -> str:
    """
    - Accepts '0788xxxxxx' or '250788xxxxxx' and returns '250788xxxxxx'.
    - Strips all non-digits.
    """
    if not raw:
        return ""
    number = "".join(ch for ch in raw if ch.isdigit())
    if number.startswith("250"):
        return number
    if number.startswith("07"):
        return "250" + number
    return number


def looks_like_rw_momo(msisdn: str) -> bool:
    """Very light check: Rwandan mobile money numbers start with 25007."""
    return msisdn.startswith("25007")


def pick_bank_id(msisdn: str, pmethod: str) -> str:
    """Choose bank/operator for KPay based on method and number."""
    if pmethod == "cc":
        return BANK_CARDS
    # Airtel usually 073..., MTN often 078/079. This is heuristic; cards flow ignores it.
    if msisdn.startswith("250073"):
        return BANK_AIRTEL
    if msisdn.startswith("250078") or msisdn.startswith("250079") or msisdn.startswith("25007"):
        return BANK_MTN
    # Default to MTN if uncertain
    return BANK_MTN


# ----- KPay API calls -----
def create_kpay_payment(
    *,
    request,
    refid: str,
    amount: int,
    details: str,
    customer_email: str,
    customer_name: str,
    customer_phone: Optional[str],
    pmethod: str = "momo",  # "momo" | "cc" | "bank" | "spenn" | "smartcash"
) -> Tuple[int, Dict[str, Any]]:
    """
    Create a payment on KPay.

    Returns:
        (status_code, dict) — dict should contain retcode==0, tid, url on success.

    Resilience:
    - If pmethod=="momo" but MSISDN isn't a valid Rwandan MoMo, we auto-switch to cards.
    - Logs both request outcome and response body for easier troubleshooting (dev).
    """
    # Normalize phone and optionally auto-switch to cards if not a valid Rwandan MoMo
    msisdn = normalize_msisdn(customer_phone or "")
    if pmethod == "momo" and not looks_like_rw_momo(msisdn):
        pmethod = "cc"  # fallback to cards if user has no usable MoMo number

    bankid = pick_bank_id(msisdn, pmethod)

    # Build public callback URLs
    returl = _abs_url(request, "payment:kpay_webhook")
    redirecturl = _abs_url(request, "payment:kpay_return")

    payload = {
        "action": "pay",
        "msisdn": msisdn or "250780000000",   # KPay requires a value; dummy is ignored for cards
        "email": customer_email or "",
        "details": details,
        "refid": refid,
        "amount": int(amount),
        "currency": "RWF",
        "cname": customer_name or "",
        "cnumber": KPAY_CNUMBER,              # MUST be your real merchant customer number
        "pmethod": pmethod,                   # momo | cc | bank | spenn | smartcash
        "retailerid": KPAY_RETAILER_ID,       # given by KPay (e.g. "01")
        "returl": returl,                     # webhook/postback
        "redirecturl": redirecturl,           # user-facing landing page
        "bankid": bankid,                     # operator/bank id (cards="000")
    }

    if KPAY_LOGO_URL:
        payload["logourl"] = KPAY_LOGO_URL

    try:
        res = SESSION.post(_full_url("/"), data=json.dumps(payload), timeout=HTTP_TIMEOUT)
        # Attempt JSON decode; if fails, raise to caller
        data = res.json()
        logging.info("KPay create response (%s): %s", res.status_code, data)
        return res.status_code, data
    except Exception as e:
        logging.exception("KPay create error: %s", e)
        # Consistent error return
        return 500, {"error": "network_error", "message": str(e)}


def check_kpay_status(
    *,
    tid: Optional[str] = None,
    refid: Optional[str] = None
) -> Tuple[int, Dict[str, Any]]:
    """
    Poll KPay for a payment status.

    Returns:
        (status_code, dict) — dict may contain 'statusid': "01" on success.
    """
    payload: Dict[str, Any] = {"action": "checkstatus"}
    if tid:
        payload["tid"] = tid
    if refid:
        payload["refid"] = refid

    try:
        res = SESSION.post(_full_url("/"), data=json.dumps(payload), timeout=HTTP_TIMEOUT)
        data = res.json()
        logging.info("KPay status response (%s): %s", res.status_code, data)
        return res.status_code, data
    except Exception as e:
        logging.exception("KPay checkstatus error: %s", e)
        return 500, {"error": "network_error", "message": str(e)}
