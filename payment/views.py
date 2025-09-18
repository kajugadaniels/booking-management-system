import json
import logging
from typing import Optional

from django.conf import settings
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from payment.models import *
from payment.utils import *

logger = logging.getLogger(__name__)

# Map important KPay retcodes for clearer messages (from the guide)
_KPAY_ERROR_MAP = {
    0: "No error",
    1: "Successful payment",      # sometimes used as statusid
    2: "Payment failed",
    3: "Pending transaction",
    401: "Missing authentication header",
    500: "Non-HTTPS request",
    600: "Invalid username/password",
    601: "Invalid remote user",
    602: "Location/IP not whitelisted",
    603: "Missing required parameters",
    604: "Unknown retailer",
    605: "Retailer not enabled",
    606: "Error processing",
    607: "Failed mobile money transaction",
    608: "Duplicate refid",
    609: "Unknown payment method",
    610: "Unknown or not enabled financial institution",
    611: "Transaction not found",
}

def _retcode_desc(code: Optional[int]) -> str:
    try:
        i = int(code)
    except (TypeError, ValueError):
        return "Unknown error"
    return _KPAY_ERROR_MAP.get(i, f"Unknown error ({i})")

def _update_local_payment(refid: str, *, statusid: str, statusdesc: str = "", tid: Optional[str] = None):
    mapped = "pending"
    if statusid == "01":
        mapped = "paid"
    elif statusid in ("0", "03", "0.0"):
        mapped = "pending"
    else:
        mapped = "failed"

    # Car payment
    try:
        cp = CarPayment.objects.get(refid=refid)
        if hasattr(cp, "tid") and tid:
            cp.tid = tid
        if hasattr(cp, "status"):
            cp.status = mapped
        if hasattr(cp, "statusdesc"):
            cp.statusdesc = statusdesc
        cp.save()
    except Exception:
        pass

    # Room payment
    try:
        rp = RoomPayment.objects.get(refid=refid)
        if hasattr(rp, "tid") and tid:
            rp.tid = tid
        if hasattr(rp, "status"):
            rp.status = mapped
        if hasattr(rp, "statusdesc"):
            rp.statusdesc = statusdesc
        rp.save()
    except Exception:
        pass

def _persist_session_refs(request, *, refid: str, tid: Optional[str] = None, method: Optional[str] = None):
    request.session["kpay_last_refid"] = refid
    if tid:
        request.session["kpay_last_tid"] = tid
    if method:
        request.session["kpay_last_method"] = method
    request.session.modified = True

def _extract_refid_from_request(request) -> str:
    for v in [
        request.GET.get("refid"),
        request.GET.get("ref"),
        request.GET.get("Ref"),
        request.GET.get("reference"),
        request.GET.get("tx_ref"),
        request.GET.get("trxref"),
        request.session.get("kpay_last_refid"),
    ]:
        if v:
            return str(v)
    return ""

def _extract_tid_from_request(request) -> str:
    return str(request.GET.get("tid") or request.session.get("kpay_last_tid") or "")

def _start_and_route(
    request,
    *,
    refid: str,
    amount: int,
    details: str,
    customer_email: str,
    customer_name: str,
    pmethod: str,
    msisdn: Optional[str],
):
    if pmethod not in ("cc", "momo"):
        return HttpResponseBadRequest("Unknown payment method")

    _persist_session_refs(request, refid=refid, method=pmethod)

    if pmethod == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn or "")
        if not ok:
            return render(
                request,
                "pages/payment/processing.html",
                {"refid": refid, "mode": "momo", "error": err, "can_retry": True},
                status=400,
            )
        msisdn = normalized
    else:
        msisdn = normalize_msisdn(msisdn or "250780000000")

    status_code, data = create_kpay_payment(
        request=request,
        refid=refid,
        amount=int(amount),
        details=details,
        customer_email=customer_email,
        customer_name=customer_name,
        customer_phone=msisdn,
        pmethod=pmethod,
    )

    tid = str(data.get("tid") or "")
    statusid = str(data.get("statusid") or "")
    statusdesc = str(data.get("statusdesc") or "")
    retcode_raw = data.get("retcode", 0)
    try:
        retcode = int(retcode_raw or 0)
    except (TypeError, ValueError):
        retcode = 0

    if tid:
        _persist_session_refs(request, refid=refid, tid=tid, method=pmethod)

    # If KPay answered with a non-zero retcode, treat as failure (HTTP 200 + error body is common)
    if retcode != 0:
        desc = _retcode_desc(retcode)
        try:
            _update_local_payment(refid, statusid="02", statusdesc=desc, tid=tid or None)
        except Exception:
            pass
        ctx = {"refid": refid, "mode": pmethod, "error": f"KPay error: {desc}", "can_retry": True}
        return render(request, "pages/payment/processing.html", ctx, status=502)

    # Rare immediate success
    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")

    if pmethod == "cc":
        checkout = data.get("url")
        if checkout:
            return HttpResponseRedirect(checkout)
        # No URL? show processing and let polling decide
        return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "cc"})

    # MoMo
    return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "momo"})

