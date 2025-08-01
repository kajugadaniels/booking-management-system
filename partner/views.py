from django.shortcuts import render

def getRegister(request):
    return render(request, 'partners/auth/register.html')

def getLogin(request):
    return render(request, 'partners/auth/login.html')