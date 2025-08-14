import json
import logging
from payment.utils import *
from payment.models import *
from django.conf import settings
from django.urls import reverse
from urllib.parse import urljoin
from django.contrib import messages
from typing import Any, Dict, Optional
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.http import JsonResponse, HttpResponseBadRequest

logger = logging.getLogger(__name__)


def _human_kpay_error(status_code: Optional[int], data: Any) -> str:
    """
    Build a human-readable reason using the most informative KPay fields.
    We intentionally include retcode and HTTP status for quick diagnosis.
    """
    parts = []

    if isinstance(data, dict):
        # Prefer KPay's textual reasons first
        for key in ("statusdesc", "message", "error", "reply", "resultdesc", "result"):
            val = data.get(key)
            if val:
                parts.append(str(val))

        # Add structured hints
        if "retcode" in data and data["retcode"] not in (0, "0", None):
            parts.append(f"retcode={data['retcode']}")
        if "tid" in data and data["tid"]:
            parts.append(f"tid={data['tid']}")
        if "refid" in data and data["refid"]:
            parts.append(f"refid={data['refid']}")
    else:
        parts.append("Unexpected/empty response from gateway")

    if status_code and status_code != 200:
        parts.append(f"HTTP {status_code}")

    # De-duplicate and join
    seen = set()
    uniq = []
    for p in parts:
        if p and p not in seen:
            uniq.append(p)
            seen.add(p)
    return " | ".join(uniq) or "Unknown error from payment gateway."


def _log_kpay_context(event: str, *, request, refid: str, amount: Any,
                      pmethod: str, model_payment, data: Any = None, status_code: Optional[int] = None):
    """
    Centralized, structured logging to errors.log.
    """
    user = getattr(request, "user", None)
    try:
        if isinstance(model_payment, RoomPayment):
            subject = f"Room {model_payment.booking.room.hotel.name} / {model_payment.booking.room.name}"
        elif isinstance(model_payment, CarPayment):
            subject = f"Car {model_payment.booking.car.name}"
        else:
            subject = "Unknown"
    except Exception:
        subject = "Unknown"

    logger.error(
        "[KPay:%s] refid=%s pmethod=%s amount=%s user=%s subject=%s status_code=%s data=%s",
        event,
        refid,
        pmethod,
        amount,
        getattr(user, "email", None) or getattr(user, "username", None),
        subject,
        status_code,
        json.dumps(data, ensure_ascii=False) if isinstance(data, (dict, list)) else str(data),
    )

@login_required
def payRoomBooking(request, refid):
    payment = get_object_or_404(RoomPayment, refid=refid)

    # Ensure the logged-in user owns the booking
    if payment.booking.user != request.user:
        return redirect('base:home')

    # If already processed, bounce
    if payment.status != 'pending':
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    # If we already created a KPay charge, just send the user back to checkout
    if payment.checkout_url and payment.provider_tid:
        return redirect(payment.checkout_url)

    # Read method (& optional user-entered MoMo) from querystring
    pmethod = (request.GET.get("method", "momo") or "momo").lower()
    msisdn_override = (request.GET.get("msisdn") or "").strip()
    chosen_phone = msisdn_override or getattr(payment.booking.user, "phone_number", "") or ""

    try:
        status_code, data = create_kpay_payment(
            request=request,
            refid=payment.refid,
            amount=int(payment.booking.total_price),
            details=f"Room booking {payment.booking.room.hotel.name} - {payment.booking.room.name}",
            customer_email=payment.booking.user.email or "",
            customer_name=getattr(payment.booking.user, "name", "") or payment.booking.user.get_username(),
            customer_phone=chosen_phone,  # <-- use override if provided
            pmethod=pmethod,
        )
    except Exception as e:
        _log_kpay_context("create-exception", request=request, refid=payment.refid,
                          amount=payment.booking.total_price, pmethod=pmethod, model_payment=payment,
                          data={"exception": repr(e)})
        messages.error(request, f"Payment error while contacting gateway: {e}")
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    # Validate gateway reply
    retcode = (data or {}).get("retcode") if isinstance(data, dict) else None
    tid = (data or {}).get("tid") if isinstance(data, dict) else None
    raw_url = (data or {}).get("url") if isinstance(data, dict) else None

    # Sanitize & repair checkout URL
    checkout_url = (raw_url or "").strip()
    if tid and (not checkout_url or not checkout_url.startswith("http")):
        # Reconstruct as a safe fallback, e.g. https://pay.esicia.com/checkout/<tid>
        checkout_url = urljoin(KPAY_BASE_URL, f"checkout/{tid}")

    if status_code != 200 or retcode not in (0, "0") or not tid or not checkout_url:
        reason = _human_kpay_error(status_code, data)
        _log_kpay_context("create-failed", request=request, refid=payment.refid,
                          amount=payment.booking.total_price, pmethod=pmethod, model_payment=payment,
                          data=data, status_code=status_code)
        messages.error(request, f"Failed to initiate payment: {reason}")
        if pmethod != "cc":
            messages.info(request, "Tip: try paying with cards (?method=cc) if you intended bank cards.")
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    # Success
    payment.provider_tid = tid
    payment.checkout_url = checkout_url
    payment.raw = data
    payment.save(update_fields=["provider_tid", "checkout_url", "raw"])

    return redirect(checkout_url)


