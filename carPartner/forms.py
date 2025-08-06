from django import forms
from car.models import *
from ckeditor.widgets import CKEditorWidget
from django.forms import inlineformset_factory

class CarForm(forms.ModelForm):
    class Meta:
        model = Car
        exclude = ['partner', 'created_at']
        fields = [
            'name', 'car_brand', 'car_type', 'condition', 'fuel_type', 'doors', 'year',
            'transmission', 'color', 'body', 'engine_capacity', 'mileage',
            'price_per_day', 'description', 'is_available',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Car name', 'required': True}),
            'car_brand': forms.Select(attrs={'class': 'form-select select2', 'required': True}),
            'car_type': forms.Select(attrs={'class': 'form-select select2', 'required': True}),
            'condition': forms.Select(attrs={'class': 'form-select'}),
            'fuel_type': forms.Select(attrs={'class': 'form-select'}),
            'doors': forms.Select(attrs={'class': 'form-select'}),
            'year': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2023'}),
            'transmission': forms.Select(attrs={'class': 'form-select'}),
            'color': forms.Select(attrs={'class': 'form-select select2'}),
            'body': forms.TextInput(attrs={'class': 'form-control'}),
            'engine_capacity': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'mileage': forms.NumberInput(attrs={'class': 'form-control'}),
            'price_per_day': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'description': CKEditorWidget(),
            'is_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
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
