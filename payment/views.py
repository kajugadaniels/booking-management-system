import json
from payment.utils import *
from payment.models import *
from django.urls import reverse
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponse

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

    # Pick payment method from query (?method=cc for cards), default momo
    pmethod = request.GET.get("method", "momo")

    status_code, data = create_kpay_payment(
        request=request,
        refid=payment.refid,
        amount=int(payment.booking.total_price),
        details=f"Room booking {payment.booking.room.hotel.name} - {payment.booking.room.name}",
        customer_email=payment.booking.user.email or "",
        customer_name=getattr(payment.booking.user, "name", "") or payment.booking.user.get_username(),
        customer_phone=getattr(payment.booking.user, "phone_number", "") or "",
        pmethod=pmethod,
    )

    # Expect retcode == 0 and presence of url & tid
    retcode = data.get("retcode")
    tid = data.get("tid")
    url = data.get("url")

    if status_code != 200 or retcode != 0 or not tid or not url:
        messages.error(request, "Failed to initiate payment. Please try again.")
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    payment.provider_tid = tid
    payment.checkout_url = url
    payment.raw = data
    payment.save(update_fields=["provider_tid", "checkout_url", "raw"])

    return redirect(url)

@login_required
def payCarBooking(request, refid):
    payment = get_object_or_404(CarPayment, refid=refid)

    if payment.booking.user != request.user:
        return redirect('base:home')

    if payment.status != 'pending':
        return redirect('car:carDetails', id=payment.booking.car.id)

    if payment.checkout_url and payment.provider_tid:
        return redirect(payment.checkout_url)

    pmethod = request.GET.get("method", "momo")

    status_code, data = create_kpay_payment(
        request=request,
        refid=payment.refid,
        amount=int(payment.booking.total_price),
        details=f"Car booking - {payment.booking.car.name}",
        customer_email=payment.booking.user.email or "",
        customer_name=getattr(payment.booking.user, "name", "") or payment.booking.user.get_username(),
        customer_phone=getattr(payment.booking.user, "phone_number", "") or "",
        pmethod=pmethod,
    )

    retcode = data.get("retcode")
    tid = data.get("tid")
    url = data.get("url")

    if status_code != 200 or retcode != 0 or not tid or not url:
        messages.error(request, "Failed to initiate payment. Please try again.")
        return redirect('car:carDetails', id=payment.booking.car.id)

    payment.provider_tid = tid
    payment.checkout_url = url
    payment.raw = data
    payment.save(update_fields=["provider_tid", "checkout_url", "raw"])

    return redirect(url)

@csrf_exempt
def kpay_webhook(request):
    """
    KPay posts async updates here (statusid '01' = success).
    We must reply with {"tid": "...", "refid": "...", "reply": "OK"} after processing.
    """
    # NOTE: KPay relies on IP whitelisting + Basic Auth—ensure your server IP is whitelisted.
    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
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
        # Cannot map; still return OK so KPay doesn't keep retrying
        return JsonResponse({"tid": tid, "refid": refid, "reply": "OK"})

    # Update payment record
    if payaccount:
        payment.pay_account = payaccount
    payment.raw = data

    if statusid == "01":
        payment.status = "success"
        # Mark booking confirmed
        if isinstance(payment, RoomPayment):
            booking = payment.booking
            booking.status = "confirmed"
            booking.save(update_fields=["status"])
        else:
            booking = payment.booking
            booking.status = "confirmed"
            booking.save(update_fields=["status"])
    else:
        # Non-01 means failure/error from FI
        payment.status = "failed"

    payment.save()

    return JsonResponse({"tid": tid, "refid": refid, "reply": "OK"})

def _mask_account(value: str) -> str:
    """
    Mask a pay account (msisdn, card) for display.
    Keeps first 2 and last 2 characters when possible.
    """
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
        # Nothing to show — keep the user safe and informed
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
        "pay_account_masked": _mask_account(payment.pay_account or ""),
        "amount": booking.total_price,
        "currency": "RWF",
        "customer_name": getattr(booking.user, "name", "") or booking.user.get_username(),
        "customer_email": booking.user.email,
        "subject_name": subject_name,     # Car name or Room + Hotel
        "date_range": date_range,
        "manage_url": manage_url,
        "support_email": settings.EMAIL_HOST_USER,
    }

    # 5) Render a professional confirmation page
    return render(request, "pages/payment/confirmation.html", context, status=200 if result_status != "error" else 400)