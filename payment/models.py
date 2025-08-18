from django.db import models
from car.models import CarBooking
from hotel.models import RoomBooking

class BasePayment(models.Model):
    """
    Common fields for payments across booking types.
    - invoice_number: we reuse this as our KPay 'refid' (your system's unique reference).
    - kpay_tid: KPay internal payment reference 'tid'
    - status: high-level app status (pending/success/failed)
    - status_code/status_message: KPay's statusid/statusdesc for audit/trace
    - pay_method: 'momo', 'cc', 'spenn', 'smartcash', 'bank'
    - pay_account: phone or card masked account returned by webhook
    - raw_gateway_payload: last raw JSON payload we received from KPay
    """
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    invoice_number = models.CharField(max_length=100, unique=True, null=True, blank=True)  # used as KPay 'refid'
    kpay_tid = models.CharField(max_length=100, null=True, blank=True, db_index=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    status_code = models.CharField(max_length=10, null=True, blank=True)        # KPay statusid / error code
    status_message = models.CharField(max_length=255, null=True, blank=True)    # KPay statusdesc

    pay_method = models.CharField(max_length=20, null=True, blank=True)
    pay_account = models.CharField(max_length=64, null=True, blank=True)

    raw_gateway_payload = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ['-created_at']

    # Helpers
    def mark_success(self, payload=None):
        self.status = 'success'
        self.status_code = '01'  # KPay: successful payment
        self.status_message = 'Successfully processed transaction.'
        if payload:
            self.raw_gateway_payload = payload
        self.save(update_fields=['status', 'status_code', 'status_message', 'raw_gateway_payload', 'updated_at'])

    def mark_failed(self, code='02', message='Payment failed', payload=None):
        self.status = 'failed'
        self.status_code = code
        self.status_message = message
        if payload:
            self.raw_gateway_payload = payload
        self.save(update_fields=['status', 'status_code', 'status_message', 'raw_gateway_payload', 'updated_at'])

    def mark_pending(self, code='03', message='Pending transaction', payload=None):
        self.status = 'pending'
        self.status_code = code
        self.status_message = message
        if payload:
            self.raw_gateway_payload = payload
        self.save(update_fields=['status', 'status_code', 'status_message', 'raw_gateway_payload', 'updated_at'])


class RoomPayment(BasePayment):
    booking = models.OneToOneField(RoomBooking, on_delete=models.CASCADE, related_name='payment', null=True, blank=True)

    def __str__(self):
        return f"{self.booking.user.name} - {self.invoice_number} ({self.status})"


class CarPayment(BasePayment):
    booking = models.OneToOneField(CarBooking, on_delete=models.CASCADE, related_name='payment', null=True, blank=True)

    def __str__(self):
        return f"{self.booking.user.name} - {self.invoice_number} ({self.status})"
