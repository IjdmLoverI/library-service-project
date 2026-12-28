from django.core.cache import cache
from django.test import TestCase

from users.models import User
from users.telegram import MAX_ATTEMPTS, TooManyAttempts, link_chat


class LinkChatTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("reader@example.com", "right-password")

    def linked_chat(self):
        self.user.refresh_from_db()
        return self.user.telegram_chat_id

    def test_wrong_password_does_not_link_the_chat(self):
        self.assertIsNone(link_chat(1, "reader@example.com", "wrong"))
        self.assertIsNone(self.linked_chat())

    def test_right_password_links_the_chat(self):
        self.assertEqual(link_chat(1, "reader@example.com", "right-password"), self.user)
        self.assertEqual(self.linked_chat(), 1)

    def test_attempts_from_one_chat_are_limited(self):
        for _ in range(MAX_ATTEMPTS):
            link_chat(1, "reader@example.com", "wrong")
        with self.assertRaises(TooManyAttempts):
            link_chat(1, "reader@example.com", "right-password")
        self.assertIsNone(self.linked_chat())
