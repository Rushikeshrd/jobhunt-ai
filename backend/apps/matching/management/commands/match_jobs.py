from django.core.management.base import BaseCommand

from apps.matching.services import refresh_matches
from apps.profiles.models import User


class Command(BaseCommand):
    help = "Recalculate every match. Needed only after changing the matching code."

    def handle(self, *args, **options):
        for user in User.objects.filter(profile__isnull=False, preferences__isnull=False):
            self.stdout.write(f"{user.username}: {refresh_matches(user)} jobs matched")
