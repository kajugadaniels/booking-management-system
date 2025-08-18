from car.models import *
from hotel.models import *
from django.db import models
from django.db.models import JSONField
from django.contrib.postgres.fields import JSONField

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
