from getpass import getpass

from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from students.models import UserProfile


class Command(BaseCommand):
    help = (
        "Create a cashier account. The password is typed at a prompt (never stored in code) "
        "and the cashier must change it at first login."
    )

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        username = options["username"]
        if User.objects.filter(username=username).exists():
            raise CommandError(f"User '{username}' already exists.")

        password = getpass("Temporary password: ")
        if password != getpass("Password (again): "):
            raise CommandError("Passwords do not match.")
        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError("; ".join(e.messages))

        user = User.objects.create_user(username=username, password=password)
        group, _ = Group.objects.get_or_create(name="Cashier")
        user.groups.add(group)
        UserProfile.objects.update_or_create(user=user, defaults={"must_change_password": True})
        self.stdout.write(self.style.SUCCESS(
            f"Cashier '{username}' created. They must change the password at first login."
        ))
