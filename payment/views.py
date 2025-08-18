import os
import json  # ✅ needed by webhook parsing
from django.urls import reverse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render, redirect
from django.http import (
    JsonResponse,
    HttpResponseBadRequest,
    HttpResponse,
    HttpResponseRedirect
)
from payment.models import *
from payment.utils import (
    initiate_payment,
    check_status,
    map_kpay_status_to_app,
    BANK_IDS,
)

# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def _kpay_urls(request):
    """
    Build KPay webhook (returl) and final redirect (redirecturl) we pass to KPay.
    """
    returl = request.build_absolute_uri(reverse('payment:kpay_webhook'))
    redirecturl = request.build_absolute_uri(reverse('payment:kpay_result'))
    return returl, redirecturl

def _is_http_url(value: str) -> bool:
    """
    Return True only for non-empty absolute http(s) URLs.
    Avoids Django trying to reverse a view name when strings like " " are passed to redirect().
    """
    if not isinstance(value, str):
        return False
    v = value.strip().lower()
    return v.startswith('http://') or v.startswith('https://')

def _apply_kpay_status(payment_obj, data: dict):
    """
    Apply a KPay response/webhook body to our local payment object.
    """
    tid = data.get("tid") or payment_obj.kpay_tid
    statusid = data.get("statusid")
    statusdesc = data.get("statusdesc")
    payaccount = data.get("payaccount")

    payment_obj.kpay_tid = tid
    payment_obj.pay_account = payaccount or payment_obj.pay_account
    payment_obj.status_code = statusid or payment_obj.status_code
    payment_obj.status_message = statusdesc or payment_obj.status_message
    payment_obj.raw_gateway_payload = data

    app_status = map_kpay_status_to_app(statusid)
    payment_obj.status = app_status
    payment_obj.save(update_fields=[
        'kpay_tid', 'pay_account', 'status_code', 'status_message',
        'raw_gateway_payload', 'status', 'updated_at'
    ])

# ------------------------------------------------------------
# Room payments
# ------------------------------------------------------------

@login_required
def payRoomBooking(request, invoice_number):
    payment = get_object_or_404(RoomPayment, invoice_number=invoice_number)

    # Ensure the logged-in user owns the booking
    if payment.booking.user != request.user:
        return redirect('base:home')

    # If not pending, bounce back to details to prevent duplicates
    if payment.status != 'pending':
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    returl, redirecturl = _kpay_urls(request)

    if request.method == 'POST':
        # Collect payment preference from user
        method = request.POST.get('method')  # 'mtn', 'airtel', 'card'
        phone = (request.POST.get('phone') or '').strip()
        if method not in ('mtn', 'airtel', 'card'):
            return HttpResponseBadRequest("Invalid payment method")

        pmethod = 'momo' if method in ('mtn', 'airtel') else 'cc'
        bankid = BANK_IDS['mtn'] if method == 'mtn' else (BANK_IDS['airtel'] if method == 'airtel' else BANK_IDS['card'])

        # Save selected method
        payment.pay_method = pmethod
        payment.save(update_fields=['pay_method', 'updated_at'])

        # Initiate KPay charge
        status_code, data = initiate_payment(
            refid=payment.invoice_number,
            amount=int(payment.booking.total_price),
            description=f"Room booking #{payment.booking.id} at {payment.booking.room.hotel.name}",
            email=payment.booking.user.email or "",
            cname=getattr(payment.booking.user, 'name', '') or "Guest",
            pmethod=pmethod,
            bankid=bankid,
            returl=returl,
            redirecturl=redirecturl,
            msisdn=phone if pmethod == 'momo' else None,
        )

        # Persist raw response + potential KPay tid
        payment.raw_gateway_payload = data
        payment.kpay_tid = (data or {}).get('tid') or payment.kpay_tid
        payment.save(update_fields=['raw_gateway_payload', 'kpay_tid', 'updated_at'])

        # For card payments, KPay may return an external checkout URL; guard it
        checkout_url = (data or {}).get('url')
        if _is_http_url(checkout_url):
            return HttpResponseRedirect(checkout_url)  # ✅ absolute external URL

        # No usable URL (typical for MoMo) -> stay on page and let user approve on phone
        return redirect('payment:payRoomBooking', invoice_number=payment.invoice_number)

    # GET: show a simple UI to pick MTN/Airtel/Card
    context = {
        'payment': payment,
        'booking': payment.booking,
    }
    return render(request, 'pages/payment/room_payment.html', context)

# ------------------------------------------------------------
# Car payments
# ------------------------------------------------------------

