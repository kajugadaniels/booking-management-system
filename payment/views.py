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

_KPAY_ERROR_MAP = {
    0: "No error",
    1: "Successful payment",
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
    """
    Synchronize minimal state back to our booking payments.
    - KPay '01' => success
    - '0'/'03' (or empty) => pending
    - anything else => failed
    """
    mapped = "pending"
    if statusid == "01":
        mapped = "success"
    elif statusid in ("0", "03", "0.0", "", None):
        mapped = "pending"
    else:
        mapped = "failed"

    # Car payment
    try:
        cp = CarPayment.objects.get(refid=refid)
        if tid:
            cp.provider_tid = tid
        if statusdesc:
            cp.statusdesc = statusdesc
        cp.status = mapped
        cp.save(update_fields=["provider_tid", "statusdesc", "status", "updated_at"])
    except CarPayment.DoesNotExist:
        pass
    except Exception:
        logger.exception("Failed to update CarPayment(refid=%s)", refid)

    # Room payment
    try:
        rp = RoomPayment.objects.get(refid=refid)
        if tid:
            rp.provider_tid = tid
        if statusdesc:
            rp.statusdesc = statusdesc
        rp.status = mapped
        rp.save(update_fields=["provider_tid", "statusdesc", "status", "updated_at"])
    except RoomPayment.DoesNotExist:
        pass
    except Exception:
        logger.exception("Failed to update RoomPayment(refid=%s)", refid)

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

def _best_error_message(data: dict, retcode: int) -> str:
    """
    Build a human error summary from KPay payload.
    Prefer statusdesc/statusmsg; fall back to our retcode map.
    """
    desc = str(data.get("statusdesc") or "").strip()
    msg  = str(data.get("statusmsg") or "").strip()
    base = _retcode_desc(retcode)
    parts = [p for p in [desc, msg] if p]
    return " — ".join(parts) if parts else base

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

    if retcode != 0:
        human = _best_error_message(data, retcode)
        try:
            _update_local_payment(refid, statusid="02", statusdesc=human, tid=tid or None)
        except Exception:
            pass
        ctx = {"refid": refid, "mode": pmethod, "error": f"KPay error: {human}", "can_retry": True}
        return render(request, "pages/payment/processing.html", ctx, status=502)

    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")

    if pmethod == "cc":
        checkout = data.get("url")
        if checkout:
            return HttpResponseRedirect(checkout)
        return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "cc"})

    return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "momo"})

def _resolve_amount_rwf(request, *, usd_amount: float) -> int:
    """
    Decide the RWF amount to charge.
    Priority:
      1) Explicit query param from caller: amount_rwf | amt_rwf | pay_amount_rwf
      2) Convert booking USD total using settings.USD_RWF_RATE
    Returns an integer (RWF has no minor units).
    """
    # 1) If caller provided an explicit RWF amount, trust it when valid
    for key in ("amount_rwf", "amt_rwf", "pay_amount_rwf"):
        raw = request.GET.get(key)
        if raw:
            try:
                val = int(float(raw))
                if val > 0:
                    return val
            except Exception:
                pass  # fall back to conversion

    # 2) Convert server-side using configured rate
    try:
        usd = float(usd_amount or 0)
    except Exception:
        usd = 0.0

    try:
        rate = float(getattr(settings, "USD_RWF_RATE", 1400))
    except Exception:
        rate = 1400.0

    rwf = int(round(usd * rate))
    return max(rwf, 0)


