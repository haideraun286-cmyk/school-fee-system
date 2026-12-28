import requests
from django.core.management.base import BaseCommand

from students import sms_service


class Command(BaseCommand):
    help = "Send a test SMS through SMSGate and print exactly what the server answers."

    def add_arguments(self, parser):
        parser.add_argument("phone", help="e.g. 03001234567")

    def handle(self, *args, **options):
        number = sms_service.normalize_number(options["phone"])
        self.stdout.write(f"Sending to: {number}")
        self.stdout.write(f"SMS_LOGIN set: {bool(sms_service.SMS_LOGIN)} | SMS_PASSWORD set: {bool(sms_service.SMS_PASSWORD)}")
        try:
            r = requests.post(
                sms_service.SMS_URL,
                auth=(sms_service.SMS_LOGIN, sms_service.SMS_PASSWORD),
                json={"message": "Test message from the school system.", "phoneNumbers": [number]},
                timeout=10,
            )
        except requests.RequestException as e:
            self.stderr.write(f"Could not reach SMSGate: {e}")
            return
        self.stdout.write(f"HTTP {r.status_code}")
        self.stdout.write(r.text)
        if r.ok:
            self.stdout.write("Accepted by the cloud. Now watch the phone app: the message should go "
                              "Pending -> Processed -> Sent. If it stays Pending, the phone is not connected.")
