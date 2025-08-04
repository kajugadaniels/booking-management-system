from django import forms
from car.models import *
from django.forms import inlineformset_factory

class CarForm(forms.ModelForm):
    class Meta:
        model = Car
        fields = [
            'name', 'car_brand', 'car_type', 'condition', 'fuel_type',
            'doors', 'year', 'transmission', 'color', 'body',
            'engine_capacity', 'mileage', 'price_per_day',
            'description', 'is_available',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class':'form-control'}),
            'car_brand': forms.Select(attrs={'class':'form-control select2'}),
            'car_type': forms.Select(attrs={'class':'form-control select2'}),
            'condition': forms.Select(attrs={'class':'form-control select2'}),
            'fuel_type': forms.Select(attrs={'class':'form-control select2'}),
            'doors': forms.Select(attrs={'class':'form-control select2'}),
            'year': forms.NumberInput(attrs={'class':'form-control'}),
            'transmission': forms.Select(attrs={'class':'form-control select2'}),
            'color': forms.Select(attrs={'class':'form-control select2'}),
            'body': forms.TextInput(attrs={'class':'form-control'}),
            'engine_capacity': forms.NumberInput(attrs={'class':'form-control'}),
            'mileage': forms.NumberInput(attrs={'class':'form-control'}),
            'price_per_day': forms.NumberInput(attrs={'class':'form-control'}),
            'description': forms.Textarea(attrs={'class':'form-control', 'rows':3}),
            'is_available': forms.CheckboxInput(attrs={'class':'form-check-input'}),
        }

# Inline formset for CarImage
CarImageFormSet = inlineformset_factory(
    Car, CarImage,
    fields=('image','caption'),
    extra=3,
    can_delete=True,
    widgets={
        'image': forms.FileInput(attrs={'class':'form-control-file'}),
        'caption': forms.TextInput(attrs={'class':'form-control','placeholder':'Caption (optional)'}),
    }
)

# Inline formset for CarFeature
CarFeatureFormSet = inlineformset_factory(
    Car, CarFeature,
    fields=('feature',),
    extra=3,
    can_delete=True,
    widgets={
        'feature': forms.Select(attrs={'class':'form-control select2','placeholder':'Select feature'}),
    }
)
