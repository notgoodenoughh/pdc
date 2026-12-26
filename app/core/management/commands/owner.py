from getpass import getpass

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import LoginWindow


class Command(BaseCommand):
    help = "Создать владельца или сменить пароль и отозвать сеансы"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    def handle(self, reset, **options):
        if User.objects.filter(username="owner").exists() and not reset:
            return
        password = getpass("Новый пароль владельца (от 12 символов): ")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages))
        if password != getpass("Повторите пароль: "):
            raise CommandError("Пароли не совпадают")
        with transaction.atomic():
            user, _ = User.objects.get_or_create(username="owner")
            user.set_password(password)
            user.save()
            Session.objects.all().delete()
            LoginWindow.objects.all().delete()
        self.stdout.write("Пароль установлен.")
