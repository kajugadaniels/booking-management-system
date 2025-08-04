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
    if request.method == 'POST':
        form    = CarCreateForm(request.POST, request.FILES, user=request.user)
        imgs_fs = CarImageFormSet(request.POST, request.FILES, prefix='images')
        feats_fs= CarFeatureFormSet(request.POST, prefix='features')
        if form.is_valid() and imgs_fs.is_valid() and feats_fs.is_valid():
            car = form.save()
            imgs_fs.instance = car
            imgs_fs.save()
            feats_fs.instance = car
            feats_fs.save()
            messages.success(request, "Car added successfully.")
            return redirect('carPartner:getCars')
        messages.error(request, "Please fix the errors below.")
    else:
        form     = CarCreateForm(user=request.user)
        imgs_fs  = CarImageFormSet(prefix='images')
        feats_fs = CarFeatureFormSet(prefix='features')

    context = {
        'form': form,
        'img_fs': imgs_fs,
        'feat_fs': feats_fs
    }

    return render(request, 'partners/pages/car/cars/create.html', context)

@car_owner_required
def editCar(request, car_id):
    """
    Edit an existing Car belonging to the logged-in Car Owner, with detailed error reporting.
    """
    car = get_object_or_404(Car, id=car_id, partner=request.user)

    if request.method == 'POST':
        form     = CarUpdateForm(request.POST, request.FILES, instance=car)
        imgs_fs   = CarImageFormSet(request.POST, request.FILES, instance=car, prefix='images')
        feats_fs  = CarFeatureFormSet(request.POST, instance=car, prefix='features')

        if form.is_valid() and imgs_fs.is_valid() and feats_fs.is_valid():
            form.save()
            imgs_fs.save()
            feats_fs.save()
            messages.success(request, "Car updated successfully.")
            return redirect('carPartner:getCars')
        else:
            # Collect detailed errors
            detailed_errors = {
                'form_errors': form.errors,
                'images_errors': imgs_fs.errors,
                'features_errors': feats_fs.errors,
            }
            # Log to console
            import json
            print("❌ editCar validation errors:\n", json.dumps(detailed_errors, default=str, indent=2))
            # Attach to context for template access
            messages.error(request, "Please fix the errors below.")
            context = {
                'form': form,
                'img_fs': imgs_fs,
                'feat_fs': feats_fs,
                'car': car,
                'detailed_errors': detailed_errors,
            }
            return render(request, 'partners/pages/car/cars/edit.html', context)
    else:
        form     = CarUpdateForm(instance=car)
        imgs_fs  = CarImageFormSet(instance=car, prefix='images')
        feats_fs = CarFeatureFormSet(instance=car, prefix='features')

    # Initial GET or successful save redirects above
    context = {
        'form': form,
        'img_fs': imgs_fs,
        'feat_fs': feats_fs,
        'car': car
    }

    return render(request, 'partners/pages/car/cars/edit.html', context)

@car_owner_required
def deleteCar(request):
    pass

@car_owner_required
def getBookings(request):
    return render(request, 'partners/pages/car/bookings/index.html')

@car_owner_required
def bookingApprove(request):
    return render(request, 'partners/pages/car/bookings/approve.html')

@car_owner_required
def getPayments(request):
    return render(request, 'partners/pages/car/payments/index.html')