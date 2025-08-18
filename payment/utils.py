"""
KPay client utilities for Pluto Booking.

- CARD checkout is available; MoMo requires a valid Rwandan MSISDN.
- Normalize MSISDN (Rwanda): accepts 078/079/072/073 (local) or 25078/25079/25072/25073 (intl).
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


def _full_url(path: str = "/") -> str:
    return urljoin(KPAY_BASE_URL, path.lstrip("/"))


def _abs_url(request, url_name: str) -> str:
    rel = reverse(url_name)
    if SITE_URL:
        return urljoin(SITE_URL.rstrip("/") + "/", rel.lstrip("/"))
    return request.build_absolute_uri(rel)


# ----- Phone helpers -----
def normalize_msisdn(raw: Optional[str]) -> str:
    if not raw:
        return ""
    number = "".join(ch for ch in str(raw) if ch.isdigit())
    if number.startswith("250"):
        return number
    if number.startswith("07"):
        return "250" + number
    return number


def looks_like_rw_momo(msisdn: str) -> bool:
    if not msisdn or len(msisdn) != 12:
        return False
    return msisdn.startswith(("25072", "25073", "25078", "25079"))


def validate_and_normalize_momo(raw: Optional[str]) -> Tuple[bool, str, str]:
    norm = normalize_msisdn(raw or "")
    if looks_like_rw_momo(norm):
        return True, norm, ""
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
    pmethod: str = "cc",
) -> Tuple[int, Dict[str, Any]]:
    msisdn = normalize_msisdn(customer_phone or "")

    if pmethod == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn)
        if not ok:
            return 400, {"error": "invalid_msisdn", "message": err}
        msisdn = normalized

    bankid = _pick_bank_id(msisdn, pmethod)

    returl = _abs_url(request, "payment:kpay_webhook")
    redirecturl = _abs_url(request, "payment:kpay_redirect")  # <- fixed route name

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
