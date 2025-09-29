import json
import logging
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urljoin

import requests
from django.conf import settings
from django.urls import reverse

logger = logging.getLogger(__name__)

HTTP_TIMEOUT = (settings.KPAY_CONNECT_TIMEOUT, settings.KPAY_READ_TIMEOUT)

def _session() -> requests.Session:
    """
    Fresh session per call, with Basic Auth and JSON headers.
    Force-bypass any system proxy to avoid unintended MITM on payment gateway.
    """
    s = requests.Session()
    s.trust_env = False          # <-- ignore system proxy envs (http_proxy/https_proxy)
    s.proxies.update({})         # <-- no proxies
    s.verify = True              # use system CAs
    s.auth = (settings.KPAY_USERNAME, settings.KPAY_PASSWORD)
    s.headers.update({"Content-Type": "application/json", "Accept": "application/json"})
    return s

def _full_url(path: str = "/") -> str:
    base = settings.KPAY_BASE_URL.rstrip("/") + "/"
    return urljoin(base, path.lstrip("/"))

def _abs_url(request, url_name: str) -> str:
    rel = reverse(url_name)
    site = getattr(settings, "SITE_URL", "") or ""
    if site:
        return urljoin(site.rstrip("/") + "/", rel.lstrip("/"))
    return request.build_absolute_uri(rel)

# ----- Phone helpers (unchanged) -----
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
        False, "", "Invalid Mobile Money number. Use 078/079 (MTN) or 072/073 (Airtel), "
        f"or 25078/25079/25072/25073. Example: 0781234567 or 250781234567{hint}."
    )

def _pick_bank_id(msisdn: str, pmethod: str) -> str:
    if pmethod == "cc":
        return "000"
    if msisdn.startswith(("25072", "25073")):
        return "63514"
    if msisdn.startswith(("25078", "25079")):
        return "63510"
    return "63510"

# ---- Core KPay calls ----
def create_kpay_payment(
    *, request, refid: str, amount: int, details: str,
    customer_email: str, customer_name: str, customer_phone: Optional[str],
    pmethod: str = "cc",
) -> Tuple[int, Dict[str, Any]]:
    msisdn = normalize_msisdn(customer_phone or "")
    if pmethod == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn)
        if not ok:
            return 400, {"error": "invalid_msisdn", "message": err}
        msisdn = normalized

    bankid = _pick_bank_id(msisdn, pmethod)

    payload: Dict[str, Any] = {
        "action": "pay",
        "msisdn": msisdn or "250780000000",
        "email": customer_email or "",
        "details": details,
        "refid": refid,
        "amount": int(amount),
        "currency": "RWF",
        "cname": customer_name or "",
        "cnumber": getattr(settings, "KPAY_CNUMBER", ""),
        "pmethod": pmethod,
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
        res = s.post(url, json=payload, timeout=HTTP_TIMEOUT)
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
