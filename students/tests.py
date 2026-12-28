import datetime
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from students.models import Attendance, Fee, Student, UserProfile
from students.sms_service import normalize_number


def make_student(student_id="T1", parent_phone="03001234567", class_name="5", with_fee=True):
    s = Student.objects.create(
        student_id=student_id, name=f"Student {student_id}", father_name="F", class_name=class_name,
        section="A", phone="0300", parent_phone=parent_phone, address="x",
        date_of_birth=datetime.date(2015, 1, 1),
    )
    if with_fee:
        Fee.objects.create(student=s, amount_due=3200, due_date=datetime.date(2026, 12, 5), status="Unpaid")
    return s


def login_cashier(client, username="gate1"):
    user = User.objects.create_user(username, password="Gate-pass-12345")
    user.groups.add(Group.objects.get_or_create(name="Cashier")[0])
    UserProfile.objects.create(user=user, must_change_password=False)
    client.login(username=username, password="Gate-pass-12345")
    return user


@override_settings(ALLOWED_HOSTS=["testserver"])
class ScanTests(TestCase):
    def setUp(self):
        login_cashier(self.client)
        patcher = mock.patch("students.views.send_sms")
        self.send_sms = patcher.start()
        self.addCleanup(patcher.stop)

    def test_first_scan_marks_attendance_and_sends_one_sms(self):
        make_student()
        r = self.client.get("/students/scan/T1/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["checked_in_today"], 1)
        self.assertEqual(Attendance.objects.count(), 1)
        self.assertEqual(self.send_sms.call_count, 1)

    def test_rescan_does_not_duplicate_attendance_or_sms(self):
        make_student()
        for _ in range(3):
            r = self.client.get("/students/scan/T1/")
            self.assertEqual(r.status_code, 200)
        self.assertEqual(Attendance.objects.count(), 1)
        self.assertEqual(self.send_sms.call_count, 1)

    def test_unpaid_message_mentions_fee_with_correct_spacing(self):
        make_student()
        self.client.get("/students/scan/T1/")
        text = self.send_sms.call_args.args[1]
        self.assertIn("arrived at Al-Haider Educational World. Fee of Rs.3200", text)
        self.assertEqual(text.count("Dear Parent"), 1)

    def test_student_without_fee_row_still_gets_attendance(self):
        make_student(with_fee=False, class_name="8")
        r = self.client.get("/students/scan/T1/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Attendance.objects.count(), 1)
        self.assertEqual(Fee.objects.get().amount_due, 3700)

    def test_unknown_student_is_404_and_marks_nothing(self):
        r = self.client.get("/students/scan/NOPE/")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(Attendance.objects.count(), 0)

    def test_attendance_uses_local_date(self):
        make_student()
        self.client.get("/students/scan/T1/")
        self.assertEqual(Attendance.objects.get().date, timezone.localdate())
        stats = self.client.get("/students/api/stats/").json()
        self.assertEqual(stats, {"total_students": 1, "checked_in_today": 1})


@override_settings(ALLOWED_HOSTS=["testserver"])
class GateAccessTests(TestCase):
    """The gate must not be usable by strangers once the app is on the internet."""

    def test_anonymous_cannot_scan_or_read_stats(self):
        make_student()
        with mock.patch("students.views.send_sms") as send_sms:
            self.assertEqual(self.client.get("/students/scan/T1/").status_code, 401)
            self.assertEqual(self.client.get("/students/api/stats/").status_code, 401)
        send_sms.assert_not_called()
        self.assertEqual(Attendance.objects.count(), 0)

    def test_anonymous_gate_page_redirects_to_login(self):
        r = self.client.get("/students/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/students/login/", r["Location"])

    def test_cashier_can_open_gate_page(self):
        login_cashier(self.client)
        self.assertEqual(self.client.get("/students/").status_code, 200)


@override_settings(ALLOWED_HOSTS=["testserver"])
class AccountTests(TestCase):
    def test_login_page_shows_no_credentials_and_creates_no_default_user(self):
        r = self.client.get("/students/login/")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Password <code>")
        self.assertFalse(User.objects.filter(username="cashier").exists())

    def test_create_cashier_forces_password_change(self):
        with mock.patch("students.management.commands.create_cashier.getpass",
                        side_effect=["Temp-pass-9271", "Temp-pass-9271"]):
            call_command("create_cashier", "anam", stdout=StringIO())
        user = User.objects.get(username="anam")
        self.assertTrue(user.groups.filter(name="Cashier").exists())
        self.assertTrue(user.profile.must_change_password)

        self.client.post("/students/login/", {"username": "anam", "password": "Temp-pass-9271"})
        r = self.client.get("/students/cashier/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("change-password", r["Location"])

    def test_cashier_cannot_open_admin_panel(self):
        user = User.objects.create_user("c1", password="x-Pass-12345")
        user.groups.add(Group.objects.create(name="Cashier"))
        UserProfile.objects.create(user=user, must_change_password=False)
        self.client.login(username="c1", password="x-Pass-12345")
        self.assertEqual(self.client.get("/students/admin-panel/").status_code, 403)

    def test_anonymous_cashier_page_redirects_to_login(self):
        r = self.client.get("/students/cashier/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/students/login/", r["Location"])


class PhoneNumberTests(TestCase):
    def test_normalize_number(self):
        for raw in ["03001234567", "0300-1234567", "+92 300 1234567", "923001234567", "3001234567"]:
            self.assertEqual(normalize_number(raw), "+923001234567", raw)
        self.assertIsNone(normalize_number(""))
        self.assertIsNone(normalize_number(None))
