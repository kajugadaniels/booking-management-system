import json
import uuid
import logging
from payment.models import *
from payment.kpay_client import *
from django.conf import settings
from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET

logger = logging.getLogger(__name__)

def _make_refid() -> str:
    # Must be unique per KPay; a short uuid works well. :contentReference[oaicite:14]{index=14}
    return uuid.uuid4().hex[:16]

@require_POST
def start_payment(request, booking_uid=None):
    """
    Starts a payment for a booking. Expects JSON:
    {
      "method": "momo" | "cc",
      "msisdn": "078xxxxxxx" (required for momo; pass user's number for cc too),
      "email": "user@email.com",
      "cname": "Customer Name",
      "cnumber": "123456",
      "amount": 380100,               # in RWF (int) :contentReference[oaicite:15]{index=15}
      "details": "Car booking - ABC"
    }
    """
    try:
        body = json.loads(request.body.decode("utf-8"))
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    method = body.get("method")
    msisdn = (body.get("msisdn") or "").strip()
    email = (body.get("email") or "").strip()
    cname = (body.get("cname") or "").strip()
    cnumber = (body.get("cnumber") or "").strip()
    amount = int(body.get("amount") or 0)
    details = (body.get("details") or "").strip()

    if method not in ("momo", "cc"):
        return HttpResponseBadRequest("Unknown method")

    if amount <= 0 or not email or not cname or not cnumber:
        return HttpResponseBadRequest("Missing fields")

    if not msisdn:
        return HttpResponseBadRequest("msisdn is required")

    # Select bank id per method
    if method == "momo":
        bankid = guess_bankid_for_msisdn(msisdn)  # 63510 MTN, 63514 Airtel
    else:
        bankid = "000"  # Visa/MasterCard :contentReference[oaicite:16]{index=16}

    refid = _make_refid()
    payment = KPayPayment.objects.create(
        refid=refid,
        method=method,
        amount=amount,
        msisdn=msisdn,
        email=email,
        cname=cname,
        cnumber=cnumber,
        bankid=bankid,
        status="PENDING",
    )

    client = KPayClient()

    try:
        resp = client.pay(
            msisdn=msisdn,
            email=email,
            details=details or f"Car booking {booking_uid or ''}".strip(),
            refid=refid,
            amount=amount,
            cname=cname,
            cnumber=cnumber,
            pmethod=method,
            bankid=bankid,
        )
    except KPayError as e:
        logger.exception("KPay pay error")
        payment.status = "FAILED"
        payment.statusdesc = str(e)
        payment.save(update_fields=["status", "statusdesc", "updated_at"])
        return JsonResponse({"ok": False, "error": str(e)}, status=502)

    payment.raw_response = resp
    payment.tid = resp.get("tid") or payment.tid
    payment.save(update_fields=["tid", "raw_response", "updated_at"])

    # KPay returns:
    # - for queued transactions retcode=0 and often a checkout "url" (for card), or
    # - sometimes immediate success with statusid "01". :contentReference[oaicite:17]{index=17}
    statusid = resp.get("statusid")
    if statusid == "01":
        payment.status = "SUCCESS"
        payment.statusid = "01"
        payment.statusdesc = "SUCCESSFUL"
        payment.save(update_fields=["status", "statusid", "statusdesc", "updated_at"])
        return JsonResponse({"ok": True, "completed": True, "refid": refid, "tid": payment.tid})

    # Important: **Only redirect for card**. For MoMo we **do not** redirect;
    # we show "Approve on phone" and poll checkstatus or wait for webhook. :contentReference[oaicite:18]{index=18}
    if method == "cc":
        checkout = resp.get("url")  # KPay checkout page for card :contentReference[oaicite:19]{index=19}
        if checkout:
            return JsonResponse({"ok": True, "mode": "card", "redirect_url": checkout, "refid": refid, "tid": payment.tid})
        # Fallback: if no url, ask front-end to poll
        return JsonResponse({"ok": True, "mode": "card", "refid": refid, "tid": payment.tid})

    # MoMo
    return JsonResponse({"ok": True, "mode": "momo", "refid": refid, "tid": payment.tid})
    
@csrf_exempt
@require_POST
def kpay_webhook(request):
    """
    Postback handler (returl). KPay pushes async status here for all methods.
    We must return {"reply":"OK"} on success. :contentReference[oaicite:20]{index=20}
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

    try:
        payment = KPayPayment.objects.get(refid=refid) if refid else KPayPayment.objects.get(tid=tid)
    except KPayPayment.DoesNotExist:
        # Create a record if not found (rare)
        payment = KPayPayment.objects.create(refid=refid or uuid.uuid4().hex[:16], tid=tid, method="momo", amount=0)

    payment.raw_postback = payload
    payment.tid = tid or payment.tid
    payment.statusid = statusid
    payment.statusdesc = statusdesc

    # Map KPay status to local status. 01=success; others=error. :contentReference[oaicite:21]{index=21}
    if statusid == "01":
        payment.status = "SUCCESS"
    elif statusid in ("03", "0", "0.0"):  # treat "pending" variants as pending
        payment.status = "PENDING"
    else:
        payment.status = "FAILED"

    payment.save()
    return JsonResponse({"tid": payment.tid, "refid": payment.refid, "reply": "OK"})

@require_GET
def kpay_status(request, refid: str):
    """
    Poll status on demand. Response mirrors KPay 'checkstatus' with a simplified 'state'.
    """
    try:
        payment = KPayPayment.objects.get(refid=refid)
    except KPayPayment.DoesNotExist:
        return JsonResponse({"ok": False, "error": "Unknown payment"}, status=404)

    client = KPayClient()
    try:
        data = client.check_status(refid=refid, tid=payment.tid)
    except KPayError as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=502)

    # Update local
    payment.statusid = str(data.get("statusid") or "")
    payment.statusdesc = str(data.get("statusdesc") or "")
    payment.tid = data.get("tid") or payment.tid

    state = "PENDING"
    if payment.statusid == "01":
        state = "SUCCESS"
    elif payment.statusid and payment.statusid not in ("0", "03"):
        state = "FAILED"
    payment.status = state
    payment.save(update_fields=["status", "statusid", "statusdesc", "tid", "updated_at"])

    return JsonResponse({
        "ok": True,
        "state": state,
        "kpay": data,
    })

@require_GET
def kpay_redirect(request):
    """
    Browser redirect landing page for card payments.
    KPay sends data to 'redirecturl' (parse GET) and ALSO posts to webhook.
    We still verify via checkstatus for safety. :contentReference[oaicite:22]{index=22}
    """
    refid = request.GET.get("refid") or ""
    tid = request.GET.get("tid") or ""
    statusid = request.GET.get("statusid") or ""  # sometimes included

    if not refid and not tid:
        return HttpResponseBadRequest("Missing ref")

    # Prefer refid
    if not refid:
        try:
            payment = KPayPayment.objects.get(tid=tid)
            refid = payment.refid
        except KPayPayment.DoesNotExist:
            return HttpResponseBadRequest("Unknown payment")

    # Force a status check before finalizing UX
    client = KPayClient()
    try:
        data = client.check_status(refid=refid, tid=tid or None)
    except KPayError:
        data = {"statusid": statusid or "", "statusdesc": "redirect-only data"}

    # In your app you might redirect to your own Success/Failure page here:
    if str(data.get("statusid")) == "01":
        return HttpResponseRedirect(f"/payment/success/?refid={refid}")
    return HttpResponseRedirect(f"/payment/failed/?refid={refid}")
