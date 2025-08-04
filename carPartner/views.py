from partner.models import *
from carPartner.forms import *
from django.contrib import messages
from django.core.paginator import Paginator
from partner.decorators import car_owner_required
from django.shortcuts import render, redirect, get_object_or_404

@car_owner_required
def dashboard(request):
    return render(request, 'partners/pages/car/dashboard.html')

@car_owner_required
def getCars(request):
    """
    List all cars belonging to the logged-in Car Owner partner,
    with pagination.
    """
    qs = Car.objects.filter(partner=request.user).order_by('-created_at')
    paginator = Paginator(qs, 10)  # Show 10 cars per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
    }

    return render(request, 'partners/pages/car/cars/index.html', context)

@car_owner_required
def addCar(request):
    """
    Create a new Car, auto-assigning the logged-in Partner,
    plus dynamic images & features via inline formsets.
    """
    if request.method == 'POST':
        form = CarForm(request.POST, request.FILES)
        # assign partner so Model.clean() won't see None
        form.instance.partner = request.user

        img_fs = CarImageFormSet(request.POST, request.FILES, instance=form.instance, prefix='images')
        feat_fs = CarFeatureFormSet(request.POST, instance=form.instance, prefix='features')

        if form.is_valid() and img_fs.is_valid() and feat_fs.is_valid():
            car = form.save()  # partner already set
            img_fs.instance = car
            img_fs.save()
            feat_fs.instance = car
            feat_fs.save()

            messages.success(request, "Car created successfully!")
            return redirect('carPartner:getCars')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = CarForm()
        img_fs = CarImageFormSet(prefix='images')
        feat_fs = CarFeatureFormSet(prefix='features')

    context = {
        'form': form,
        'image_formset': img_fs,
        'feature_formset': feat_fs,
    }

    return render(request, 'partners/pages/car/cars/create.html', context)

@car_owner_required
def editCar(request, car_id):
    """
    Edit an existing Car. The 'partner' field is immutable;
    other fields, images & features can be added/removed.
    """
    car = get_object_or_404(Car, pk=car_id, partner=request.user)

    if request.method == 'POST':
        form = CarForm(request.POST, request.FILES, instance=car)
        images_fs = CarImageFormSet(
            request.POST, request.FILES,
            instance=car, prefix='images'
        )
        features_fs = CarFeatureFormSet(
            request.POST,
            instance=car, prefix='features'
        )

        if form.is_valid() and images_fs.is_valid() and features_fs.is_valid():
            # partner stays unchanged
            updated_car = form.save()
            images_fs.save()
            features_fs.save()

            messages.success(request, "Car updated successfully.")
            return redirect('carPartner:getCars')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = CarForm(instance=car)
        images_fs = CarImageFormSet(instance=car, prefix='images')
        features_fs = CarFeatureFormSet(instance=car, prefix='features')

    context = {
        'form': form,
        'image_formset': images_fs,
        'feature_formset': features_fs,
        'car': car,
    }

    return render(request, 'partners/pages/car/cars/edit.html', context)

@car_owner_required
def deleteCar(request, car_id):
    """
    Delete a Car belonging to the logged-in partner.
    """
    # Ensure the car exists and belongs to this partner
    car = get_object_or_404(Car, pk=car_id, partner=request.user)

    car_name = car.name
    car.delete()
    messages.success(request, f'Car "{car_name}" was deleted successfully.')

    return redirect('carPartner:getCars')

@car_owner_required
def getBookings(request):
    return render(request, 'partners/pages/car/bookings/index.html')

@car_owner_required
def bookingApprove(request):
    return render(request, 'partners/pages/car/bookings/approve.html')

@car_owner_required
def getPayments(request):
    return render(request, 'partners/pages/car/payments/index.html')