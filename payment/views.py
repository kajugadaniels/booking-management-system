# payment/views.py
import json
import re
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render, redirect
from django.http import (
    JsonResponse,
    HttpResponseBadRequest,
    HttpResponseRedirect,
)
from django.contrib import messages

from payment.models import RoomPayment, CarPayment
from payment.utils import (
    initiate_payment,
    check_status,
    map_kpay_status_to_app,
    BANK_IDS,  # make sure these read from env in utils (KPAY_BANKID_MTN, KPAY_BANKID_AIRTEL, KPAY_BANKID_CARD)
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
    True only for non-empty absolute http(s) URLs.
    Prevents Django trying to reverse a bogus string like ' '.
    """
    if not isinstance(value, str):
        return False
    v = value.strip().lower()
    return v.startswith('http://') or v.startswith('https://')

def _apply_kpay_status(payment_obj, data: dict):
    """
    Apply a KPay response/webhook body to our local payment object.
    """
    tid = (data or {}).get("tid") or payment_obj.kpay_tid
    statusid = (data or {}).get("statusid")
    statusdesc = (data or {}).get("statusdesc")
    payaccount = (data or {}).get("payaccount")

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

_phone_re = re.compile(r"\D+")

def _normalize_rwanda_msisdn(raw: str) -> str | None:
    """
    Accept '078xxxxxxx', '25078xxxxxxx' (with spaces/dashes etc).
    Return '2507XXXXXXXX' (12 digits) or None if invalid.
    """
    if not raw:
        return None
    digits = _phone_re.sub("", raw)
    if digits.startswith("07") and len(digits) == 10:
        return "250" + digits
    if digits.startswith("2507") and len(digits) == 12:
        return digits
    return None

# ------------------------------------------------------------
# Room payments
# ------------------------------------------------------------

@login_required
def payRoomBooking(request, invoice_number):
    """
    Show the room payment page and accept a POST to initiate payment.
    For MoMo: we stay on page and poll webhook/status.
    For Card: if KPay returns a checkout URL, we redirect to it.
    """
    payment = get_object_or_404(RoomPayment, invoice_number=invoice_number)

    # Ensure ownership
    if payment.booking.user != request.user:
        return redirect('base:home')

    # Prevent duplicate processing
    if payment.status != 'pending':
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    returl, redirecturl = _kpay_urls(request)

    if request.method == 'POST':
        method = (request.POST.get('method') or '').strip()  # 'mtn', 'airtel', 'card'
        phone = (request.POST.get('phone') or '').strip()

        if method not in ('mtn', 'airtel', 'card'):
            return HttpResponseBadRequest("Invalid payment method")

        pmethod = 'momo' if method in ('mtn', 'airtel') else 'cc'
        bankid = BANK_IDS['mtn'] if method == 'mtn' else (BANK_IDS['airtel'] if method == 'airtel' else BANKIDS['card'])

        # Validate phone for MoMo
        msisdn = None
        if pmethod == 'momo':
            msisdn = _normalize_rwanda_msisdn(phone)
            if not msisdn:
                messages.error(request, "Please enter a valid mobile number like 2507XXXXXXXX.")
                return redirect('payment:payRoomBooking', invoice_number=payment.invoice_number)

        payment.pay_method = pmethod
        payment.save(update_fields=['pay_method', 'updated_at'])

        # Fire the charge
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
            msisdn=msisdn,
        )

        # Persist raw response + potential KPay tid
        payment.raw_gateway_payload = data
        payment.kpay_tid = (data or {}).get('tid') or payment.kpay_tid
        payment.save(update_fields=['raw_gateway_payload', 'kpay_tid', 'updated_at'])

        # Show gateway message if present (useful during testing)
        statusdesc = (data or {}).get('statusdesc')
        if statusdesc:
            messages.info(request, statusdesc)

        # Card flow: redirect if and only if a real external checkout URL is provided
        checkout_url = (data or {}).get('url')
        if pmethod == 'cc':
            if _is_http_url(checkout_url):
                return HttpResponseRedirect(checkout_url)
            messages.error(request, "Card checkout link was not provided by the payment gateway. Please try again or contact support.")
            return redirect('payment:payRoomBooking', invoice_number=payment.invoice_number)

        # MoMo flow: stay on page
        messages.info(request, "Payment request sent. If using Mobile Money, approve the prompt on your phone, then the status here will update.")
        return redirect('payment:payRoomBooking', invoice_number=payment.invoice_number)

    # GET: render page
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
    """
    Show the car payment page and accept a POST to initiate payment.
    For MoMo: stay and poll. For Card: redirect to gateway checkout URL when provided.
    """
    payment = get_object_or_404(CarPayment, invoice_number=invoice_number)

    if payment.booking.user != request.user:
        return redirect('base:home')

    if payment.status != 'pending':
        return redirect('car:carDetails', id=payment.booking.car.id)

    returl, redirecturl = _kpay_urls(request)

    if request.method == 'POST':
        method = (request.POST.get('method') or '').strip()  # 'mtn', 'airtel', 'card'
        phone = (request.POST.get('phone') or '').strip()

        if method not in ('mtn', 'airtel', 'card'):
            return HttpResponseBadRequest("Invalid payment method")

        pmethod = 'momo' if method in ('mtn', 'airtel') else 'cc'
        bankid = BANK_IDS['mtn'] if method == 'mtn' else (BANK_IDS['airtel'] if method == 'airtel' else BANK_IDS['card'])

        # Validate phone for MoMo
        msisdn = None
        if pmethod == 'momo':
            msisdn = _normalize_rwanda_msisdn(phone)
            if not msisdn:
                messages.error(request, "Please enter a valid mobile number like 2507XXXXXXXX.")
                return redirect('payment:payCarBooking', invoice_number=payment.invoice_number)

        payment.pay_method = pmethod
        payment.save(update_fields=['pay_method', 'updated_at'])

        # Fire the charge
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
            msisdn=msisdn,
        )

        payment.raw_gateway_payload = data
        payment.kpay_tid = (data or {}).get('tid') or payment.kpay_tid
        payment.save(update_fields=['raw_gateway_payload', 'kpay_tid', 'updated_at'])

        statusdesc = (data or {}).get('statusdesc')
        if statusdesc:
            messages.info(request, statusdesc)

        # Card flow: redirect to external checkout URL when provided
        checkout_url = (data or {}).get('url')
        if pmethod == 'cc':
            if _is_http_url(checkout_url):
                return HttpResponseRedirect(checkout_url)
            messages.error(request, "Card checkout link was not provided by the payment gateway. Please try again or contact support.")
            return redirect('payment:payCarBooking', invoice_number=payment.invoice_number)

        # MoMo flow: stay here
        messages.info(request, "Payment request sent. If using Mobile Money, approve the prompt on your phone, then the status here will update.")
        return redirect('payment:payCarBooking', invoice_number=payment.invoice_number)

    context = {
        'payment': payment,
        'booking': payment.booking,
    }
    return render(request, 'pages/payment/car_payment.html', context)

# ------------------------------------------------------------
# KPay webhook + result + status API
# ------------------------------------------------------------

@csrf_exempt
def kpay_webhook(request):
    """
    KPay will POST transaction status here (async).
    Respond with {"tid": "...", "refid": "...", "reply":"OK"} regardless of local state
    to avoid retry storms; your DB is still updated when found.
    """
    try:
        data = json.loads(request.body.decode() or "{}")
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    refid = data.get("refid")
    tid = data.get("tid")
    if not refid:
        return HttpResponseBadRequest("Missing refid")

    # Try RoomPayment then CarPayment
    for model in (RoomPayment, CarPayment):
        try:
            p = model.objects.get(invoice_number=refid)
            _apply_kpay_status(p, data or {})
            break
        except model.DoesNotExist:
            continue

    return JsonResponse({"tid": tid or "", "refid": refid, "reply": "OK"})

@login_required
def kpay_result(request):
    """
    Card/hosted checkout redirect lands here.
    We reconcile status with KPay and send the user back to the original details page.
    """
    refid = request.GET.get("refid") or request.GET.get("reference") or request.GET.get("r")
    if not refid:
        return redirect('base:home')

    payment = None
    for model in (RoomPayment, CarPayment):
        try:
            payment = model.objects.get(invoice_number=refid)
            break
        except model.DoesNotExist:
            continue
    if not payment:
        return redirect('base:home')

    # Source of truth check
    status_code, data = check_status(refid=payment.invoice_number, tid=payment.kpay_tid)
    _apply_kpay_status(payment, data or {})

    if isinstance(payment, RoomPayment):
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)
    return redirect('car:carDetails', id=payment.booking.car.id)

@login_required
def kpay_status_api(request, refid):
    """
    Lightweight status JSON (used by the payment pages to poll).
    """
    payment = None
    for model in (RoomPayment, CarPayment):
        try:
            payment = model.objects.get(invoice_number=refid)
            break
        except model.DoesNotExist:
            continue
    if not payment:
        return JsonResponse({"error": "not found"}, status=404)

    # Optional fresh check
    status_code, data = check_status(refid=payment.invoice_number, tid=payment.kpay_tid)
    _apply_kpay_status(payment, data or {})

    return JsonResponse({
        "status": payment.status,
        "status_code": payment.status_code,
        "status_message": payment.status_message,
        "tid": payment.kpay_tid,
        "refid": payment.invoice_number,
    })
