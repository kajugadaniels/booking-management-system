import json
import logging
from typing import Optional

from django.conf import settings
from django.http import (
    JsonResponse,
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseRedirect,
)
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from payment.models import *  # CarPayment, RoomPayment, (optionally) KPayPayment
from payment.utils import (
    create_kpay_payment,
    check_kpay_status,
    validate_and_normalize_momo,
    normalize_msisdn,
    looks_like_rw_momo,
)

logger = logging.getLogger(__name__)


def _update_local_payment(refid: str, *, statusid: str, statusdesc: str = "", tid: Optional[str] = None):
    """
    Best-effort: update any local payment records that use this refid.
    Works with CarPayment and RoomPayment if present.
    """
    # KPay's "01" == success; "03"/"0" are pending; others are failure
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
        if hasattr(cp, "statusid"):
            cp.statusid = statusid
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
        if hasattr(rp, "statusid"):
            rp.statusid = statusid
        if hasattr(rp, "statusdesc"):
            rp.statusdesc = statusdesc
        rp.save()
    except Exception:
        pass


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
    """
    Create payment on KPay and route accordingly.
    - For CARD: redirect to checkout URL if KPay returns one.
    - For MoMo : show processing page that polls status.
    """
    if pmethod not in ("cc", "momo"):
        return HttpResponseBadRequest("Unknown payment method")

    if pmethod == "momo":
        ok, normalized, err = validate_and_normalize_momo(msisdn or "")
        if not ok:
            return render(
                request,
                "pages/payment/processing.html",
                {
                    "refid": refid,
                    "mode": "momo",
                    "error": err,
                    "can_retry": True,
                },
                status=400,
            )
        msisdn = normalized
    else:
        # give KPay *some* phone; not used for card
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

    # Save TID into local records if present
    tid = str(data.get("tid") or "")
    statusid = str(data.get("statusid") or "")
    statusdesc = str(data.get("statusdesc") or "")
    try:
        _update_local_payment(refid, statusid=statusid or "03", statusdesc=statusdesc, tid=tid or None)
    except Exception:
        pass

    # Network / API error
    if status_code >= 400:
        ctx = {"refid": refid, "mode": pmethod, "error": data.get("message") or "Payment could not be created."}
        return render(request, "pages/payment/processing.html", ctx, status=502)

    # KPay immediate success (rare)
    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")

    # Route by method
    if pmethod == "cc":
        checkout = data.get("url")
        if checkout:
            return HttpResponseRedirect(checkout)
        # Fallback: no URL; show processing & poll
        return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "cc"})

    # MoMo -> show processing page, polling will complete
    return render(request, "pages/payment/processing.html", {"refid": refid, "mode": "momo"})


# ===== Entry points used by car.views / hotel.views =====

@require_GET
def pay_car_booking(request, refid: str):
    """
    Called after creating CarPayment in car.views.
    Query params:
      - method = 'momo' | 'cc'  (default 'cc')
      - msisdn = optional (normalized or local)
    """
    method = (request.GET.get("method") or "cc").lower()
    msisdn = (request.GET.get("msisdn") or "").strip()

    carpay = get_object_or_404(CarPayment, refid=refid)
    booking = carpay.booking
    user = booking.user
    amount = int(getattr(booking, "total_price", 0) or 0)

    details = f"Car booking – {getattr(booking, 'pickup_location', '')} → {getattr(booking, 'dropoff_location', '')}".strip(" –")

    return _start_and_route(
        request,
        refid=refid,
        amount=amount,
        details=details or "Car booking",
        customer_email=user.email,
        customer_name=getattr(user, "get_full_name", lambda: user.username)() or user.username,
        pmethod=method,
        msisdn=msisdn or getattr(user, "phone_number", ""),
    )


@require_GET
def pay_room_booking(request, refid: str):
    """
    Called after creating RoomPayment in hotel.views.
    Query params:
      - method = 'momo' | 'cc'  (default 'cc')
      - msisdn = optional (normalized or local)
    """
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


# ===== KPay callbacks & helpers =====

@csrf_exempt
@require_POST
def kpay_webhook(request):
    """
    Postback handler (returl). KPay pushes async status here for all methods.
    Must answer {"reply":"OK"}.
    """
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

    # Best-effort local update
    try:
        _update_local_payment(refid, statusid=statusid or "03", statusdesc=statusdesc, tid=tid or None)
    except Exception:
        pass

    return JsonResponse({"refid": refid, "tid": tid, "reply": "OK"})


@require_GET
def kpay_status(request, refid: str):
    """
    Poll status on demand. Response mirrors a simplified state.
    Also syncs local payments so UI can reflect reality.
    """
    code, data = check_kpay_status(refid=refid)
    statusid = str(data.get("statusid") or "")
    statusdesc = str(data.get("statusdesc") or "")
    tid = str(data.get("tid") or "")

    _update_local_payment(refid, statusid=statusid or "03", statusdesc=statusdesc, tid=tid or None)

    state = "PENDING"
    if statusid == "01":
        state = "SUCCESS"
    elif statusid and statusid not in ("0", "03"):
        state = "FAILED"

    return JsonResponse({"ok": code < 400, "state": state, "kpay": data})


@require_GET
def kpay_redirect(request):
    """
    Browser redirect landing page for card payments.
    We still verify via checkstatus for safety and then go to our success/failure pages.
    """
    refid = request.GET.get("refid") or ""
    tid = request.GET.get("tid") or ""
    statusid_hint = request.GET.get("statusid") or ""

    if not refid and not tid:
        return HttpResponseBadRequest("Missing ref")

    code, data = check_kpay_status(refid=refid or None, tid=tid or None)
    statusid = str(data.get("statusid") or statusid_hint)

    if statusid == "01":
        return redirect(f"{reverse('payment:payment_success')}?refid={refid}")
    return redirect(f"{reverse('payment:payment_failed')}?refid={refid}")


# ===== Final simple pages =====

def payment_success(request):
    return render(request, "pages/payment/success.html", {"refid": request.GET.get("refid", "")})


def payment_failed(request):
    return render(request, "pages/payment/failed.html", {"refid": request.GET.get("refid", "")})
