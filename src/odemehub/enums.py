"""
The fixed sets of values the gateway speaks in. Each is a ``str`` based
``Enum``, so a member is the very string the gateway sends and compares
equal to it: ``TransactionStatus.SUCCESSFUL == "successful"``.

An answer is read into a member wherever the value is one of the set. A
value the gateway sends that this version does not know yet is kept as the
plain string it arrived as rather than raising, so a newer gateway never
breaks an older client.
"""

from __future__ import annotations

from enum import Enum
from typing import TypeVar

E = TypeVar("E", bound=Enum)


class Currency(str, Enum):
    """The money an amount is in."""

    TRY = "TRY"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"


class Period(str, Enum):
    """How often a subscription renews."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    ANNUALLY = "annually"


class OrderStatus(str, Enum):
    """Where an order stands: open until it is paid, then paid."""

    OPEN = "open"
    PAID = "paid"


class LinkPaymentStatus(str, Enum):
    """
    Where a payment at a link stands: opened as the payer pays, open while
    their bank turns them away, and paid once a payment goes through.
    """

    OPEN = "open"
    PAID = "paid"


class AmountType(str, Enum):
    """
    What a payment link lets the payer pay: the lines the merchant wrote,
    any amount they write themselves, one of the amounts offered, or one of
    those or an amount of their own.
    """

    FIXED = "fixed"
    CUSTOM = "custom"
    PREDEFINED = "predefined"
    PREDEFINED_AND_CUSTOM = "predefined_and_custom"

    def is_chosen_by_payer(self) -> bool:
        """Whether the payer says what they pay, rather than paying the lines the merchant wrote."""
        return self is not AmountType.FIXED


class CurrencyType(str, Enum):
    """Whether a payment link is paid in the one money it is written in, or the payer picks one of those it offers."""

    FIXED = "fixed"
    SELECTABLE = "selectable"


class TaxMode(str, Enum):
    """
    How a payment link whose amount the payer picks reads its tax rate
    against what they pay: split out of it (100 paid is 83.33 and 16.67 tax
    at 20%), or added on top of it (100 written is 120 charged). A link of
    lines keeps the tax inside each line.
    """

    INCLUSIVE = "inclusive"
    EXCLUSIVE = "exclusive"


class SubscriptionStatus(str, Enum):
    """
    Where a subscription stands. A merchant only ever sends ``CANCELLED``,
    to call one off; the rest follow the payments.
    """

    PENDING = "pending"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class TransactionStatus(str, Enum):
    """The state of one attempt at a payment."""

    STARTED = "started"
    REDIRECTED_TO_SECURE_PAGE = "redirected_to_secure_page"
    RETURNED_FROM_SECURE_PAGE = "returned_from_secure_page"
    #: The provider never answered; the attempt needs looking into.
    TIMEOUT = "timeout"
    FAILED = "failed"
    EXPIRED = "expired"
    SUCCESSFUL = "successful"

    def is_finished(self) -> bool:
        """Whether the attempt is over, one way or the other."""
        return self in (TransactionStatus.SUCCESSFUL, TransactionStatus.FAILED, TransactionStatus.EXPIRED)


class POSSaleStatus(str, Enum):
    """
    Where a POS sale stands. ``PENDING`` is queued and ``PROCESSING`` is at
    the device; ``PRINTED`` is a Shopify POS sale whose receipt is out but
    whose order is not yet marked paid. ``COMPLETED`` is done.
    ``UNPRINTED`` took the money but printed no receipt: send the same
    reference again to print it. ``FAILED`` took nothing or stopped
    partway: send it again, or give up on it. ``ABANDONED`` was given up on;
    ``REFUNDED`` was done and then given back.
    """

    PENDING = "pending"
    PROCESSING = "processing"
    PRINTED = "printed"
    COMPLETED = "completed"
    UNPRINTED = "unprinted"
    FAILED = "failed"
    ABANDONED = "abandoned"
    REFUNDED = "refunded"


class POSPaymentType(str, Enum):
    """How a POS sale is paid: in cash, by card, or split into parts of both."""

    CASH = "cash"
    CARD = "card"
    SPLIT = "split"


class WebhookEvent(str, Enum):
    """
    What a webhook says happened. The first part is what it is about —
    order, payment_link, subscription, transaction, pos_sale,
    bank_transaction — and the webhook carries that thing's token; a ``payment_link.*`` word carries
    the payer's payment at the link beside it.
    """

    ORDER_PAID = "order.paid"
    ORDER_PAYMENT_REFUNDED = "order.payment_refunded"
    ORDER_PAYMENT_CANCELLED = "order.payment_cancelled"
    PAYMENT_LINK_PAID = "payment_link.paid"
    PAYMENT_LINK_PAYMENT_REFUNDED = "payment_link.payment_refunded"
    PAYMENT_LINK_PAYMENT_CANCELLED = "payment_link.payment_cancelled"
    SUBSCRIPTION_ACTIVE = "subscription.active"
    SUBSCRIPTION_PAST_DUE = "subscription.past_due"
    SUBSCRIPTION_CANCELLED = "subscription.cancelled"
    SUBSCRIPTION_ENDED = "subscription.ended"
    SUBSCRIPTION_COMPLETED = "subscription.completed"
    SUBSCRIPTION_PAYMENT_REFUNDED = "subscription.payment_refunded"
    SUBSCRIPTION_PAYMENT_CANCELLED = "subscription.payment_cancelled"
    TRANSACTION_SUCCESSFUL = "transaction.successful"
    TRANSACTION_FAILED = "transaction.failed"
    TRANSACTION_EXPIRED = "transaction.expired"
    TRANSACTION_PAYMENT_REFUNDED = "transaction.payment_refunded"
    TRANSACTION_PAYMENT_CANCELLED = "transaction.payment_cancelled"
    POS_SALE_COMPLETED = "pos_sale.completed"
    POS_SALE_FAILED = "pos_sale.failed"
    POS_SALE_ABANDONED = "pos_sale.abandoned"
    BANK_TRANSACTION_RECEIVED = "bank_transaction.received"
    BANK_TRANSACTION_SENT = "bank_transaction.sent"


class PaymentStatus(str, Enum):
    """What became of a payment's money, which can move on long after the attempt is over."""

    UNPAID = "unpaid"
    PAID = "paid"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class SecurityType(str, Enum):
    """How a payment was made: confirmed at the bank, or charged straight to the card."""

    SECURE = "secure"
    REGULAR = "regular"


class RefundType(str, Enum):
    """Which way money went back out of a payment."""

    CANCEL = "cancel"
    REFUND = "refund"


class CardScheme(str, Enum):
    """The network a card belongs to."""

    VISA = "visa"
    MASTERCARD = "mastercard"
    AMERICAN_EXPRESS = "american_express"
    TROY = "troy"
    DISCOVER = "discover"
    DINERS_CLUB = "diners_club"
    JCB = "jcb"
    UNIONPAY = "unionpay"
    MAESTRO = "maestro"


class CardType(str, Enum):
    """Whether a card's money is lent, drawn from an account or loaded beforehand."""

    CREDIT = "credit"
    DEBIT = "debit"
    PREPAID = "prepaid"


def known(kind: type[E], value: str) -> E | str:
    """The member a value stands for, or the value itself when this version does not know it."""
    try:
        return kind(value)
    except ValueError:
        return value
