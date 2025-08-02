import jwt, datetime
from partner.models import *
from django.conf import settings

def make_partner_token(partner):
    payload = {
        'partner_id': partner.pk,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(seconds=settings.PARTNER_JWT_EXPIRATION),
        'iat': datetime.datetime.utcnow(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm='HS256')

def decode_partner_token(token):
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=['HS256'])
        return Partner.objects.get(pk=data['partner_id'])
    except Exception:
        return None