@login_required
def payCarBooking(request, refid):
    payment = get_object_or_404(CarPayment, refid=refid)

    if payment.booking.user != request.user:
        return redirect('base:home')

    if payment.status != 'pending':
        return redirect('car:carDetails', id=payment.booking.car.id)

    if payment.checkout_url and payment.provider_tid:
        return redirect(payment.checkout_url)

    # Read method (& optional user-entered MoMo) from querystring
    pmethod = (request.GET.get("method", "momo") or "momo").lower()
    msisdn_override = (request.GET.get("msisdn") or "").strip()
    chosen_phone = msisdn_override or getattr(payment.booking.user, "phone_number", "") or ""

    try:
        status_code, data = create_kpay_payment(
            request=request,
            refid=payment.refid,
            amount=int(payment.booking.total_price),
            details=f"Car booking - {payment.booking.car.name}",
            customer_email=payment.booking.user.email or "",
            customer_name=getattr(payment.booking.user, "name", "") or payment.booking.user.get_username(),
            customer_phone=chosen_phone,  # <-- use override if provided
            pmethod=pmethod,
        )
    except Exception as e:
        _log_kpay_context("create-exception", request=request, refid=payment.refid,
                          amount=payment.booking.total_price, pmethod=pmethod, model_payment=payment,
                          data={"exception": repr(e)})
        messages.error(request, f"Payment error while contacting gateway: {e}")
        return redirect('car:carDetails', id=payment.booking.car.id)

    retcode = (data or {}).get("retcode") if isinstance(data, dict) else None
    tid = (data or {}).get("tid") if isinstance(data, dict) else None
    raw_url = (data or {}).get("url") if isinstance(data, dict) else None

    # Sanitize & repair checkout URL
    checkout_url = (raw_url or "").strip()
    if tid and (not checkout_url or not checkout_url.startswith("http")):
        checkout_url = urljoin(KPAY_BASE_URL, f"checkout/{tid}")

    if status_code != 200 or retcode not in (0, "0") or not tid or not checkout_url:
        reason = _human_kpay_error(status_code, data)
        _log_kpay_context("create-failed", request=request, refid=payment.refid,
                          amount=payment.booking.total_price, pmethod=pmethod, model_payment=payment,
                          data=data, status_code=status_code)
        messages.error(request, f"Failed to initiate payment: {reason}")
        if pmethod != "cc":
            messages.info(request, "Tip: try paying with cards (?method=cc) if you intended bank cards.")
        return redirect('car:carDetails', id=payment.booking.car.id)

    payment.provider_tid = tid
    payment.checkout_url = checkout_url
    payment.raw = data
    payment.save(update_fields=["provider_tid", "checkout_url", "raw"])

    return redirect(checkout_url)

@csrf_exempt
def kpay_webhook(request):
    """
    KPay posts async updates here (statusid '01' = success).
    We must reply with {"tid": "...", "refid": "...", "reply": "OK"} after processing.
    """
    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception as e:
        logger.error("[KPay:webhook-parse-error] body=%r err=%r", request.body[:1000], e)
        return HttpResponseBadRequest("invalid json")

    tid = data.get("tid") or ""
    refid = data.get("refid") or ""
    statusid = data.get("statusid")
    statusdesc = data.get("statusdesc", "")
    payaccount = data.get("payaccount", "")

    # Find payment by refid first
    rp = RoomPayment.objects.filter(refid=refid).first()
    cp = None if rp else CarPayment.objects.filter(refid=refid).first()
    payment = rp or cp

    if not payment:
        # Try by provider_tid
        rp = RoomPayment.objects.filter(provider_tid=tid).first()
        cp = None if rp else CarPayment.objects.filter(provider_tid=tid).first()
        payment = rp or cp

    if not payment:
        logger.error("[KPay:webhook-orphan] tid=%s refid=%s statusid=%s statusdesc=%s", tid, refid, statusid, statusdesc)
        return JsonResponse({"tid": tid, "refid": refid, "reply": "OK"})

    # Update payment record
    if payaccount:
        payment.pay_account = payaccount
    payment.raw = data

    if statusid == "01":
        payment.status = "success"
        booking = payment.booking
        booking.status = "confirmed"
        booking.save(update_fields=["status"])
    else:
        payment.status = "failed"

    payment.save()
    logger.error("[KPay:webhook-processed] tid=%s refid=%s statusid=%s statusdesc=%s", tid, refid, statusid, statusdesc)

    return JsonResponse({"tid": tid, "refid": refid, "reply": "OK"})