@login_required
def payCarBooking(request, invoice_number):
    payment = get_object_or_404(CarPayment, invoice_number=invoice_number)

    if payment.booking.user != request.user:
        return redirect('base:home')

    # If not pending, bounce back to car details
    if payment.status != 'pending':
        return redirect('car:carDetails', id=payment.booking.car.id)

    returl, redirecturl = _kpay_urls(request)

    if request.method == 'POST':
        method = request.POST.get('method')  # 'mtn', 'airtel', 'card'
        phone = (request.POST.get('phone') or '').strip()
        if method not in ('mtn', 'airtel', 'card'):
            return HttpResponseBadRequest("Invalid payment method")

        pmethod = 'momo' if method in ('mtn', 'airtel') else 'cc'
        bankid = BANK_IDS['mtn'] if method == 'mtn' else (BANK_IDS['airtel'] if method == 'airtel' else BANK_IDS['card'])

        payment.pay_method = pmethod
        payment.save(update_fields=['pay_method', 'updated_at'])

        status_code, data = initiate_payment(
            refid=payment.invoice_number,
            amount=int(payment.booking.total_price),
            description=f"Car booking #{payment.booking.id} - {payment.booking.car.name}",
            email=payment.booking.user.email or "",
            cname=getattr(payment.booking.user, 'name', '') or "Guest",
            pmethod=pmethod,
            bankid=bankid,
            returl=returl,
            redirecturl=redirecturl,
            msisdn=phone if pmethod == 'momo' else None,
        )

        payment.raw_gateway_payload = data
        payment.kpay_tid = (data or {}).get('tid') or payment.kpay_tid
        payment.save(update_fields=['raw_gateway_payload', 'kpay_tid', 'updated_at'])

        # ✅ Guard the URL; use external redirect only for absolute URLs
        checkout_url = (data or {}).get('url')
        if _is_http_url(checkout_url):
            return HttpResponseRedirect(checkout_url)

        # No (or invalid) URL => typical MoMo flow; stay on our page
        return redirect('payment:payCarBooking', invoice_number=payment.invoice_number)

    context = {
        'payment': payment,
        'booking': payment.booking,
    }
    return render(request, 'pages/payment/car_payment.html', context)

# ------------------------------------------------------------
# KPay webhook + result
# ------------------------------------------------------------

@csrf_exempt
def kpay_webhook(request):
    """
    KPay will POST transaction status to this URL (async).
    We must respond {"tid": "...", "refid": "...", "reply":"OK"} per KPay spec.
    """
    try:
        data = json.loads(request.body.decode() or "{}")
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    refid = data.get("refid")
    tid = data.get("tid")
    if not refid:
        return HttpResponseBadRequest("Missing refid")

    # try to update RoomPayment first, then CarPayment
    updated = False
    for model in (RoomPayment, CarPayment):
        try:
            p = model.objects.get(invoice_number=refid)
        except model.DoesNotExist:
            continue
        _apply_kpay_status(p, data)
        updated = True
        break

    # Respond OK even if not found to avoid repeated retries
    return JsonResponse({"tid": tid or "", "refid": refid, "reply": "OK"})

@login_required
def kpay_result(request):
    """
    Users may be redirected here (especially for card payments).
    We check the latest status from KPay and then send them to the original details page.
    """
    refid = request.GET.get("refid") or request.GET.get("reference") or request.GET.get("r")
    if not refid:
        return redirect('base:home')

    # Locate payment (room or car)
    payment = None
    for model in (RoomPayment, CarPayment):
        try:
            payment = model.objects.get(invoice_number=refid)
            break
        except model.DoesNotExist:
            continue
    if not payment:
        return redirect('base:home')

    # Double-check with KPay (source of truth)
    status_code, data = check_status(refid=payment.invoice_number, tid=payment.kpay_tid)
    _apply_kpay_status(payment, data or {})

    # Send user back to details page
    if isinstance(payment, RoomPayment):
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)
    else:
        return redirect('car:carDetails', id=payment.booking.car.id)

@login_required
def kpay_status_api(request, refid):
    """
    Lightweight status JSON (optional) if you want to poll from frontend.
    """
    # find payment
    payment = None
    for model in (RoomPayment, CarPayment):
        try:
            payment = model.objects.get(invoice_number=refid)
            break
        except model.DoesNotExist:
            continue
    if not payment:
        return JsonResponse({"error": "not found"}, status=404)

    # optionally refresh from gateway
    status_code, data = check_status(refid=payment.invoice_number, tid=payment.kpay_tid)
    _apply_kpay_status(payment, data or {})

    return JsonResponse({
        "status": payment.status,
        "status_code": payment.status_code,
        "status_message": payment.status_message,
        "tid": payment.kpay_tid,
        "refid": payment.invoice_number,
    })
