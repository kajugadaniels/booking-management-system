"""
KPay client utilities for Pluto Booking.

- Uses CARD checkout as the default (first option).
- Normalizes MSISDN (Rwanda): accepts 07... or 2507..., strips non-digits.
- Uses MoMo only when the number is a valid Rwandan mobile (078/072/073).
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
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")          # Provided by KPay
KPAY_LOGO_URL = os.getenv("KPAY_LOGO_URL", "")

# Bank/operator codes
BANK_MTN = os.getenv("KPAY_BANK_ID_MTN", "63510")
BANK_AIRTEL = os.getenv("KPAY_BANK_ID_AIRTEL", "63514")
BANK_CARDS = os.getenv("KPAY_BANK_ID_CARDS", "000")

SITE_URL = os.getenv("SITE_URL")  # e.g. https://your-domain.com

SESSION = requests.Session()
SESSION.auth = (KPAY_USERNAME, KPAY_PASSWORD)
SESSION.headers.update({"Content-Type": "application/json", "Accept": "application/json"})

HTTP_TIMEOUT = 20


# ----- URL helpers -----
def _full_url(path: str = "/") -> str:
    return urljoin(KPAY_BASE_URL, path.lstrip("/"))


def _abs_url(request, url_name: str) -> str:
    rel = reverse(url_name)
    if SITE_URL:
        return urljoin(SITE_URL.rstrip("/") + "/", rel.lstrip("/"))
    return request.build_absolute_uri(rel)


# ----- Phone helpers -----
def normalize_msisdn(raw: Optional[str]) -> str:
    """
    Return digits only, normalized to Rwandan international mobile form if possible:
    - '078xxxxxxx' -> '25078xxxxxxx'
    - '25078xxxxxxx' stays as is.
    """
    if not raw:
        return ""
    number = "".join(ch for ch in str(raw) if ch.isdigit())
    if number.startswith("250"):
        return number
    if number.startswith("07"):
        return "250" + number
    return number


def looks_like_rw_momo(msisdn: str) -> bool:
    """
    Rwandan mobile money numbers start with 25007 and must be one of:
    25078..., 25079..., 25072..., 25073...
    """
    if not msisdn.startswith("25007"):
        return False
    p3 = msisdn[3:6]
    return p3 in ("078", "079", "072", "073")


def _pick_bank_id(msisdn: str, pmethod: str) -> str:
    if pmethod == "cc":
        return BANK_CARDS
    # Airtel 072/073; MTN 078/079
    p3 = msisdn[3:6] if len(msisdn) >= 6 else ""
    if p3 in ("072", "073"):
        return BANK_AIRTEL
    if p3 in ("078", "079"):
        return BANK_MTN
    # Default to MTN when unsure (KPay ignores for cards anyway)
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
    pmethod: str = "cc",  # ✅ default to cards
) -> Tuple[int, Dict[str, Any]]:
    """
    Create a payment on KPay.

    Returns:
        (status_code, dict) — dict should contain retcode==0, tid, url on success.

    Behavior:
    - Default is CARD checkout (pmethod='cc').
    - If pmethod=='momo' but MSISDN is not a valid Rwanda MoMo, we auto-switch to cards.
    """
    # Normalize and decide final method
    msisdn = normalize_msisdn(customer_phone or "")
    if pmethod == "momo" and not looks_like_rw_momo(msisdn):
        pmethod = "cc"  # fallback to cards

    bankid = _pick_bank_id(msisdn, pmethod)

    # Callback URLs
    returl = _abs_url(request, "payment:kpay_webhook")
    redirecturl = _abs_url(request, "payment:kpay_return")

    payload: Dict[str, Any] = {
        "action": "pay",
        "msisdn": msisdn or "250780000000",  # required by KPay; ignored for cards
        "email": customer_email or "",
        "details": details,
        "refid": refid,
        "amount": int(amount),
        "currency": "RWF",
        "cname": customer_name or "",
        "cnumber": KPAY_CNUMBER,
        "pmethod": pmethod,                  # cc | momo | bank | spenn | smartcash
        "retailerid": KPAY_RETAILER_ID,
        "returl": returl,
        "redirecturl": redirecturl,
        "bankid": bankid,
    }
    if KPAY_LOGO_URL:
        payload["logourl"] = KPAY_LOGO_URL

    try:
        res = SESSION.post(_full_url("/"), data=json.dumps(payload), timeout=HTTP_TIMEOUT)
        data = res.json()
        logging.info("KPay create response (%s): %s", res.status_code, data)
        return res.status_code, data
    except Exception as e:
        logging.exception("KPay create error: %s", e)
        return 500, {"error": "network_error", "message": str(e)}


def check_kpay_status(*, tid: Optional[str] = None, refid: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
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
