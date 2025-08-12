import os
import json
import logging
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urljoin

import requests
from django.urls import reverse

KPAY_BASE_URL = os.getenv("KPAY_BASE_URL", "https://pay.esicia.com/").rstrip("/") + "/"
KPAY_USERNAME = os.getenv("KPAY_USERNAME", "")
KPAY_PASSWORD = os.getenv("KPAY_PASSWORD", "")
KPAY_RETAILER_ID = os.getenv("KPAY_RETAILER_ID", "")  # e.g. "02"
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")          # Provided by KPay
KPAY_LOGO_URL = os.getenv("KPAY_LOGO_URL", "")        # Optional
SITE_URL = os.getenv("SITE_URL")

# Bank codes from KPay guide
BANK_MTN = os.getenv("KPAY_BANK_ID_MTN", "63510")
BANK_AIRTEL = os.getenv("KPAY_BANK_ID_AIRTEL", "63514")
BANK_CARDS = os.getenv("KPAY_BANK_ID_CARDS", "000")

SESSION = requests.Session()
SESSION.auth = (KPAY_USERNAME, KPAY_PASSWORD)
SESSION.headers.update({"Content-Type": "application/json", "Accept": "application/json"})
SESSION.timeout = 20  # seconds

def _full_url(path: str = "/") -> str:
    # KPay docs show POSTing to the base with action in payload.
    return urljoin(KPAY_BASE_URL, path.lstrip("/"))

def _abs_url(request, path_name: str) -> str:
    from django.urls import reverse
    rel = reverse(path_name)
    if SITE_URL:
        from urllib.parse import urljoin
        return urljoin(SITE_URL.rstrip('/')+'/', rel.lstrip('/'))
    return request.build_absolute_uri(rel)

def normalize_msisdn(raw: Optional[str]) -> str:
    """
    KPay expects a phone starting with the country code and no '+'.
    If the number starts with '07...' we prefix '250'. Otherwise, keep as-is.
    """
    if not raw:
        return ""
    number = "".join(ch for ch in raw if ch.isdigit())
    if number.startswith("250"):
        return number
    if number.startswith("07"):
        return "250" + number
    return number

def pick_bank_id(msisdn: str, pmethod: str) -> str:
    if pmethod == "cc":
        return BANK_CARDS
    # simple Rwandan prefix heuristic
    if msisdn.startswith("25073"):
        return BANK_AIRTEL
    if msisdn.startswith("250078") or msisdn.startswith("250079") or msisdn.startswith("25007"):
        return BANK_MTN
    # default to MTN if unknown
    return BANK_MTN

def create_kpay_payment(
    *,
    request,
    refid: str,
    amount: int,
    details: str,
    customer_email: str,
    customer_name: str,
    customer_phone: Optional[str],
    pmethod: str = "momo",
) -> Tuple[int, Dict[str, Any]]:
    """
    Creates a payment on KPay. Returns (status_code, data_dict).
    On success (retcode == 0), you'll get keys: tid, url, refid, retcode.
    """
    msisdn = normalize_msisdn(customer_phone or "")
    bankid = pick_bank_id(msisdn, pmethod)

    returl = _abs_url(request, "payment:kpay_webhook")
    redirecturl = _abs_url(request, "payment:kpay_return")

    payload = {
        "action": "pay",
        "msisdn": msisdn or "250780000000",
        "email": customer_email,
        "details": details,
        "refid": refid,
        "amount": int(amount),
        "currency": "RWF",
        "cname": customer_name,
        "cnumber": KPAY_CNUMBER,
        "pmethod": pmethod,  # "momo" | "cc" | "bank" | "spenn" | "smartcash"
        "retailerid": KPAY_RETAILER_ID,
        "returl": returl,
        "redirecturl": redirecturl,
        "bankid": bankid,
    }

    if KPAY_LOGO_URL:
        payload["logourl"] = KPAY_LOGO_URL

    try:
        res = SESSION.post(_full_url("/"), data=json.dumps(payload), timeout=20)
        data = res.json()
        return res.status_code, data
    except Exception as e:
        logging.exception("KPay create error: %s", e)
        return 500, {"error": "network_error"}

def check_kpay_status(*, tid: Optional[str] = None, refid: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
    """
    Polls KPay for the status. Returns (status_code, data_dict).
    data_dict contains statusid: "01" (success) or error code otherwise.
    """
    payload = {"action": "checkstatus"}
    if tid:
        payload["tid"] = tid
    if refid:
        payload["refid"] = refid

    try:
        res = SESSION.post(_full_url("/"), data=json.dumps(payload), timeout=20)
        data = res.json()
        return res.status_code, data
    except Exception as e:
        logging.exception("KPay checkstatus error: %s", e)
        return 500, {"error": "network_error"}
