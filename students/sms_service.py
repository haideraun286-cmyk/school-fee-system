import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()

SMS_LOGIN = os.getenv('SMS_LOGIN')
SMS_PASSWORD = os.getenv('SMS_PASSWORD')
SMS_URL = 'https://api.sms-gate.app/3rdparty/v1/messages'


def normalize_number(phone_number):
    """Turn 0300-1234567, 03001234567, 923001234567, +92 300 1234567 into +923001234567."""
    raw = (phone_number or '').strip()
    if not raw:
        return None
    digits = re.sub(r'\D', '', raw)
    if raw.startswith('+'):
        return '+' + digits
    if digits.startswith('92') and len(digits) == 12:
        return '+' + digits
    if digits.startswith('0'):
        return '+92' + digits[1:]
    return '+92' + digits


def send_sms(phone_number, text):
    """Hand the message to SMSGate. True only if SMSGate accepted it (this does NOT mean the
    phone has already sent it; check the state printed below and the SMSGate app)."""
    number = normalize_number(phone_number)
    if not number:
        print("SMS skipped: no phone number")
        return False
    if not SMS_LOGIN or not SMS_PASSWORD:
        print("SMS skipped: SMS_LOGIN / SMS_PASSWORD missing in .env")
        return False

    try:
        response = requests.post(
            SMS_URL,
            auth=(SMS_LOGIN, SMS_PASSWORD),
            json={'message': text, 'phoneNumbers': [number]},
            timeout=10,
        )
    except requests.RequestException as e:
        print(f"SMS to {number} FAILED (could not reach SMSGate): {e}")
        return False

    if not response.ok:
        print(f"SMS to {number} REJECTED: HTTP {response.status_code} {response.text[:300]}")
        return False

    try:
        state = response.json().get('state')
    except ValueError:
        state = None
    print(f"SMS to {number} accepted by SMSGate, state={state}")
    return True