@require_GET
def pay_car_booking(request, refid: str):
    """
    Start KPay for a car booking that already has a CarPayment(refid=...).

    Query params:
      - method: 'cc' (default) or 'momo'
      - msisdn: required when method='momo' (formats: 078xxxxxxx / 25078xxxxxxx)
    """
    method = (request.GET.get("method") or "cc").lower()
    if method not in ("cc", "momo"):
        return HttpResponseBadRequest("Unknown payment method")

    # 1) Load our local payment + authoritative booking info
    carpay = get_object_or_404(CarPayment, refid=refid)
    booking = carpay.booking
    if not booking:
        return HttpResponseBadRequest("Booking not found for this reference")

    # Guard: non-positive amount
    try:
        amount = int(getattr(booking, "total_price", 0) or 0)
    except Exception:
        amount = 0
    if amount <= 0:
        return HttpResponseBadRequest("Invalid booking amount")

    user = booking.user
    customer_email = getattr(user, "email", "") or ""
    # Prefer full name ⇒ name ⇒ username
    customer_name = (
        (getattr(user, "get_full_name", lambda: "")() or "").strip()
        or getattr(user, "name", "") or getattr(user, "username", "") or "Customer"
    )

    # Build a friendly line item
    p_loc = getattr(booking, "pickup_location", "") or ""
    d_loc = getattr(booking, "dropoff_location", "") or ""
    details = f"Car booking – {p_loc} → {d_loc}".strip(" –") or "Car booking"

    # 2) Validate/normalize MoMo input only if needed
    msisdn_param = (request.GET.get("msisdn") or "").strip()
    if method == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn_param or getattr(user, "phone_number", "") or "")
        if not ok:
            ctx = {
                "refid": refid, "mode": "momo",
                "error": err or "Invalid Mobile Money number.",
                "can_retry": True,
            }
            return render(request, "pages/payment/processing.html", ctx, status=400)
        msisdn = normalized
    else:
        # for card, we still pass a benign msisdn (KPay allows it)
        msisdn = normalize_msisdn(msisdn_param or getattr(user, "phone_number", "") or "250780000000")

    # 3) Persist minimal context for redirects/polling
    _persist_session_refs(request, refid=refid, method=method)

    # 4) Call KPay
    status_code, data = create_kpay_payment(
        request=request,
        refid=refid,
        amount=amount,
        details=details,
        customer_email=customer_email,
        customer_name=customer_name,
        customer_phone=msisdn,
        pmethod=method,
    )

    tid = str(data.get("tid") or "")
    statusid = str(data.get("statusid") or "")
    statusdesc = str(data.get("statusdesc") or "")
    retcode_raw = data.get("retcode", 0)
    try:
        retcode = int(retcode_raw or 0)
    except (TypeError, ValueError):
        retcode = 0

    if tid:
        _persist_session_refs(request, refid=refid, tid=tid, method=method)

    # 5) Handle KPay errors (retcode != 0)
    if retcode != 0:
        desc = _retcode_desc(retcode)
        try:
            _update_local_payment(refid, statusid="02", statusdesc=desc, tid=tid or None)
        except Exception:
            pass
        ctx = {"refid": refid, "mode": method, "error": f"KPay error: {desc}", "can_retry": True}
        return render(request, "pages/payment/processing.html", ctx, status=502)

    # 6) Rare immediate success
    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")

    # 7) Route by payment method
    if method == "cc":
        checkout = data.get("url")
        if checkout:
            return HttpResponseRedirect(checkout)
        # No URL? show processing and let polling decide
        return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "cc"})

    # MoMo: show processing page and let polling / webhook finish it
    return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "momo"})

