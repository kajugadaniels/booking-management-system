import json
import logging
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urljoin

import requests
from django.conf import settings
from django.urls import reverse

logger = logging.getLogger(__name__)

# ---- HTTP config ----
HTTP_TIMEOUT = (settings.KPAY_CONNECT_TIMEOUT, settings.KPAY_READ_TIMEOUT)

def _session() -> requests.Session:
    """
    Fresh session per request (safe for gunicorn/uwsgi workers).
    Uses Basic Auth + JSON headers as per KPay guide.
    """
    s = requests.Session()
    s.auth = (settings.KPAY_USERNAME, settings.KPAY_PASSWORD)
    s.headers.update({"Content-Type": "application/json", "Accept": "application/json"})
    return s

def _full_url(path: str = "/") -> str:
    """
    Always join against the base URL which ends with a slash.
    """
    base = settings.KPAY_BASE_URL.rstrip("/") + "/"
    return urljoin(base, path.lstrip("/"))

def _abs_url(request, url_name: str) -> str:
    """
    Absolute URL for our public endpoints (webhook/redirect).
    Prefers SITE_URL when provided; else uses request.build_absolute_uri.
    """
    rel = reverse(url_name)
    site = getattr(settings, "SITE_URL", "") or ""
    if site:
        return urljoin(site.rstrip("/") + "/", rel.lstrip("/"))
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
    return len(msisdn) == 12 and msisdn.startswith(("25072", "25073", "25078", "25079"))

def validate_and_normalize_momo(raw: Optional[str]) -> Tuple[bool, str, str]:
    norm = normalize_msisdn(raw or "")
    if looks_like_rw_momo(norm):
        return True, norm, ""
    hint = f" (you entered {norm})" if norm else ""
    return (
        False,
        "",
        "Invalid Mobile Money number. Use 078/079 (MTN) or 072/073 (Airtel), "
        f"or 25078/25079/25072/25073. Example: 0781234567 or 250781234567{hint}."
    )

def _pick_bank_id(msisdn: str, pmethod: str) -> str:
    if pmethod == "cc":
        return "000"  # Visa/Mastercard
    if msisdn.startswith(("25072", "25073")):
        return "63514"  # Airtel Money
    if msisdn.startswith(("25078", "25079")):
        return "63510"  # MTN MoMo
    return "63510"

# ---- Core KPay calls ----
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
    """
    Initiate a payment with KPay (card or mobile money).
    Returns (http_status_code, parsed_json_dict)
    """
    msisdn = normalize_msisdn(customer_phone or "")
    if pmethod == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn)
        if not ok:
            return 400, {"error": "invalid_msisdn", "message": err}
        msisdn = normalized

    bankid = _pick_bank_id(msisdn, pmethod)

    payload: Dict[str, Any] = {
        "action": "pay",
        "msisdn": msisdn or "250780000000",  # benign default for card
        "email": customer_email or "",
        "details": details,
        "refid": refid,
        "amount": int(amount),
        "currency": "RWF",
        "cname": customer_name or "",
        "cnumber": getattr(settings, "KPAY_CNUMBER", ""),
        "pmethod": pmethod,  # 'momo' or 'cc'
        "retailerid": settings.KPAY_RETAILER_ID,
        "returl": _abs_url(request, "payment:kpay_webhook"),
        "redirecturl": _abs_url(request, "payment:kpay_redirect"),
        "bankid": bankid,
    }

    logo = getattr(settings, "KPAY_LOGO_URL", "")
    if logo:
        payload["logourl"] = logo

    url = _full_url("/")
    try:
        logger.info(
            "KPay create: POST %s ref=%s method=%s amount=%s retailer=%s as %s",
            url, refid, pmethod, amount, settings.KPAY_RETAILER_ID, settings.KPAY_USERNAME
        )
        s = _session()
        # Use json= to let requests set Content-Length & encode properly
        res = s.post(url, json=payload, timeout=HTTP_TIMEOUT)
        # As per gateway behavior: HTTP 200 even on logical errors (retcode != 0)
        data = res.json()
        logger.info("KPay create response (%s): %s", res.status_code, data)
        return res.status_code, data
    except Exception as e:
        logger.exception("KPay create error: %s", e)
        return 500, {"error": "network_error", "message": str(e)}

def check_kpay_status(*, tid: Optional[str] = None, refid: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
    payload: Dict[str, Any] = {"action": "checkstatus"}
    if tid:
        payload["tid"] = tid
    if refid:
        payload["refid"] = refid

    url = _full_url("/")
    try:
        s = _session()
        res = s.post(url, json=payload, timeout=HTTP_TIMEOUT)
        data = res.json()
        logger.info("KPay status response (%s): %s", res.status_code, data)
        return res.status_code, data
    except Exception as e:
        logger.exception("KPay checkstatus error: %s", e)
        return 500, {"error": "network_error", "message": str(e)}
