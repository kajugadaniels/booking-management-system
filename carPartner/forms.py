from django import forms
from car.models import *
from django.forms import inlineformset_factory
class CarForm(forms.ModelForm):
    class Meta:
        model = Car
        fields = [
            'name', 'car_brand', 'car_type', 'condition', 'fuel_type',
            'doors', 'year', 'transmission', 'color', 'body',
            'engine_capacity', 'mileage', 'price_per_day', 'description', 'is_available'
        ]
        widgets = {
            'car_brand': forms.Select(attrs={'class': 'form-select select2', 'data-live-search': 'true'}),
            'car_type': forms.Select(attrs={'class': 'form-select select2', 'data-live-search': 'true'}),
            'condition': forms.Select(attrs={'class': 'form-select'}),
            'fuel_type': forms.Select(attrs={'class': 'form-select'}),
            'doors': forms.Select(attrs={'class': 'form-select'}),
            'transmission': forms.Select(attrs={'class': 'form-select'}),
            'color': forms.Select(attrs={'class': 'form-select select2', 'data-live-search': 'true'}),
        }

class CarImageForm(forms.ModelForm):
    class Meta:
        model = CarImage
        fields = ['image', 'caption']
        widgets = {
            'image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'caption': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional caption'}),
        }

class CarFeatureForm(forms.ModelForm):
    class Meta:
        model = CarFeature
        fields = ['feature']
        widgets = {
            'feature': forms.Select(attrs={'class': 'form-select select2', 'data-live-search': 'true'}),
        }

CarImageFormSet = inlineformset_factory(
    Car, CarImage,
    form=CarImageForm,
    extra=1,
    can_delete=True
)

CarFeatureFormSet = inlineformset_factory(
    Car, CarFeature,
    form=CarFeatureForm,
    extra=1,
    can_delete=True
)