@require_GET
def pay_car_booking(request, refid: str):
    method = (request.GET.get("method") or "cc").lower()
    if method not in ("cc", "momo"):
        return HttpResponseBadRequest("Unknown payment method")

    carpay = get_object_or_404(CarPayment, refid=refid)
    booking = carpay.booking
    if not booking:
        return HttpResponseBadRequest("Booking not found for this reference")

    # Booking totals are stored in USD; charge KPay in RWF
    try:
        usd_total = float(getattr(booking, "total_price", 0) or 0)
    except Exception:
        usd_total = 0.0

    amount_rwf = _resolve_amount_rwf(request, usd_amount=usd_total)
    if amount_rwf <= 0:
        return HttpResponseBadRequest("Invalid booking amount (RWF)")

    user = booking.user
    customer_email = getattr(user, "email", "") or ""
    customer_name = (
        (getattr(user, "get_full_name", lambda: "")() or "").strip()
        or getattr(user, "name", "") or getattr(user, "username", "") or "Customer"
    )

    p_loc = getattr(booking, "pickup_location", "") or ""
    d_loc = getattr(booking, "dropoff_location", "") or ""
    details = f"Car booking – {p_loc} → {d_loc}".strip(" –") or "Car booking"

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
        msisdn = normalize_msisdn(msisdn_param or getattr(user, "phone_number", "") or "250780000000")

    _persist_session_refs(request, refid=refid, method=method)

    # IMPORTANT: pass amount in RWF
    status_code, data = create_kpay_payment(
        request=request,
        refid=refid,
        amount=amount_rwf,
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

    if retcode != 0:
        human = _best_error_message(data, retcode)
        try:
            _update_local_payment(refid, statusid="02", statusdesc=human, tid=tid or None)
        except Exception:
            pass
        ctx = {"refid": refid, "mode": method, "error": f"KPay error: {human}", "can_retry": True}
        return render(request, "pages/payment/processing.html", ctx, status=502)

    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")

    if method == "cc":
        checkout = data.get("url")
        if checkout:
            return HttpResponseRedirect(checkout)
        return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "cc"})

    return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "momo"})


@require_GET
def pay_room_booking(request, refid: str):
    """
    Same logic as car:
    - Resolve RWF amount (prefer explicit query; else convert USD→RWF)
    - Validate MoMo when needed
    - Initiate KPay and route user
    """
    method = (request.GET.get("method") or "cc").lower()
    if method not in ("cc", "momo"):
        return HttpResponseBadRequest("Unknown payment method")

    rpay = get_object_or_404(RoomPayment, refid=refid)
    booking = rpay.booking
    if not booking:
        return HttpResponseBadRequest("Booking not found for this reference")

    # Booking totals are in USD; charge KPay in RWF
    try:
        usd_total = float(getattr(booking, "total_price", 0) or 0)
    except Exception:
        usd_total = 0.0

    amount_rwf = _resolve_amount_rwf(request, usd_amount=usd_total)
    if amount_rwf <= 0:
        return HttpResponseBadRequest("Invalid booking amount (RWF)")

    user = booking.user
    customer_email = getattr(user, "email", "") or ""
    customer_name = (
        (getattr(user, "get_full_name", lambda: "")() or "").strip()
        or getattr(user, "name", "") or getattr(user, "username", "") or "Customer"
    )

    details = f"Hotel booking – {getattr(booking, 'check_in', '')} → {getattr(booking, 'check_out', '')}".strip(" –") or "Room booking"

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
        msisdn = normalize_msisdn(msisdn_param or getattr(user, "phone_number", "") or "250780000000")

    _persist_session_refs(request, refid=refid, method=method)

    # IMPORTANT: pass amount in RWF
    status_code, data = create_kpay_payment(
        request=request,
        refid=refid,
        amount=amount_rwf,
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

    if retcode != 0:
        human = _best_error_message(data, retcode)
        try:
            _update_local_payment(refid, statusid="02", statusdesc=human, tid=tid or None)
        except Exception:
            pass
        ctx = {"refid": refid, "mode": method, "error": f"KPay error: {human}", "can_retry": True}
        return render(request, "pages/payment/processing.html", ctx, status=502)

    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")

    if method == "cc":
        checkout = data.get("url")
        if checkout:
            return HttpResponseRedirect(checkout)
        return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "cc"})

    return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "momo"})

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

def payment_success(request):
    return render(request, "pages/payment/success.html", {"refid": request.GET.get("refid", "")})

def payment_failed(request):
    return render(
        request,
        "pages/payment/failed.html",
        {"refid": request.GET.get("refid", ""), "error": request.GET.get("error", "")},
    )