def _mask_account(value: str) -> str:
    if not value:
        return ""
    s = str(value)
    if len(s) <= 4:
        return "•" * len(s)
    return s[:2] + "•" * (len(s) - 4) + s[-2:]


@login_required
def kpay_return(request):
    """
    Users are redirected here by KPay after completing a checkout.
    We re-check the status, update our records, and show a professional confirmation page.
    """
    tid = request.GET.get("tid")
    refid = request.GET.get("refid")

    # 1) Locate payment safely
    payment = (
        RoomPayment.objects.filter(refid=refid).first()
        or CarPayment.objects.filter(refid=refid).first()
        or RoomPayment.objects.filter(provider_tid=tid).first()
        or CarPayment.objects.filter(provider_tid=tid).first()
    )

    if not payment:
        return render(
            request,
            "pages/payment/confirmation.html",
            {
                "status": "error",
                "title": "Payment not found",
                "message": "We could not locate your payment. If you already paid, please contact support.",
                "support_email": settings.EMAIL_HOST_USER,
            },
            status=404,
        )

    # 2) Ask KPay for ground-truth status
    code, data = check_kpay_status(tid=payment.provider_tid, refid=payment.refid)
    statusid = data.get("statusid")
    statusdesc = data.get("statusdesc") or data.get("message") or "No status message"
    # Persist raw response for audit
    payment.raw = data

    # 3) Update our payment + booking
    if statusid == "01":
        payment.status = "success"
        booking = payment.booking
        booking.status = "confirmed"
        booking.save(update_fields=["status"])
        result_status = "success"
        result_title = "Payment successful"
        result_message = "Thank you! Your payment was received and your booking is confirmed."
    elif statusid:
        payment.status = "failed"
        booking = payment.booking
        result_status = "failed"
        result_title = "Payment failed"
        result_message = "Unfortunately, the payment did not go through. You can try again or use a different method."
    else:
        # No definitive status — keep it pending
        payment.status = payment.status or "pending"
        booking = payment.booking
        result_status = "pending"
        result_title = "Payment pending"
        result_message = "We’re waiting for the final confirmation. If you already approved on your phone, this page will update shortly."

    payment.save(update_fields=["status", "raw"])

    # 4) Build a clean summary for the confirmation page
    is_room = isinstance(payment, RoomPayment)
    is_car = isinstance(payment, CarPayment)

    if is_room:
        subject_name = f"{booking.room.hotel.name} — {booking.room.name}"
        date_range = f"{booking.check_in} → {booking.check_out}"
        manage_url = reverse("hotel:roomDetails", kwargs={"hotel_id": booking.room.hotel.id, "room_id": booking.room.id})
    else:
        subject_name = booking.car.name
        date_range = f"{booking.pickup_date} → {booking.dropoff_date}"
        manage_url = reverse("car:carDetails", kwargs={"id": booking.car.id})

    context = {
        "status": result_status,          # success | failed | pending | error
        "title": result_title,
        "message": result_message,
        "statusdesc": statusdesc,         # gateway human message
        "refid": payment.refid,
        "tid": payment.provider_tid,
        "pay_account_masked": _mask_account(getattr(payment, "pay_account", "") or ""),
        "amount": booking.total_price,
        "currency": "RWF",
        "customer_name": getattr(booking.user, "name", "") or booking.user.get_username(),
        "customer_email": booking.user.email,
        "subject_name": subject_name,     # Car name or Room + Hotel
        "date_range": date_range,
        "manage_url": manage_url,
        "support_email": settings.EMAIL_HOST_USER,
    }

    return render(request, "pages/payment/confirmation.html", context, status=200 if result_status != "error" else 400)
