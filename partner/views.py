from django.shortcuts import render

def getRegister(request):
    return render(request, 'partners/auth/register.html')