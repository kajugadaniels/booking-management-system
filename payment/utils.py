"""
KPay client utilities for Pluto Booking.

- CARD checkout is available; MoMo requires a valid Rwandan MSISDN.
- Normalize MSISDN (Rwanda): accepts 078/079/072/073 (local) or 25078/25079/25072/25073 (intl).
- Do NOT auto-switch methods: if MoMo number is invalid, the caller must handle it.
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
KPAY_RETAILER_ID = os.getenv("KPAY_RETAILER_ID", "")
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")
KPAY_LOGO_URL = os.getenv("KPAY_LOGO_URL", "")

BANK_MTN = os.getenv("KPAY_BANK_ID_MTN", "63510")
BANK_AIRTEL = os.getenv("KPAY_BANK_ID_AIRTEL", "63514")
BANK_CARDS = os.getenv("KPAY_BANK_ID_CARDS", "000")

SITE_URL = os.getenv("SITE_URL")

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
    Valid Rwanda MoMo international prefixes:
    MTN:    25078..., 25079...
    Airtel: 25072..., 25073...
    """
    if not msisdn or len(msisdn) != 12:
        return False
    return msisdn.startswith(("25072", "25073", "25078", "25079"))


def validate_and_normalize_momo(raw: Optional[str]) -> Tuple[bool, str, str]:
    """
    Validate a MoMo number and return (ok, normalized, error_message).
    Accepted inputs:
      - local: 078/079/072/073 + 7 digits
      - intl : 25078/25079/25072/25073 + 7 digits
    Always returns normalized intl format on success (2507XXXXXXXX).
    """
    norm = normalize_msisdn(raw or "")
    if looks_like_rw_momo(norm):
        return True, norm, ""
    # Helpful, explicit message that includes the user's sanitized attempt
    hint = f" (you entered {norm})" if norm else ""
    return (
        False,
        "",
        "Invalid Mobile Money number. Use 078/079 (MTN) or 072/073 (Airtel) in local format, "
        f"or 25078/25079/25072/25073 in international format. Example: 0781234567 or 250781234567{hint}."
    )



def _pick_bank_id(msisdn: str, pmethod: str) -> str:
    if pmethod == "cc":
        return BANK_CARDS
    # detect operator by intl prefix
    if msisdn.startswith(("25072", "25073")):
        return BANK_AIRTEL
    if msisdn.startswith(("25078", "25079")):
        return BANK_MTN
    return BANK_MTN  # default if uncertain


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
    pmethod: str = "cc",  # caller chooses: "cc" | "momo"
) -> Tuple[int, Dict[str, Any]]:
    """
    Create a payment on KPay.

    Returns:
        (status_code, dict) — dict contains retcode==0, tid, url on success.

    NOTE: If pmethod=="momo" the caller must pass a valid Rwandan MoMo MSISDN.
    We validate here and return 400 + helpful message if invalid.
    """
    msisdn = normalize_msisdn(customer_phone or "")

    if pmethod == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn)
        if not ok:
            return 400, {"error": "invalid_msisdn", "message": err}
        msisdn = normalized

    bankid = _pick_bank_id(msisdn, pmethod)

    returl = _abs_url(request, "payment:kpay_webhook")
    redirecturl = _abs_url(request, "payment:kpay_return")

    payload: Dict[str, Any] = {
        "action": "pay",
        "msisdn": msisdn or "250780000000",  # required by KPay, ignored for cards
        "email": customer_email or "",
        "details": details,
        "refid": refid,
        "amount": int(amount),
        "currency": "RWF",
        "cname": customer_name or "",
        "cnumber": KPAY_CNUMBER,
        "pmethod": pmethod,                  # 'momo' or 'cc'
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
