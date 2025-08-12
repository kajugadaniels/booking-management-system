import json
from payment.utils import *
from payment.models import *
from django.urls import reverse
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.shortcuts import get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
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

@login_required
def kpay_return(request):
    """
    Users land here after completing a card flow (and sometimes MoMo).
    We re-check status (recommended by KPay) and then redirect to detail pages.
    """
    tid = request.GET.get("tid")
    refid = request.GET.get("refid")

    # locate payment
    rp = RoomPayment.objects.filter(refid=refid).first()
    cp = None if rp else CarPayment.objects.filter(refid=refid).first()
    payment = rp or cp
    if not payment and tid:
        rp = RoomPayment.objects.filter(provider_tid=tid).first()
        cp = None if rp else CarPayment.objects.filter(provider_tid=tid).first()
        payment = rp or cp

    if not payment:
        messages.error(request, "Payment not found.")
        return redirect('base:home')

    code, data = check_kpay_status(tid=payment.provider_tid, refid=payment.refid)
    statusid = data.get("statusid")

    if statusid == "01":
        payment.status = "success"
        if isinstance(payment, RoomPayment):
            booking = payment.booking
            booking.status = "confirmed"
            booking.save(update_fields=["status"])
        else:
            booking = payment.booking
            booking.status = "confirmed"
            booking.save(update_fields=["status"])
        payment.raw = data
        payment.save(update_fields=["status", "raw"])
        messages.success(request, "Payment successful. Thank you!")
    elif statusid:
        payment.status = "failed"
        payment.raw = data
        payment.save(update_fields=["status", "raw"])
        messages.error(request, "Payment failed.")
    else:
        messages.info(request, "Payment is still pending. If already paid, it will update shortly.")

    # redirect back to the booking page
    if isinstance(payment, RoomPayment):
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)
    return redirect('car:carDetails', id=payment.booking.car.id)