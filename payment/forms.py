from django import forms
from payment.utils import normalize_msisdn, looks_like_rw_momo

MOMO_PLACEHOLDER = "0781234567 or 250781234567"

class MomoPhoneForm(forms.Form):
    msisdn = forms.CharField(
        label="Mobile Money number",
        max_length=13,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "inputmode": "numeric",
                "autocomplete": "tel",
                "placeholder": MOMO_PLACEHOLDER,
                # 07 + (2|3|8|9) + 7 digits  OR  2507 + (2|3|8|9) + 7 digits
                "pattern": r"(07[2389]\d{7}|2507[2389]\d{7})",
                "title": f"Enter a valid Rwandan MoMo number, e.g. {MOMO_PLACEHOLDER}",
            }
        ),
        help_text="Use an MTN (078/079) or Airtel (072/073) number. Both 07… and 2507… formats are accepted.",
    )

    def clean_msisdn(self):
        raw = (self.cleaned_data.get("msisdn") or "").strip()
        msisdn = normalize_msisdn(raw)
        if not looks_like_rw_momo(msisdn):
            raise forms.ValidationError(
                "Please enter a valid Rwandan MoMo number starting with 072, 073, 078, or 079 "
                f"(e.g. {MOMO_PLACEHOLDER})."
            )
        return msisdn
