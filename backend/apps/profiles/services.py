from django.contrib.auth.hashers import make_password

from .models import User, UserPreferences, UserProfile

LOCAL_USERNAME = "local"


def get_local_user():
    """Return the single local user, creating the records on first use."""
    user = User.objects.select_related("profile", "preferences").filter(username=LOCAL_USERNAME).first()
    if user and hasattr(user, "profile") and hasattr(user, "preferences"):
        return user

    # make_password(None) is unusable, so nobody can log in as this user with a password.
    user, _ = User.objects.get_or_create(username=LOCAL_USERNAME, defaults={"password": make_password(None)})
    UserProfile.objects.get_or_create(user=user)
    UserPreferences.objects.get_or_create(user=user)
    return User.objects.select_related("profile", "preferences").get(pk=user.pk)