@require_GET
def pay_room_booking(request, refid: str):
    method = (request.GET.get("method") or "cc").lower()
    msisdn = (request.GET.get("msisdn") or "").strip()
    rpay = get_object_or_404(RoomPayment, refid=refid)
    booking = rpay.booking
    user = booking.user
    amount = int(getattr(booking, "total_price", 0) or 0)
    details = f"Hotel booking – {getattr(booking, 'check_in', '')} → {getattr(booking, 'check_out', '')}".strip(" –")
    return _start_and_route(
        request,
        refid=refid,
        amount=amount,
        details=details or "Room booking",
        customer_email=user.email,
        customer_name=getattr(user, "get_full_name", lambda: user.username)() or user.username,
        pmethod=method,
        msisdn=msisdn or getattr(user, "phone_number", ""),
    )

@csrf_exempt
@require_POST
def kpay_webhook(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    refid = str(payload.get("refid") or "")
    tid = str(payload.get("tid") or "")
    statusid = str(payload.get("statusid") or "")
    statusdesc = str(payload.get("statusdesc") or "")

    if not refid and not tid:
        return HttpResponseBadRequest("Missing ref")

    try:
        _update_local_payment(refid, statusid=statusid or "03", statusdesc=statusdesc, tid=tid or None)
    except Exception:
        pass

    if refid:
        _persist_session_refs(request, refid=refid, tid=tid or None)

    return JsonResponse({"refid": refid, "tid": tid, "reply": "OK"})

@require_GET
def kpay_status(request, refid: str):
    code, data = check_kpay_status(refid=refid)
    statusid = str(data.get("statusid") or "")
    statusdesc = str(data.get("statusdesc") or "")
    tid = str(data.get("tid") or "")
    retcode_raw = data.get("retcode", 0)

    try:
        retcode = int(retcode_raw or 0)
    except (TypeError, ValueError):
        retcode = 0

    # If we got a non-zero retcode (e.g. 600 invalid auth), surface it as FAILED
    if retcode != 0 and not statusid:
        desc = _retcode_desc(retcode)
        _update_local_payment(refid, statusid="02", statusdesc=desc, tid=tid or None)
        return JsonResponse({"ok": False, "state": "FAILED", "error": f"KPay error: {desc}", "kpay": data})

    _update_local_payment(refid, statusid=statusid or "03", statusdesc=statusdesc, tid=tid or None)

    state = "PENDING"
    if statusid == "01":
        state = "SUCCESS"
    elif statusid and statusid not in ("0", "03"):
        state = "FAILED"

    payload = {"ok": code < 400, "state": state, "kpay": data}
    if state == "FAILED" and statusdesc:
        payload["error"] = statusdesc
    return JsonResponse(payload)

@require_GET
def kpay_redirect(request):
    refid = _extract_refid_from_request(request)
    tid = _extract_tid_from_request(request)
    if not refid and not tid:
        return render(
            request,
            "pages/payment/failed.html",
            {"refid": "", "error": "Reference not found. If you were charged, please contact support."},
            status=400,
        )

    code, data = check_kpay_status(refid=refid or None, tid=tid or None)
    statusid = str(data.get("statusid") or "")
    statusdesc = str(data.get("statusdesc") or "")
    resolved_ref = str(data.get("refid") or refid or request.session.get("kpay_last_refid") or "")
    _update_local_payment(resolved_ref, statusid=statusid or "03", statusdesc=statusdesc, tid=str(data.get("tid") or tid or ""))

    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={resolved_ref}")
    return redirect(f"{reverse('payment:payment_failed')}?refid={resolved_ref}")



# ===== Final simple pages =====

def payment_success(request):
    return render(request, "pages/payment/success.html", {"refid": request.GET.get("refid", "")})


def payment_failed(request):
    # 'error' is optional; templates can show a friendly hint if provided
    return render(
        request,
        "pages/payment/failed.html",
        {"refid": request.GET.get("refid", ""), "error": request.GET.get("error", "")},
    )
