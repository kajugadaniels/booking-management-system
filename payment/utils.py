import os
import json
import logging
from urllib.parse import urljoin, urlencode
from dataclasses import dataclass
import requests
from requests.auth import HTTPBasicAuth
from django.urls import reverse

logger = logging.getLogger(__name__)

# ---- Env & Defaults ---------------------------------------------------------
KPAY_BASE_URL = os.getenv("KPAY_BASE_URL", "https://pay.esicia.com")  # sandbox in docs
KPAY_USERNAME = os.getenv("KPAY_USERNAME", "")
KPAY_PASSWORD = os.getenv("KPAY_PASSWORD", "")
KPAY_RETAILER_ID = os.getenv("KPAY_RETAILER_ID", "")
KPAY_CNUMBER = os.getenv("KPAY_CNUMBER", "")  # “Customer number at the processor level”
KPAY_LOGO_URL = os.getenv("KPAY_LOGO_URL", "")  # Optional logo on card checkout
KPAY_WEBHOOK_TOKEN = os.getenv("KPAY_WEBHOOK_TOKEN", "")  # we’ll append to returl as ?token=...
KPAY_API_PATH = os.getenv("KPAY_API_PATH", "/")  # provider may give a specific path; docs show host root.

# ---- Bank mapping helpers ---------------------------------------------------
# KPay requires a bankid tied to the payment method (MoMo/Airtel/Cards) per docs.
# 63510 = MTN, 63514 = Airtel, 000 = Visa/MasterCard
BANK_MTN = "63510"
BANK_AIRTEL = "63514"
BANK_CARDS = "000"

def guess_bankid_from_msisdn(msisdn: str) -> str:
    """
    Very small helper to map Rwandan prefixes -> MTN/Airtel.
    Adjust if your ranges differ.
    """
    # Normalize: remove spaces, starting zeros are fine
    s = msisdn.replace(" ", "")
    # Common RW patterns: 25078/079 (MTN), 25072/073 (Airtel) or local 07x…
    if s.endswith(""):
        pass
    if any(s.startswith(p) for p in ("25078", "25079", "078", "079")):
        return BANK_MTN
    if any(s.startswith(p) for p in ("25072", "25073", "072", "073")):
        return BANK_AIRTEL
    # Fallback to MTN if unsure (you can override in call)
    return BANK_MTN

@dataclass
class KPayInitResult:
    ok: bool
    refid: str
    tid: str | None
    checkout_url: str | None
    retcode: int | None
    raw: dict

def _auth() -> HTTPBasicAuth:
    return HTTPBasicAuth(KPAY_USERNAME, KPAY_PASSWORD)

def _endpoint() -> str:
    # Docs show host root; some environments expose a subpath for API.
    return urljoin(KPAY_BASE_URL.rstrip("/") + "/", KPAY_API_PATH.lstrip("/"))

def initiate_payment(
    request,
    *,
    refid: str,
    amount: int,
    details: str,
    email: str,
    cname: str,
    msisdn: str,
    pmethod: str = "momo",  # momo | cc | bank | spenn | smartcash
    bankid: str | None = None,
) -> KPayInitResult:
    """
    Start a payment with KPay (returns a checkout URL or immediate result).
    Per KPay docs, when accepted, retcode=0, success=1 and a 'url' is returned for checkout.
    """
    if bankid is None:
        bankid = guess_bankid_from_msisdn(msisdn) if pmethod == "momo" else (BANK_CARDS if pmethod == "cc" else BANK_MTN)

    # Build returl (async) + redirecturl (user return)
    # We include a one-time token on returl to gate webhook calls.
    returl = request.build_absolute_uri(
        reverse("payment:kpay_webhook")
    )
    if KPAY_WEBHOOK_TOKEN:
        returl = f"{returl}?{urlencode({'token': KPAY_WEBHOOK_TOKEN})}"

    redirecturl = request.build_absolute_uri(
        reverse("payment:kpay_return")
    ) + f"?refid={refid}"

    payload = {
        "action": "pay",                       # required
        "msisdn": msisdn,                      # required
        "email": email,                        # required
        "details": details,                    # required
        "refid": refid,                        # required (must be unique)
        "amount": int(amount),                 # required (RWF)
        "currency": "RWF",
        "cname": cname,                        # required
        "cnumber": KPAY_CNUMBER,               # required by docs
        "pmethod": pmethod,                    # required
        "retailerid": KPAY_RETAILER_ID,        # required
        "returl": returl,                      # required (webhook)
        "redirecturl": redirecturl,            # required
        "bankid": bankid,                      # required
    }
    if KPAY_LOGO_URL:
        payload["logourl"] = KPAY_LOGO_URL

    url = _endpoint()
    try:
        res = requests.post(url, json=payload, auth=_auth(), timeout=30)
        data = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
    except Exception as e:
        logger.exception("KPay initiate_payment network/error: %s", e)
        return KPayInitResult(False, refid, None, None, None, {"error": str(e)})

    # Typical success: {"reply":"PENDING","url":"https://pay.esicia.com/checkout/..","success":1,"authkey":"..","tid":"..","refid":"..","retcode":0}
    retcode = data.get("retcode")
    url_out = data.get("url")
    tid = data.get("tid")
    success_flag = bool(data.get("success") == 1) and retcode == 0

    # Some payments might be instantly processed (returns status/01 etc).
    if "statusid" in data:
        # statusid "01" => successful immediately
        success_flag = data.get("statusid") == "01"
        url_out = None

    return KPayInitResult(success_flag or bool(url_out), refid, tid, url_out, retcode, data)

def check_status(*, refid: str | None = None, tid: str | None = None) -> dict:
    """
    Ask KPay for the canonical status (recommended by KPay).
    Returns JSON like the webhook: {tid, refid, momtransactionid, statusid, statusdesc, ...}
    """
    payload = {
        "action": "checkstatus",   # required
    }
    if tid:
        payload["tid"] = tid
    if refid:
        payload["refid"] = refid

    url = _endpoint()
    try:
        res = requests.post(url, json=payload, auth=_auth(), timeout=30)
        return res.json()
    except Exception as e:
        logger.exception("KPay check_status error: %s", e)
        return {"error": str(e)}
