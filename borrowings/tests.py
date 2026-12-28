from datetime import date
from unittest.mock import patch

import stripe
from django.urls import reverse
from rest_framework.test import APITestCase

from books.models import Book
from borrowings.models import Borrowing, Payment
from users.models import User


class AccessTests(APITestCase):
    def setUp(self):
        book = Book.objects.create(title="Dune", author="Frank Herbert", cover="HARD", inventory=3, daily_fee="1.50")
        self.owner = User.objects.create_user("owner@example.com", "password")
        self.other = User.objects.create_user("other@example.com", "password")
        today = date.today()
        self.borrowing = Borrowing.objects.create(
            borrower=self.owner, book=book, borrow_date=today, expected_return_date=today
        )
        self.payment = Payment.objects.create(status="PENDING", **self.payment_data(borrowing_id=self.borrowing))

    def payment_data(self, **changes):
        return {
            "type": "PAYMENT",
            "borrowing_id": self.borrowing.id,
            "session_url": "https://example.com/pay",
            "session_id": "cs_test",
            "money_to_pay": "10.00",
            **changes,
        }

    def status_of(self, name, pk=None):
        return self.client.get(reverse(f"borrowings:{name}", args=[pk] if pk else None)).status_code

    def test_only_the_borrower_sees_a_borrowing(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.status_of("borrowing-detail", self.borrowing.id), 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.status_of("borrowing-detail", self.borrowing.id), 200)

    def test_visitors_get_nothing_without_signing_in(self):
        self.assertEqual(self.status_of("borrowing-list"), 401)
        self.assertEqual(self.status_of("payments-list"), 401)
        self.assertEqual(self.status_of("payments-detail", self.payment.id), 401)
        self.assertEqual(self.client.post(reverse("borrowings:payments-create"), self.payment_data()).status_code, 401)

    def test_only_the_borrower_sees_a_payment(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.status_of("payments-detail", self.payment.id), 404)
        self.assertEqual(self.client.get(reverse("borrowings:payments-list")).json(), [])
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.status_of("payments-detail", self.payment.id), 200)
        self.assertEqual(len(self.client.get(reverse("borrowings:payments-list")).json()), 1)

    def test_a_new_payment_is_never_paid(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post(reverse("borrowings:payments-create"), self.payment_data(status="PAID"))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "PENDING")

    def test_a_payment_needs_an_own_borrowing(self):
        self.client.force_authenticate(self.other)
        response = self.client.post(reverse("borrowings:payments-create"), self.payment_data())
        self.assertEqual(response.status_code, 400)

    @patch("stripe.checkout.Session.create")
    def test_checkout_needs_a_sign_in_and_hides_stripe_errors(self, create):
        url = reverse("borrowings:create-checkout-session")
        self.assertEqual(self.client.post(url).status_code, 401)
        create.assert_not_called()

        create.side_effect = stripe.StripeError("Invalid API Key provided: sk_test_123")
        self.client.force_authenticate(self.owner)
        response = self.client.post(url)
        self.assertEqual(response.status_code, 502)
        self.assertNotContains(response, "sk_test_123", status_code=502)
