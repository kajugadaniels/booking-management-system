from django import forms
from car.models import *
from django.forms import inlineformset_factory

class CarForm(forms.ModelForm):
    features = forms.ModelMultipleChoiceField(
        queryset=Feature.objects.all().order_by('name'),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input me-2'})
    )

    class Meta:
        model = Car
        # include the pseudo field 'features' for ordering/labeling in the form
        fields = [
            'name', 'car_brand', 'car_type', 'condition', 'fuel_type', 'doors', 'year',
            'transmission', 'color', 'body', 'engine_capacity', 'mileage',
            'price_per_day', 'description', 'is_available', 'features'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Car name', 'required': True}),
            'car_brand': forms.Select(attrs={'class': 'form-select select2', 'required': True}),
            'car_type': forms.Select(attrs={'class': 'form-select select2', 'required': True}),
            'condition': forms.Select(attrs={'class': 'form-select', 'required': True}),
            'fuel_type': forms.Select(attrs={'class': 'form-select', 'required': True}),
            'doors': forms.Select(attrs={'class': 'form-select', 'required': True}),
            'year': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 2023', 'required': True}),
            'transmission': forms.Select(attrs={'class': 'form-select', 'required': True}),
            'color': forms.Select(attrs={'class': 'form-select select2', 'required': True}),
            'body': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'engine_capacity': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1', 'required': True}),
            'mileage': forms.NumberInput(attrs={'class': 'form-control', 'required': True}),
            'price_per_day': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'required': True}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'is_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        """
        Prefill features on edit
        """
        super().__init__(*args, **kwargs)
        instance = kwargs.get('instance')
        if instance and instance.pk:
            self.fields['features'].initial = Feature.objects.filter(
                carfeature__car=instance
            ).values_list('pk', flat=True)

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
