from django import forms
from hotel.models import *
from django.forms import inlineformset_factory

class HotelForm(forms.ModelForm):
    class Meta:
        model = Hotel
        fields = [
            'name','description','stars','address','map_url',
            'country','province','district','sector','cell','village',
            'phone_number','email','website','is_active'
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows':3}),
            'map_url': forms.URLInput(),
            'province': forms.Select(attrs={'class':'form-select searchable'}),
            'stars': forms.Select(attrs={'class':'form-select'}),
        }

HotelImageFormSet = inlineformset_factory(
    Hotel, HotelImage,
    fields=('image','caption'),
    extra=3, can_delete=True,
    widgets={
      'caption': forms.TextInput(attrs={'placeholder':'Optional caption'})
    }
)
