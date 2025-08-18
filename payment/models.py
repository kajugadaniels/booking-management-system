# payment/models.py
from car.models import *
from hotel.models import *
from django.db import models

class RoomPayment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    booking = models.OneToOneField(RoomBooking, on_delete=models.CASCADE, related_name='payment', null=True, blank=True)
    invoice_number = models.CharField(max_length=100, unique=True, null=True, blank=True)  # we’ll store KPay refid here
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    # --- NEW fields to track provider response (optional, nullable) ---
    provider_tid = models.CharField(max_length=100, null=True, blank=True)         # KPay tid
    provider_txn_id = models.CharField(max_length=100, null=True, blank=True)      # e.g., momtransactionid
    pay_account = models.CharField(max_length=30, null=True, blank=True)           # MSISDN or account used

    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    def __str__(self):
        return f"{self.booking.user.name} - {self.invoice_number} ({self.status})"

class CarPayment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    booking = models.OneToOneField(CarBooking, on_delete=models.CASCADE, related_name='payment', null=True, blank=True)
    invoice_number = models.CharField(max_length=100, unique=True, null=True, blank=True)  # KPay refid
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', null=True, blank=True)

    # --- NEW fields ---
    provider_tid = models.CharField(max_length=100, null=True, blank=True)
    provider_txn_id = models.CharField(max_length=100, null=True, blank=True)
    pay_account = models.CharField(max_length=30, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    def __str__(self):
        return f"{self.booking.user.name} - {self.invoice_number} ({self.status})"
