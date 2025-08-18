from car.models import *
from hotel.models import *
from django.db import models
from django.db.models import JSONField
from django.contrib.postgres.fields import JSONField

class KPayPayment(models.Model):
    METHOD_CHOICES = (
        ("momo", "Mobile Money"),
        ("cc", "Card"),
    )
    STATUS_CHOICES = (
        ("INIT", "Initialized"),
        ("PENDING", "Pending"),
        ("SUCCESS", "Success"),
        ("FAILED", "Failed"),
    )

    # Your domain object (e.g., CarBooking) could be FK'd here if needed
    refid = models.CharField(max_length=50, unique=True, db_index=True)
    tid = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    method = models.CharField(max_length=10, choices=METHOD_CHOICES)
    amount = models.PositiveIntegerField()
    currency = models.CharField(max_length=5, default="RWF")
    msisdn = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    cname = models.CharField(max_length=200, blank=True)
    cnumber = models.CharField(max_length=50, blank=True)
    bankid = models.CharField(max_length=10, blank=True)

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="INIT")
    statusid = models.CharField(max_length=10, blank=True)       # raw KPay statusid (01, 02, 03...)
    statusdesc = models.TextField(blank=True)

    raw_request = models.JSONField(blank=True, null=True)
    raw_response = models.JSONField(blank=True, null=True)
    raw_postback = models.JSONField(blank=True, null=True)

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"KPayPayment(refid={self.refid}, tid={self.tid}, status={self.status})"

class RoomPayment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    booking = models.OneToOneField(RoomBooking, on_delete=models.CASCADE, related_name='payment', null=True, blank=True)
    # New provider-agnostic fields
    provider = models.CharField(max_length=50, default='kpay')
    refid = models.CharField(max_length=100, unique=True, null=True, blank=True)
    provider_tid = models.CharField(max_length=100, null=True, blank=True)
    checkout_url = models.URLField(null=True, blank=True)
    pay_account = models.CharField(max_length=50, null=True, blank=True)
    raw = models.JSONField(null=True, blank=True)

    # legacy field kept for compatibility (not used by KPay)
    invoice_number = models.CharField(max_length=100, unique=True, null=True, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.booking.user.name} - {self.refid} ({self.status})"

class CarPayment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    booking = models.OneToOneField(CarBooking, on_delete=models.CASCADE, related_name='payment', null=True, blank=True)
    provider = models.CharField(max_length=50, default='kpay', null=True, blank=True)
    refid = models.CharField(max_length=100, unique=True, null=True, blank=True)
    provider_tid = models.CharField(max_length=100, null=True, blank=True)
    checkout_url = models.URLField(null=True, blank=True)
    pay_account = models.CharField(max_length=50, null=True, blank=True)
    raw = models.JSONField(null=True, blank=True)

    # legacy field kept for compatibility (not used by KPay)
    invoice_number = models.CharField(max_length=100, unique=True, null=True, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.booking.user.name} - {self.refid} ({self.status})"
