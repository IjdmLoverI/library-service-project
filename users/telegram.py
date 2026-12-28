from django.core.cache import cache

from users.models import User

MAX_ATTEMPTS = 5
BLOCK_SECONDS = 15 * 60


class TooManyAttempts(Exception):
    pass


def link_chat(chat_id, email, password):
    """Link the chat to the account and return the user, or None if the email or password is wrong."""
    key = f"telegram-login-{chat_id}"
    cache.add(key, 0, BLOCK_SECONDS)
    if cache.incr(key) > MAX_ATTEMPTS:
        raise TooManyAttempts

    user = User.objects.filter(email=email).first()
    if user is None or not user.check_password(password):
        return None

    user.telegram_chat_id = chat_id
    user.save(update_fields=["telegram_chat_id"])
    cache.delete(key)
    return user
