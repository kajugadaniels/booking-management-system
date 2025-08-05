from django import forms
from hotel.models import *
from django.forms import inlineformset_factory

class HotelForm(forms.ModelForm):
    class Meta:
        model = Hotel
        exclude = ['partner', 'created_at']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Hotel name'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'stars': forms.Select(attrs={'class': 'form-select'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
            'map_url': forms.URLInput(attrs={'class': 'form-control'}),
            'country': forms.TextInput(attrs={'class': 'form-control'}),
            'province': forms.Select(attrs={'class': 'form-select'}),
            'district': forms.TextInput(attrs={'class': 'form-control'}),
            'sector': forms.TextInput(attrs={'class': 'form-control'}),
            'cell': forms.TextInput(attrs={'class': 'form-control'}),
            'village': forms.TextInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'website': forms.URLInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

class HotelImageForm(forms.ModelForm):
    class Meta:
        model = HotelImage
        fields = ['image', 'caption']
        widgets = {
            'image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'caption': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional caption'}),
        }

HotelImageFormSet = inlineformset_factory(
    Hotel,
    HotelImage,
    form=HotelImageForm,
    extra=1,
    can_delete=True
)

class HotelRoomForm(forms.ModelForm):
    class Meta:
        model = HotelRoom
        exclude = ['hotel', 'created_at']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'room_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'bed_type': forms.Select(attrs={'class': 'form-select'}),
            'occupancy': forms.NumberInput(attrs={'class': 'form-control'}),
            'size': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 30 sqm'}),
            'price_per_night': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'refundable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

class RoomImageForm(forms.ModelForm):
    class Meta:
        model = RoomImage
        fields = ['image', 'caption']
        widgets = {
            'image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'caption': forms.TextInput(attrs={'class': 'form-control'}),
        }

class RoomAmenityForm(forms.ModelForm):
    class Meta:
        model = RoomAmenity
        fields = ['amenity']
        widgets = {
            'amenity': forms.Select(attrs={'class': 'form-select select2'}),
        }

RoomImageFormSet = inlineformset_factory(
    HotelRoom, RoomImage,
    form=RoomImageForm,
    extra=1,
    can_delete=True
)

RoomAmenityFormSet = inlineformset_factory(
    HotelRoom, RoomAmenity,
    form=RoomAmenityForm,
    extra=1,
    can_delete=True
)