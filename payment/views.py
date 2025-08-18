import os
from payment.utils import *
from payment.models import *
from dotenv import load_dotenv
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseForbidden

load_dotenv()

KPAY_WEBHOOK_TOKEN = os.getenv("KPAY_WEBHOOK_TOKEN", "")

def _update_payment_from_status(model_obj, status_json: dict) -> None:
    """
    Update our Payment row based on KPay canonical status payload.
    Expected fields: statusid ("01" success), momtransactionid, payaccount, tid.
    """
    statusid = str(status_json.get("statusid", "")).zfill(2)
    model_obj.provider_tid = status_json.get("tid") or model_obj.provider_tid
    model_obj.provider_txn_id = status_json.get("momtransactionid") or model_obj.provider_txn_id
    model_obj.pay_account = status_json.get("payaccount") or model_obj.pay_account

    if statusid == "01":
        model_obj.status = "success"
    elif statusid == "02":
        model_obj.status = "failed"
    # else: other error codes → keep as pending or set failed based on your preference
    model_obj.save(update_fields=["provider_tid", "provider_txn_id", "pay_account", "status", "updated_at"])

@login_required
def payRoomBooking(request, invoice_number):
    """
    Start / resume KPay flow for a room booking.
    - Creates a KPay payment session and redirects the user to KPay checkout.
    - If KPay instantly marks as successful, we finalize and send user back to room page.
    """
    payment = get_object_or_404(RoomPayment, invoice_number=invoice_number)

    # Ensure the logged-in user owns the booking
    if payment.booking.user != request.user:
        return redirect('base:home')

    # Already processed? Back to room.
    if payment.status != 'pending':
        return redirect('hotel:roomDetails', hotel_id=payment.booking.room.hotel.id, room_id=payment.booking.room.id)

    booking = payment.booking
    user = booking.user

    # Build “details” for the gateway
    details = f"Room booking at {booking.room.hotel.name} for {user.name}"

    # KPay init (momo by default). If you want card, pass pmethod='cc' and bank BANK_CARDS.
    result = initiate_payment(
        request,
        refid=payment.invoice_number,                    # we store our refid as invoice_number
        amount=int(booking.total_price),                 # docs require integer RWF
        details=details,
        email=user.email or "noemail@example.com",
        cname=getattr(user, 'name', user.email or "Guest"),
        msisdn=(getattr(user, 'phone_number', None) or "0780000000"),
        pmethod=request.GET.get("pmethod", "momo"),
        bankid=request.GET.get("bankid", None),
    )

    # Persist provider tid if provided
    if result.tid and not payment.provider_tid:
        payment.provider_tid = result.tid
        payment.save(update_fields=["provider_tid", "updated_at"])

    # If we got a checkout URL, send the user there
    if result.checkout_url:
        return redirect(result.checkout_url)

    # If result returned immediate “statusid”
    status_json = result.raw
    if "statusid" in status_json:
        _update_payment_from_status(payment, status_json)
        if payment.status == "success":
            messages.success(request, "Payment successful. Thank you!")
        else:
            messages.error(request, f"Payment failed: {status_json.get('statusdesc', 'Unknown error')}")
    else:
        messages.error(request, "Unable to start payment. Please try again.")

    return redirect('hotel:roomDetails', hotel_id=booking.room.hotel.id, room_id=booking.room.id)

@login_required
def payCarBooking(request, invoice_number):
    """
    Start / resume KPay flow for a car booking.
    """
    payment = get_object_or_404(CarPayment, invoice_number=invoice_number)

    if payment.booking.user != request.user:
        return redirect('base:home')

    if payment.status != 'pending':
        return redirect('car:carDetails', id=payment.booking.car.id)

    booking = payment.booking
    user = booking.user
    details = f"Car booking ({booking.car.name}) for {user.name}"

    result = initiate_payment(
        request,
        refid=payment.invoice_number,
        amount=int(booking.total_price),
        details=details,
        email=user.email or "noemail@example.com",
        cname=getattr(user, 'name', user.email or "Guest"),
        msisdn=(getattr(user, 'phone_number', None) or "0780000000"),
        pmethod=request.GET.get("pmethod", "momo"),
        bankid=request.GET.get("bankid", None),
    )

    if result.tid and not payment.provider_tid:
        payment.provider_tid = result.tid
        payment.save(update_fields=["provider_tid", "updated_at"])

    if result.checkout_url:
        return redirect(result.checkout_url)

    status_json = result.raw
    if "statusid" in status_json:
        _update_payment_from_status(payment, status_json)
        if payment.status == "success":
            messages.success(request, "Payment successful. Thank you!")
        else:
            messages.error(request, f"Payment failed: {status_json.get('statusdesc', 'Unknown error')}")
    else:
        messages.error(request, "Unable to start payment. Please try again.")

    return redirect('car:carDetails', id=booking.car.id)

@csrf_exempt
def kpay_webhook(request):
    """
    Asynchronous postback (returl) from KPay.
    We *verify* the transaction via check_status (as recommended by KPay docs)
    before updating our DB, and we return the expected {"reply":"OK"}.
    """
    # Light protection: shared token in querystring
    token = request.GET.get("token")
    if KPAY_WEBHOOK_TOKEN and token != KPAY_WEBHOOK_TOKEN:
        return HttpResponseForbidden("Invalid token")

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    refid = data.get("refid")
    tid = data.get("tid")

    # Determine type by refid across both tables
    rp = RoomPayment.objects.filter(invoice_number=refid).first()
    cp = None if rp else CarPayment.objects.filter(invoice_number=refid).first()
    if not rp and not cp:
        # Nothing to update, but acknowledge to avoid retries storm.
        return JsonResponse({"tid": tid or "", "refid": refid or "", "reply": "OK"})

    # Canonical status (recommended) —— returns same structure as postback
    status_json = check_status(refid=refid, tid=tid)

    if rp:
        _update_payment_from_status(rp, status_json)
    if cp:
        _update_payment_from_status(cp, status_json)

    # KPay expects this shape:
    return JsonResponse({"tid": tid or status_json.get("tid", ""), "refid": refid or status_json.get("refid", ""), "reply": "OK"})

@login_required
def kpay_return(request):
    """
    Synchronous user redirect from card flows (or after momo); we double-check status and route back.
    """
    refid = request.GET.get("refid")
    if not refid:
        return redirect("base:home")

    rp = RoomPayment.objects.filter(invoice_number=refid).select_related("booking__room__hotel").first()
    cp = None if rp else CarPayment.objects.filter(invoice_number=refid).select_related("booking__car").first()

    if not rp and not cp:
        messages.error(request, "Payment reference not found.")
        return redirect("base:home")

    status_json = check_status(refid=refid)
    model = rp or cp
    _update_payment_from_status(model, status_json)

    if rp:
        if model.status == "success":
            messages.success(request, "Payment successful. Your room is booked!")
        elif model.status == "failed":
            messages.error(request, f"Payment failed: {status_json.get('statusdesc','')}")
        return redirect("hotel:roomDetails", hotel_id=rp.booking.room.hotel.id, room_id=rp.booking.room.id)

    if cp:
        if model.status == "success":
            messages.success(request, "Payment successful. Your car booking is confirmed!")
        elif model.status == "failed":
            messages.error(request, f"Payment failed: {status_json.get('statusdesc','')}")
        return redirect("car:carDetails", id=cp.booking.car.id)
