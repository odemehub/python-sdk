"""
What the gateway answers with, read out of its JSON body. A field the
gateway left out reads as an empty string, or as ``None`` where the answer
may genuinely not carry it. The answers are read defensively: one
unexpected key never hides the outcome of a payment.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, TypeVar

from .enums import (
    AmountType,
    CardScheme,
    CardType,
    Currency,
    CurrencyType,
    LinkPaymentStatus,
    OrderStatus,
    PaymentStatus,
    Period,
    POSPaymentType,
    POSSaleStatus,
    RefundType,
    SecurityType,
    SubscriptionStatus,
    TaxMode,
    TransactionStatus,
    WebhookEvent,
    known,
)

Body = dict[str, Any]
E = TypeVar("E", bound=Enum)


def _object(value: Any) -> Body:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value

    return list(value.values()) if isinstance(value, dict) else []


def _string(value: Any) -> str:
    return "" if value is None else _text(value)


def _optional_string(value: Any) -> str | None:
    return None if value is None else _text(value)


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "1" if value else ""

    return str(value)


def _said(value: Any) -> str | None:
    """A field the gateway left empty reads as nothing rather than as an empty string."""
    if value is None or isinstance(value, (dict, list)):
        return None

    text = _text(value)

    return text if text != "" else None


def _boolean(value: Any) -> bool:
    return bool(value) and value != "0"


def _optional_boolean(value: Any) -> bool | None:
    return None if value is None else _boolean(value)


def _integer(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _optional_integer(value: Any) -> int | None:
    return None if value is None else _integer(value)


def _known(kind: type[E], value: Any) -> E | str:
    """A value of one of the fixed sets: its member, or the plain string for one this version does not know."""
    return known(kind, _string(value))


def _optional_known(kind: type[E], value: Any) -> E | str | None:
    """The same, for a value the gateway may have left unsaid."""
    text = _said(value)

    return None if text is None else known(kind, text)


@dataclass(frozen=True, kw_only=True)
class Result:
    """
    How a request went, as every answer opens: whether it worked and, only
    when it did not, what went wrong, in Turkish.
    """

    successful: bool
    message: str | None

    @classmethod
    def from_body(cls, body: Body) -> Result:
        result = _object(body.get("result"))

        return cls(
            successful=_boolean(result.get("successful")),
            message=_said(result.get("message")),
        )


@dataclass(frozen=True, kw_only=True)
class Pagination:
    """Which page of a longer answer this is, and how many there are."""

    #: The page, from 1.
    page: int
    #: How many records a page holds.
    per_page: int
    #: How many records there are across every page.
    total: int
    #: The last page there is; 1 when there is nothing.
    last_page: int

    def has_more(self) -> bool:
        """Whether another page follows this one."""
        return self.page < self.last_page

    @classmethod
    def from_body(cls, pagination: Body) -> Pagination:
        return cls(
            page=_integer(pagination.get("page")) or 1,
            per_page=_integer(pagination.get("per_page")),
            total=_integer(pagination.get("total")),
            last_page=_integer(pagination.get("last_page")) or 1,
        )


@dataclass(frozen=True, kw_only=True)
class Conversion:
    """
    What reached the card, for a payment the merchant's conversion rules
    charged in another money than it was asked in: 100 USD asked for,
    3450.00 TRY taken from the card. The payment's own amount stays what
    was asked for.
    """

    #: What was taken from the card.
    amount: str
    #: The money it was taken in.
    currency: Currency | str
    #: What a unit of the asked-for money was charged as, with any margin on top.
    rate: str

    @classmethod
    def from_body(cls, conversion: Body) -> Conversion:
        return cls(
            amount=_string(conversion.get("amount")),
            currency=_known(Currency, conversion.get("currency")),
            rate=_string(conversion.get("rate")),
        )


@dataclass(frozen=True, kw_only=True)
class Discount:
    """
    The coupon the payer put on an order, a subscription or a payment at a
    link, on the checkout page: the code they typed and what it took off the
    lines. Coupons are never sent through the gateway; they are only told of.
    """

    #: The code the payer typed.
    code: str
    #: What it took off the lines, in the record's money, with the kurus behind a point.
    amount: str

    @classmethod
    def from_body(cls, discount: Body) -> Discount:
        return cls(
            code=_string(discount.get("code")),
            amount=_string(discount.get("amount")),
        )


@dataclass(frozen=True, kw_only=True)
class MaxInstallments:
    """
    The most instalments the checkout page offers, apart for individual and
    commercial cards: 1 for a single payment only, None for no limit on that
    kind of card.
    """

    #: The most instalments on an individual card; None for no limit.
    individual: int | None
    #: The most instalments on a commercial card; None for no limit.
    commercial: int | None

    @classmethod
    def from_body(cls, max_installments: Body) -> MaxInstallments:
        return cls(
            individual=_optional_integer(max_installments.get("individual")),
            commercial=_optional_integer(max_installments.get("commercial")),
        )


def _max_installments(value: Any) -> MaxInstallments | None:
    """The instalment limit an answer carries, or None where it carries none."""
    return MaxInstallments.from_body(value) if isinstance(value, dict) else None


@dataclass(frozen=True, kw_only=True)
class Address:
    """
    An address as the gateway answers it: only the fields that were said.
    A payment's billing address carries the person fields alone; an order's
    or a subscription's carries the company fields too, when the customer
    buys for one.
    """

    firstname: str | None
    lastname: str | None
    email: str | None
    phone: str | None
    address: str | None
    district: str | None
    province: str | None
    country: str | None
    company_title: str | None
    tax_number: str | None
    tax_office: str | None
    postal_code: str | None = None

    @classmethod
    def from_body(cls, address: Body) -> Address:
        return cls(
            firstname=_said(address.get("firstname")),
            lastname=_said(address.get("lastname")),
            email=_said(address.get("email")),
            phone=_said(address.get("phone")),
            address=_said(address.get("address")),
            district=_said(address.get("district")),
            province=_said(address.get("province")),
            country=_said(address.get("country")),
            company_title=_said(address.get("company_title")),
            tax_number=_said(address.get("tax_number")),
            tax_office=_said(address.get("tax_office")),
            postal_code=_said(address.get("postal_code")),
        )


@dataclass(frozen=True, kw_only=True)
class PaymentCustomer:
    """
    Who a payment was made for, as the payment froze it: the merchant's own
    key for them, if the payment named one, and the billing address as it
    was at the time.
    """

    #: The merchant's own key; None for a payer the merchant never named.
    reference: str | None
    billing_address: Address

    @classmethod
    def from_body(cls, customer: Body) -> PaymentCustomer:
        return cls(
            reference=_said(customer.get("reference")),
            billing_address=Address.from_body(_object(customer.get("billing_address"))),
        )


@dataclass(frozen=True, kw_only=True)
class NamedCustomer:
    """
    Who an order or a subscription is for, as the gateway holds them: the
    merchant's own key for them, where they are billed, and where the goods
    go when somebody said. The key is None for an order opened for somebody
    the team does not keep; the addresses are None until somebody gives them.
    """

    reference: str | None
    billing_address: Address | None
    shipping_address: Address | None

    @classmethod
    def from_body(cls, customer: Body) -> NamedCustomer:
        billing = customer.get("billing_address")
        shipping = customer.get("shipping_address")

        return cls(
            reference=_said(customer.get("reference")),
            billing_address=Address.from_body(billing) if isinstance(billing, dict) else None,
            shipping_address=Address.from_body(shipping) if isinstance(shipping, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class SavedCardCustomer:
    """The customer a kept card belongs to, by the merchant's own key for them, which the card is found by again."""

    reference: str

    @classmethod
    def from_body(cls, customer: Body) -> SavedCardCustomer:
        return cls(reference=_string(customer.get("reference")))


@dataclass(frozen=True, kw_only=True)
class SavedCard:
    """
    A card a customer let the merchant keep, as the gateway shows it: enough
    to draw the card and to name it again, and nothing that could charge it.
    """

    #: The card's token in the gateway, which names it again later.
    token: str
    #: The account the card is kept at; it can only be charged there.
    payment_provider_token: str
    holder_name: str
    #: The network the card belongs to, as far as it is known.
    scheme: CardScheme | str | None
    #: The head of the number: eight digits, or six for a number shorter than sixteen digits.
    first_digits: str
    last_four_digit: str
    expiry_month: str
    expiry_year: str
    #: Whether this is the card the customer pays with unless they say otherwise.
    is_default: bool
    created_at: str | None
    #: Who the card is kept for; listed cards only, the other answers carry it beside the card.
    customer: SavedCardCustomer | None = None

    @classmethod
    def from_body(cls, card: Body) -> SavedCard:
        customer = card.get("customer")

        return cls(
            token=_string(card.get("token")),
            payment_provider_token=_string(card.get("payment_provider_token")),
            holder_name=_string(card.get("holder_name")),
            scheme=_optional_known(CardScheme, card.get("scheme")),
            first_digits=_string(card.get("first_digits")),
            last_four_digit=_string(card.get("last_four_digit")),
            expiry_month=_string(card.get("expiry_month")),
            expiry_year=_string(card.get("expiry_year")),
            is_default=_boolean(card.get("is_default")),
            created_at=_said(card.get("created_at")),
            customer=SavedCardCustomer.from_body(customer) if isinstance(customer, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class TransactionReference:
    """
    A payment named, and nothing more: its token in the gateway, the
    reference it was made under and what became of its money. It is how a paid order points at the payment that paid it, and
    shows whether that money has since gone back.
    """

    #: The payment's token in the gateway, which names it again to ask after or give back.
    token: str
    #: The reference the payment was made under in the calling system.
    reference: str
    #: What became of the money: paid, cancelled, refunded, partially refunded.
    payment_status: PaymentStatus | str | None = None

    @classmethod
    def from_body(cls, transaction: Body) -> TransactionReference:
        return cls(
            token=_string(transaction.get("token")),
            reference=_string(transaction.get("reference")),
            payment_status=_optional_known(PaymentStatus, transaction.get("payment_status")),
        )


@dataclass(frozen=True, kw_only=True)
class PaymentTransaction:
    """
    The payment a payment answer is about, said in full: which one it is,
    where it stands, what became of its money and what it was charged. A
    payment made at an order, a payment link or a subscription names it, so
    a webhook about one of them can be checked against the payment it names.
    """

    #: The payment's token in the gateway, which names it again to ask after or give back.
    token: str
    #: The reference the payment was made under in the calling system.
    reference: str
    #: The attempt's state.
    status: TransactionStatus | str
    #: What became of the money.
    payment_status: PaymentStatus | str
    #: How it was made: confirmed at the bank or charged straight to the card.
    security_type: SecurityType | str
    #: What the card was charged, with the kurus behind a point.
    amount: str
    #: What was being sold, before anything added for instalments.
    base_amount: str
    currency: Currency | str
    installment_number: int
    #: Whether it was made in the test environment.
    is_test: bool
    created_at: str | None
    #: The order the payment was made at, when it was made at one.
    order_token: str | None = None
    #: The payment link the payment was made on, when it was made on one.
    payment_link_token: str | None = None
    #: The payer's payment at the link, beside ``payment_link_token``.
    link_payment_token: str | None = None
    #: The subscription whose renewal the payment paid, when it paid one.
    subscription_token: str | None = None

    def is_successful(self) -> bool:
        """Whether the payment went through."""
        return self.status == TransactionStatus.SUCCESSFUL

    @classmethod
    def from_body(cls, transaction: Body) -> PaymentTransaction:
        return cls(
            token=_string(transaction.get("token")),
            reference=_string(transaction.get("reference")),
            status=_known(TransactionStatus, transaction.get("status")),
            payment_status=_known(PaymentStatus, transaction.get("payment_status")),
            security_type=_known(SecurityType, transaction.get("security_type")),
            amount=_string(transaction.get("amount")),
            base_amount=_string(transaction.get("base_amount")),
            currency=_known(Currency, transaction.get("currency")),
            installment_number=_integer(transaction.get("installment_number")) or 1,
            is_test=_boolean(transaction.get("is_test")),
            created_at=_said(transaction.get("created_at")),
            order_token=_said(_object(transaction.get("order")).get("token")),
            payment_link_token=_said(_object(transaction.get("payment_link")).get("token")),
            link_payment_token=_said(_object(transaction.get("link_payment")).get("token")),
            subscription_token=_said(_object(transaction.get("subscription")).get("token")),
        )


@dataclass(frozen=True, kw_only=True)
class Payment:
    """
    The outcome of a payment, as the gateway reports it — whether it answers
    straight away or is asked after. The two are the same shape, so a
    merchant reads them the same way: how it went, which payment it was, and
    whose.

    A payment that was turned down is an outcome like any other and arrives
    here with ``result.successful`` False; only answers that were never a
    payment outcome are raised.
    """

    result: Result
    #: Which payment it is, where it stands and what it was charged.
    transaction: PaymentTransaction
    #: Who it was made for, as the payment froze them.
    customer: PaymentCustomer | None
    #: What reached the card, for a payment the merchant's conversion rules
    #: charged in another money than it was asked in; None for a payment
    #: charged as it was asked.
    conversion: Conversion | None = None
    #: The card the payment kept, for a payment that asked for one to be
    #: kept. It is None while nothing was kept: because the payment did not
    #: go through, because the provider handed nothing back, because a 3D
    #: payment has not been finished yet, or because the payment never asked.
    saved_card: SavedCard | None = None

    @classmethod
    def from_body(cls, body: Body) -> Payment:
        return cls(**cls._parts(body))

    @staticmethod
    def _parts(body: Body) -> dict[str, Any]:
        """
        The pieces every payment outcome is read out of, so a kind of
        payment that says more can add to them rather than read the body again.
        """
        customer = body.get("customer")
        conversion = body.get("conversion")
        saved_card = body.get("saved_card")

        return {
            "result": Result.from_body(body),
            "transaction": PaymentTransaction.from_body(_object(body.get("transaction"))),
            "customer": PaymentCustomer.from_body(customer) if isinstance(customer, dict) else None,
            "conversion": Conversion.from_body(conversion) if isinstance(conversion, dict) else None,
            "saved_card": SavedCard.from_body(saved_card) if isinstance(saved_card, dict) else None,
        }


@dataclass(frozen=True, kw_only=True)
class SecurePayment(Payment):
    """
    A 3D payment that has been started. A successful answer is not a settled
    payment: the customer still has to be sent to ``redirect_url``, which is
    good for fifteen minutes and opens once.
    """

    #: Where the customer has to be sent. There whenever the payment started.
    redirect_url: str | None = None

    @classmethod
    def from_body(cls, body: Body) -> SecurePayment:
        return cls(
            **cls._parts(body),
            redirect_url=_said(_object(body.get("result")).get("redirect_url")),
        )


@dataclass(frozen=True, kw_only=True)
class RegularPayment(Payment):
    """A payment charged straight to the card. A successful answer is a settled payment."""


@dataclass(frozen=True, kw_only=True)
class Refund:
    """
    What went back out of a payment: which of the two ways it went, and how
    much. A cancellation is always for the whole payment; a refund is for
    what was asked, or everything the payment had left when nothing was.
    """

    #: Which of the two it was.
    type: RefundType | str
    #: How much actually went back, as digits with the kurus behind a point.
    amount: str

    @classmethod
    def from_body(cls, refund: Body) -> Refund:
        return cls(
            type=_known(RefundType, refund.get("type")),
            amount=_string(refund.get("amount")),
        )


@dataclass(frozen=True, kw_only=True)
class GiveBack(Payment):
    """
    What became of money asked back out of a payment: a cancellation or a
    refund. An attempt the provider turned down is an outcome like any other
    and arrives here with ``result.successful`` False.
    """

    #: What went back; None when the gateway answered without it.
    refund: Refund | None = None

    @classmethod
    def from_body(cls, body: Body) -> GiveBack:
        refund = body.get("refund")

        return cls(
            **cls._parts(body),
            refund=Refund.from_body(refund) if isinstance(refund, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class Webhook:
    """
    A word the gateway sent about something of the merchant's: an order
    paid, a link paid, a subscription's state changed, a payment finished,
    money given back, a POS sale done, failed or given up on, money moved on
    a bank account. It goes to the
    addresses the team set for the event under Webhook in the panel, as
    plain JSON signed the way every answer is.

    It is a notification, never the answer. It names the thing by token —
    and the payment beside it when money moved — and nothing else; ask the
    gateway what became of it (``retrieve_orders``, ``retrieve_link_payments``,
    ``retrieve_subscriptions``, ``retrieve_payments``, ``retrieve_pos_sales``,
    ``retrieve_bank_transactions``, by its token) and act on that. A word may arrive more than once; the id
    tells the copies apart.
    """

    #: The word's own token, the same on every delivery of it.
    id: str
    event: WebhookEvent | str
    created_at: str | None
    #: The order, for the ``order.*`` events.
    order_token: str | None
    #: The payment link, for the ``payment_link.*`` events.
    payment_link_token: str | None
    #: The payer's payment at the link, beside it in the ``payment_link.*`` events.
    link_payment_token: str | None
    #: The subscription, for the ``subscription.*`` events.
    subscription_token: str | None
    #: The payment: for the ``transaction.*`` events, and beside the thing wherever money moved at it.
    transaction_token: str | None
    #: The POS sale, for the ``pos_sale.*`` events.
    pos_sale_token: str | None = None
    #: The bank movement, for the ``bank_transaction.*`` events.
    bank_transaction_token: str | None = None

    @classmethod
    def from_body(cls, body: Body) -> Webhook:
        return cls(
            id=_string(body.get("id")),
            event=_known(WebhookEvent, body.get("event")),
            created_at=_said(body.get("created_at")),
            order_token=_said(_object(body.get("order")).get("token")),
            payment_link_token=_said(_object(body.get("payment_link")).get("token")),
            link_payment_token=_said(_object(body.get("link_payment")).get("token")),
            subscription_token=_said(_object(body.get("subscription")).get("token")),
            transaction_token=_said(_object(body.get("transaction")).get("token")),
            pos_sale_token=_said(_object(body.get("pos_sale")).get("token")),
            bank_transaction_token=_said(_object(body.get("bank_transaction")).get("token")),
        )


@dataclass(frozen=True, kw_only=True)
class Transaction:
    """
    One attempt at a payment, as the gateway lists it: enough to tell the
    attempts apart and see where each got to. Where it stands is said twice
    on purpose — the attempt's own state, and what became of the money, which
    can move on to refunded long after the attempt is over. An attempt made
    on the checkout page says which order, link or subscription it was for.
    """

    #: The payment's token in the gateway, which names it again to ask after or give back.
    token: str
    #: The reference the payment was made under in the calling system.
    reference: str
    #: The attempt's state.
    status: TransactionStatus | str
    #: What became of the money.
    payment_status: PaymentStatus | str
    #: How it was made: confirmed at the bank or charged straight to the card.
    security_type: SecurityType | str
    #: What the card was charged, with the kurus behind a point.
    amount: str
    #: What was being sold, before anything added for instalments.
    base_amount: str
    currency: Currency | str
    installment_number: int
    #: Whether it was made in the test environment.
    is_test: bool
    #: What the provider called the refusal, for an attempt that failed.
    error_code: str | None
    #: Why it failed, written for a person.
    error_message: str | None
    created_at: str | None
    #: Who it was made for, as the payment froze them.
    customer: PaymentCustomer | None
    #: What reached the card when it was charged in another money; None when charged as asked.
    conversion: Conversion | None
    #: The token of the order this attempt was at, when it was at one.
    order_token: str | None
    #: The token of the payment link this attempt was at, when it was at one.
    payment_link_token: str | None
    #: The token of the payer's payment at the link, beside ``payment_link_token``.
    link_payment_token: str | None
    #: The token of the subscription this attempt paid a renewal of, when it did.
    subscription_token: str | None
    #: The card the payment kept, when it asked to keep one and went through; None otherwise.
    saved_card: SavedCard | None = None

    def is_successful(self) -> bool:
        """Whether the attempt went through."""
        return self.status == TransactionStatus.SUCCESSFUL

    def is_finished(self) -> bool:
        """
        Whether the attempt is over, one way or the other. An attempt the
        provider never answered (timeout) is not, and needs looking into.
        """
        return isinstance(self.status, TransactionStatus) and self.status.is_finished()

    @classmethod
    def from_body(cls, transaction: Body) -> Transaction:
        customer = transaction.get("customer")
        conversion = transaction.get("conversion")

        return cls(
            token=_string(transaction.get("token")),
            reference=_string(transaction.get("reference")),
            status=_known(TransactionStatus, transaction.get("status")),
            payment_status=_known(PaymentStatus, transaction.get("payment_status")),
            security_type=_known(SecurityType, transaction.get("security_type")),
            amount=_string(transaction.get("amount")),
            base_amount=_string(transaction.get("base_amount")),
            currency=_known(Currency, transaction.get("currency")),
            installment_number=_integer(transaction.get("installment_number")) or 1,
            is_test=_boolean(transaction.get("is_test")),
            error_code=_said(transaction.get("error_code")),
            error_message=_said(transaction.get("error_message")),
            created_at=_said(transaction.get("created_at")),
            customer=PaymentCustomer.from_body(customer) if isinstance(customer, dict) else None,
            conversion=Conversion.from_body(conversion) if isinstance(conversion, dict) else None,
            order_token=_said(_object(transaction.get("order")).get("token")),
            payment_link_token=_said(_object(transaction.get("payment_link")).get("token")),
            link_payment_token=_said(_object(transaction.get("link_payment")).get("token")),
            subscription_token=_said(_object(transaction.get("subscription")).get("token")),
            saved_card=SavedCard.from_body(transaction["saved_card"]) if isinstance(transaction.get("saved_card"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class PaymentList:
    """
    Payments asked after, each with its state, amount, customer and what
    became of its money, the ones the bank turned away included. The answer is always a list, oldest first, and an empty one when
    nothing matched. The days are the ones the gateway used, when the
    records were asked for by the days they were made on: the ones asked
    for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    payments: list[Transaction]
    #: Which page this is. The gateway always sends it; None only when an answer comes without it.
    pagination: Pagination | None = None

    def successful(self) -> list[Transaction]:
        """The payments that went through."""
        return [payment for payment in self.payments if payment.is_successful()]

    @classmethod
    def from_body(cls, body: Body) -> PaymentList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            payments=[Transaction.from_body(_object(entry)) for entry in _list(body.get("payments"))],
            pagination=Pagination.from_body(body["pagination"]) if isinstance(body.get("pagination"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class Installment:
    """One way an amount may be paid off on a card."""

    number: int
    #: What is charged each month, as digits with the kurus behind a point.
    amount: str
    #: What the card is charged in all, the same way.
    total: str

    @classmethod
    def from_body(cls, installment: Body) -> Installment:
        return cls(
            number=_integer(installment.get("number")),
            amount=_string(installment.get("amount")),
            total=_string(installment.get("total")),
        )


@dataclass(frozen=True, kw_only=True)
class Bin:
    """
    What the gateway's provider knows about a card by the head of its
    number, and how an amount may be paid off on it.
    """

    result: Result
    #: The digits the question was asked with.
    bin: str
    #: The institution that issued the card.
    issuer_name: str | None
    issuer_code: str | None
    #: The scheme the card is issued on.
    scheme: CardScheme | str | None
    #: Whether the money is lent, drawn from an account or loaded beforehand.
    type: CardType | str | None
    #: The programme the card is sold under, such as Bonus or Maximum.
    program: str | None
    #: Whether the card belongs to a company rather than to a person.
    is_commercial: bool | None
    #: The ways the amount may be paid off, a single payment first; empty outside the lira.
    installments: list[Installment]

    @classmethod
    def from_body(cls, body: Body) -> Bin:
        card = _object(body.get("card"))

        return cls(
            result=Result.from_body(body),
            bin=_string(card.get("bin")),
            issuer_name=_said(card.get("issuer_name")),
            issuer_code=_said(card.get("issuer_code")),
            scheme=_optional_known(CardScheme, card.get("scheme")),
            type=_optional_known(CardType, card.get("type")),
            program=_said(card.get("program")),
            is_commercial=_optional_boolean(card.get("is_commercial")),
            installments=[Installment.from_body(_object(item)) for item in _list(body.get("installments"))],
        )


@dataclass(frozen=True, kw_only=True)
class Item:
    """One line of what an order, a subscription, a payment link or a payment at one is for, as it was written down."""

    #: The merchant's own key for what is on the line, if it gave one.
    reference: str | None
    name: str
    #: The picture the line is shown with, if any; never said of a payment at a link.
    image: str | None
    quantity: int
    #: The price of one, tax included, as digits with the kurus behind a point.
    unit_amount: str
    #: The tax included in the price, as a percentage.
    tax_rate: str | None

    @classmethod
    def from_body(cls, item: Body) -> Item:
        return cls(
            reference=_said(item.get("reference")),
            name=_string(item.get("name")),
            image=_said(item.get("image")),
            quantity=_integer(item.get("quantity")),
            unit_amount=_string(item.get("unit_amount")),
            tax_rate=_said(item.get("tax_rate")),
        )


@dataclass(frozen=True, kw_only=True)
class ShippingMethod:
    """One way the goods may be sent, as the merchant offered it."""

    #: The merchant's own key for it.
    reference: str
    #: What the payer sees.
    title: str
    #: What it costs, tax included.
    amount: str
    #: The tax inside the amount, as a percentage.
    tax_rate: str

    @classmethod
    def from_body(cls, method: Body) -> ShippingMethod:
        return cls(
            reference=_string(method.get("reference")),
            title=_string(method.get("title")),
            amount=_string(method.get("amount")),
            tax_rate=_string(method.get("tax_rate")),
        )


@dataclass(frozen=True, kw_only=True)
class Order:
    """
    An order as the gateway keeps it: what is being paid for, what it comes
    to, where it stands and — once it is paid — the payment that paid it.
    """

    #: The order's token in the gateway; name it to ask after or change it later.
    token: str
    #: The reference the order is known by in the calling system.
    reference: str
    description: str | None
    #: The account the order was opened with; None when none was named, in
    #: which case it is picked when the customer pays.
    payment_provider_token: str | None
    #: Where the order stands: open until it is paid, then paid.
    status: OrderStatus | str
    #: Whether the checkout page asks the payer where the goods go.
    requires_shipping: bool
    #: Whether the customer stays as sent, shown and not asked on the checkout page.
    locks_customer: bool
    #: Whether the customer is sent an e-mail at their billing address.
    emails_customer: bool
    items: list[Item]
    #: The way the payer picked; None until they have.
    shipping_method: ShippingMethod | None
    #: What the lines come to before tax, less any coupon.
    subtotal: str
    #: What the picked shipping method costs before tax; a coupon never takes anything off it.
    shipping_amount: str
    #: The tax on the lines and the shipping together.
    tax_amount: str
    #: What the order comes to in all, which is what the card is charged.
    amount: str
    currency: Currency | str
    #: The coupon the payer put on it at checkout; None while there is none.
    #: The amounts above already have it taken off.
    discount: Discount | None
    #: Whether it was paid in the test environment; None until it is paid.
    is_test: bool | None
    created_at: str | None
    #: Where the customer pays, while the order is still open; None once it is paid.
    checkout_url: str | None
    #: The payment that paid the order, which names it again for a refund; None while it is open.
    transaction: TransactionReference | None
    #: Who the order is for; None while nobody has said.
    customer: NamedCustomer | None
    #: The most instalments the checkout page offers, for individual and
    #: commercial cards apart; None when no limit was set.
    max_installments: MaxInstallments | None = None

    def is_paid(self) -> bool:
        """Whether the order has been paid."""
        return self.status == OrderStatus.PAID

    @classmethod
    def from_body(cls, order: Body) -> Order:
        shipping_method = order.get("shipping_method")
        discount = order.get("discount")
        transaction = order.get("transaction")
        customer = order.get("customer")

        return cls(
            token=_string(order.get("token")),
            reference=_string(order.get("reference")),
            description=_said(order.get("description")),
            payment_provider_token=_said(order.get("payment_provider_token")),
            status=_known(OrderStatus, order.get("status")),
            requires_shipping=_boolean(order.get("requires_shipping")),
            locks_customer=_boolean(order.get("locks_customer")),
            emails_customer=_boolean(order.get("emails_customer")),
            items=[Item.from_body(_object(item)) for item in _list(order.get("items"))],
            shipping_method=ShippingMethod.from_body(shipping_method) if isinstance(shipping_method, dict) else None,
            subtotal=_string(order.get("subtotal")),
            shipping_amount=_string(order.get("shipping_amount")),
            tax_amount=_string(order.get("tax_amount")),
            amount=_string(order.get("amount")),
            currency=_known(Currency, order.get("currency")),
            discount=Discount.from_body(discount) if isinstance(discount, dict) else None,
            is_test=_optional_boolean(order.get("is_test")),
            created_at=_said(order.get("created_at")),
            checkout_url=_said(order.get("checkout_url")),
            transaction=TransactionReference.from_body(transaction) if isinstance(transaction, dict) else None,
            customer=NamedCustomer.from_body(customer) if isinstance(customer, dict) else None,
            max_installments=_max_installments(order.get("max_installments")),
        )


@dataclass(frozen=True, kw_only=True)
class OrderDetails:
    """
    One order, as the gateway answers when it is opened or changed: the
    order, and beside it who it is for. The customer is also on
    the order itself, the way a listed one carries it.
    """

    result: Result
    order: Order
    #: Who the order is for; None while nobody has said.
    customer: NamedCustomer | None

    @classmethod
    def from_body(cls, body: Body) -> OrderDetails:
        customer = body.get("customer")

        return cls(
            result=Result.from_body(body),
            order=Order.from_body({**_object(body.get("order")), "customer": customer}),
            customer=NamedCustomer.from_body(customer) if isinstance(customer, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class OrderList:
    """
    Orders asked after, each with its customer on ``Order.customer``. The answer is always a list, oldest first, and an empty one when
    nothing matched. The days are the ones the gateway used, when the
    records were asked for by the days they were made on: the ones asked
    for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    orders: list[Order]
    #: Which page this is. The gateway always sends it; None only when an answer comes without it.
    pagination: Pagination | None = None

    @classmethod
    def from_body(cls, body: Body) -> OrderList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            orders=[Order.from_body(_object(entry)) for entry in _list(body.get("orders"))],
            pagination=Pagination.from_body(body["pagination"]) if isinstance(body.get("pagination"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class PaymentLink:
    """
    A payment link as it stands: what it sells — its lines and what they
    come to now, or what the payer may pick and the tax on it — in which
    money, whether it takes payments and until when, and the address it is
    paid at. Who paid it, and what, is asked after with
    ``retrieve_link_payments()``.
    """

    #: The link's token in the gateway; name it to ask after or change it later.
    token: str
    #: The reference the link is known by: the merchant's, or one the gateway made up.
    reference: str
    description: str | None
    #: The account the link is paid through; None when none was named.
    payment_provider_token: str | None
    #: What the payer pays: the lines, or an amount they pick.
    amount_type: AmountType | str
    #: The name of the one line a payer-picked amount is paid as; None for a link of lines.
    item_name: str | None
    #: The amounts the payer may pick from; None where none are offered.
    predefined_amounts: list[str] | None
    #: The tax on a payer-picked amount, as a percentage; None when it carries none.
    tax_rate: str | None
    #: Whether ``tax_rate`` is inside the amount paid or added on top of it.
    tax_mode: TaxMode | str
    #: The lines of a link of lines; empty where the payer picks the amount.
    items: list[Item]
    #: What the lines come to before tax; None where the payer picks the amount.
    subtotal: str | None
    #: The tax on the lines; None where the payer picks the amount.
    tax_amount: str | None
    #: What the link comes to in all, which is what each payment charges;
    #: None where the payer picks the amount.
    amount: str | None
    currency: Currency | str
    #: Whether the payer may pick the money.
    currency_type: CurrencyType | str
    #: The money the payer may pick from, ``currency`` among them; None when
    #: the link is paid in ``currency`` alone.
    currencies: list[Currency | str] | None
    #: Whether the payer is sent an e-mail, at the address they give on the
    #: checkout page, once their payment goes through.
    emails_customer: bool
    #: Whether the link takes payments right now: switched on and not past its last day.
    is_active: bool
    #: Whether its payments are taken in the test environment now.
    is_test: bool
    #: The last moment it may be paid, as an ISO 8601 time in UTC; None for one that never runs out.
    expires_at: str | None
    #: The link itself, where the customer pays; None while it cannot be paid.
    checkout_url: str | None
    created_at: str | None

    #: The latest attempts made on the link, at most fifty, newest first, the
    #: refused ones included; listed links only.
    transactions: list[Transaction] = field(default_factory=list)
    #: How many attempts have been made on the link in all, however many are
    #: listed; None but on a listed link.
    transactions_count: int | None = None
    #: The most instalments the checkout page offers, for individual and
    #: commercial cards apart; None when no limit was set.
    max_installments: MaxInstallments | None = None

    def successful(self) -> list[Transaction]:
        """The listed attempts that went through."""
        return [transaction for transaction in self.transactions if transaction.is_successful()]

    @classmethod
    def from_body(cls, link: Body) -> PaymentLink:
        return cls(
            token=_string(link.get("token")),
            reference=_string(link.get("reference")),
            description=_said(link.get("description")),
            payment_provider_token=_said(link.get("payment_provider_token")),
            amount_type=_known(AmountType, link.get("amount_type")),
            item_name=_said(link.get("item_name")),
            predefined_amounts=None if link.get("predefined_amounts") is None else [_string(amount) for amount in _list(link.get("predefined_amounts"))],
            tax_rate=_said(link.get("tax_rate")),
            tax_mode=_known(TaxMode, link.get("tax_mode")),
            items=[Item.from_body(_object(item)) for item in _list(link.get("items"))],
            subtotal=_optional_string(link.get("subtotal")),
            tax_amount=_optional_string(link.get("tax_amount")),
            amount=_optional_string(link.get("amount")),
            currency=_known(Currency, link.get("currency")),
            currency_type=_known(CurrencyType, link.get("currency_type")),
            currencies=None if link.get("currencies") is None else [_known(Currency, currency) for currency in _list(link.get("currencies"))],
            emails_customer=_boolean(link.get("emails_customer")),
            is_active=_boolean(link.get("is_active")),
            is_test=_boolean(link.get("is_test")),
            expires_at=_said(link.get("expires_at")),
            checkout_url=_said(link.get("checkout_url")),
            created_at=_said(link.get("created_at")),
            transactions=[Transaction.from_body(_object(transaction)) for transaction in _list(link.get("transactions"))],
            transactions_count=_optional_integer(link.get("transactions_count")),
            max_installments=_max_installments(link.get("max_installments")),
        )


@dataclass(frozen=True, kw_only=True)
class PaymentLinkDetails:
    """
    The answer to opening or changing a payment link: the link as it now
    stands. Its payments are on the link when it is asked after with
    ``retrieve_payment_links()``.
    """

    result: Result
    payment_link: PaymentLink

    @classmethod
    def from_body(cls, body: Body) -> PaymentLinkDetails:
        return cls(
            result=Result.from_body(body),
            payment_link=PaymentLink.from_body(_object(body.get("payment_link"))),
        )


@dataclass(frozen=True, kw_only=True)
class PaymentLinkList:
    """
    Payment links asked after, each with how many payments were made on it
    and the latest fifty of them. The answer is always a list, oldest first, and an empty one when
    nothing matched. The days are the ones the gateway used, when the
    records were asked for by the days they were made on: the ones asked
    for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    payment_links: list[PaymentLink]
    #: Which page this is. The gateway always sends it; None only when an answer comes without it.
    pagination: Pagination | None = None

    @classmethod
    def from_body(cls, body: Body) -> PaymentLinkList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            payment_links=[PaymentLink.from_body(_object(entry)) for entry in _list(body.get("payment_links"))],
            pagination=Pagination.from_body(body["pagination"]) if isinstance(body.get("pagination"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class PaymentLinkReference:
    """A payment link named, and nothing more: its token in the gateway and the reference it is known by."""

    #: The link's token in the gateway.
    token: str
    #: The reference the link is known by: the merchant's, or one the gateway made up.
    reference: str

    @classmethod
    def from_body(cls, link: Body) -> PaymentLinkReference:
        return cls(
            token=_string(link.get("token")),
            reference=_string(link.get("reference")),
        )


@dataclass(frozen=True, kw_only=True)
class LinkPaymentCustomer:
    """
    Who paid at a link, as they billed themselves on the checkout page. A
    link has no customer of its own, so there is no reference: the payer is
    nobody the team keeps, and the gateway answers with the billing address
    alone.
    """

    billing_address: Address

    @classmethod
    def from_body(cls, customer: Body) -> LinkPaymentCustomer:
        return cls(billing_address=Address.from_body(_object(customer.get("billing_address"))))


@dataclass(frozen=True, kw_only=True)
class LinkPayment:
    """
    A payment at a payment link, opened by the payer as they pay there: what
    was paid and the tax in it, where it stands, the link it was made at,
    the payer as they billed themselves and — once it is paid — the attempt
    that paid it, which is what is given back out of or asked after.
    """

    #: The payment's token in the gateway; name it to ask after it later.
    token: str
    #: The reference the gateway gave it: ``LINKPAY{n}``.
    reference: str
    #: The link it was made at.
    payment_link: PaymentLinkReference
    #: The account it was paid through; None while none has been picked.
    payment_provider_token: str | None
    #: Where it stands: open until a payment goes through, then paid.
    status: LinkPaymentStatus | str
    #: What was paid for: the link's lines, or the one line of the amount the payer picked.
    items: list[Item]
    #: What the lines come to before tax, less any coupon.
    subtotal: str
    #: The tax on the lines.
    tax_amount: str
    #: What it comes to in all, which is what the card is charged.
    amount: str
    #: The coupon the payer put on it at checkout; None while there is none.
    #: The amounts above already have it taken off.
    discount: Discount | None
    #: The money it was paid in: the link's, or the one the payer picked.
    currency: Currency | str
    #: Who paid, as they billed themselves; None while they have not said.
    customer: LinkPaymentCustomer | None
    #: Whether it was made in the test environment.
    is_test: bool
    created_at: str | None
    #: The payment that paid it, which names it again for a refund; None while it is open.
    transaction: TransactionReference | None

    def is_paid(self) -> bool:
        """Whether a payment went through at it."""
        return self.status == LinkPaymentStatus.PAID

    @classmethod
    def from_body(cls, link_payment: Body) -> LinkPayment:
        discount = link_payment.get("discount")
        customer = link_payment.get("customer")
        transaction = link_payment.get("transaction")

        return cls(
            token=_string(link_payment.get("token")),
            reference=_string(link_payment.get("reference")),
            payment_link=PaymentLinkReference.from_body(_object(link_payment.get("payment_link"))),
            payment_provider_token=_said(link_payment.get("payment_provider_token")),
            status=_known(LinkPaymentStatus, link_payment.get("status")),
            items=[Item.from_body(_object(item)) for item in _list(link_payment.get("items"))],
            subtotal=_string(link_payment.get("subtotal")),
            tax_amount=_string(link_payment.get("tax_amount")),
            amount=_string(link_payment.get("amount")),
            discount=Discount.from_body(discount) if isinstance(discount, dict) else None,
            currency=_known(Currency, link_payment.get("currency")),
            customer=LinkPaymentCustomer.from_body(customer) if isinstance(customer, dict) else None,
            is_test=_boolean(link_payment.get("is_test")),
            created_at=_said(link_payment.get("created_at")),
            transaction=TransactionReference.from_body(transaction) if isinstance(transaction, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class LinkPaymentList:
    """
    Payments at the team's links asked after. The answer is always a list,
    oldest first, and an empty one when nothing matched. The days are the
    ones the gateway used, when the records were asked for by the days they
    were made on: the ones asked for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    link_payments: list[LinkPayment]
    #: Which page this is. The gateway always sends it; None only when an answer comes without it.
    pagination: Pagination | None = None

    def paid(self) -> list[LinkPayment]:
        """The payments that went through."""
        return [link_payment for link_payment in self.link_payments if link_payment.is_paid()]

    @classmethod
    def from_body(cls, body: Body) -> LinkPaymentList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            link_payments=[LinkPayment.from_body(_object(entry)) for entry in _list(body.get("link_payments"))],
            pagination=Pagination.from_body(body["pagination"]) if isinstance(body.get("pagination"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class Renewal:
    """The stretch of a subscription it is on: what it costs and whether it has been paid for."""

    #: The renewal's token in the gateway.
    token: str
    #: What the renewal costs, with the kurus behind a point.
    amount: str
    currency: Currency | str
    #: When the stretch began, once it has been paid for.
    starts_at: str | None
    #: When the stretch runs out, which is when the next is charged.
    ends_at: str | None
    #: When it was paid for, if it has been.
    paid_at: str | None

    def is_paid(self) -> bool:
        """Whether the renewal has been paid for."""
        return self.paid_at is not None

    @classmethod
    def from_body(cls, renewal: Body) -> Renewal:
        return cls(
            token=_string(renewal.get("token")),
            amount=_string(renewal.get("amount")),
            currency=_known(Currency, renewal.get("currency")),
            starts_at=_said(renewal.get("starts_at")),
            ends_at=_said(renewal.get("ends_at")),
            paid_at=_said(renewal.get("paid_at")),
        )


@dataclass(frozen=True, kw_only=True)
class Subscription:
    """
    A subscription as it stands: what it is written as, how often it renews,
    where it stands, the renewal it is on, when the next one falls due, and
    the address a renewal still owed is paid at.
    """

    #: The subscription's token in the gateway; name it to ask after, change or cancel it.
    token: str
    #: The reference the subscription is known by in the calling system.
    reference: str
    description: str | None
    #: The account it was opened with; None when none was named.
    payment_provider_token: str | None
    #: Where it stands.
    status: SubscriptionStatus | str
    #: Whether the checkout page asks the payer where the goods go.
    requires_shipping: bool
    #: Whether the customer stays as sent, shown and not asked on the checkout page.
    locks_customer: bool
    #: Whether the customer is sent an e-mail at their billing address.
    emails_customer: bool
    #: How often a renewal comes round.
    period: Period | str
    #: How many renewals are paid in all; None for one that runs until it is called off.
    renewal_limit: int | None
    #: How many renewals have been paid so far.
    renewals_paid: int
    items: list[Item]
    #: The way the payer picked; None until they have.
    shipping_method: ShippingMethod | None
    subtotal: str
    shipping_amount: str
    tax_amount: str
    #: What a renewal comes to in all, as the lines are priced today.
    amount: str
    currency: Currency | str
    #: The coupon the payer put on the first payment, the only one that
    #: takes a coupon; None while there is none. The amounts above are
    #: without it: what the first payment was charged is its renewal's amount.
    discount: Discount | None
    #: Whether it is paid for in the test environment; None until the first payment.
    is_test: bool | None
    #: The renewal it is on: the latest one.
    renewal: Renewal
    #: When the kept card is next charged; None for one that is called off or not paid yet.
    next_payment_at: str | None
    #: When it was called off, if it has been.
    cancelled_at: str | None
    created_at: str | None
    #: Where the customer pays the renewal it is on, while that is still owed.
    checkout_url: str | None
    #: Who the subscription is for.
    customer: NamedCustomer | None
    #: The most instalments the checkout page offers, for individual and
    #: commercial cards apart; None when no limit was set.
    max_installments: MaxInstallments | None = None

    def is_active(self) -> bool:
        """
        Whether the subscription is being paid for: a customer who has been
        through the checkout and whose card has not since been turned away.
        """
        return self.status == SubscriptionStatus.ACTIVE

    def is_pending(self) -> bool:
        """Whether the first renewal has yet to be paid for."""
        return self.status == SubscriptionStatus.PENDING

    def is_past_due(self) -> bool:
        """
        Whether a renewal has been left unpaid: the card was tried and turned
        away every time, and the customer has been asked to pay it themselves
        at ``checkout_url``.
        """
        return self.status == SubscriptionStatus.PAST_DUE

    def is_cancelled(self) -> bool:
        """
        Whether it is over after being called off. A subscription that has
        been called off but is still serving days that were paid for is not
        over yet — read ``cancelled_at`` for that.
        """
        return self.status == SubscriptionStatus.CANCELLED

    def is_completed(self) -> bool:
        """Whether every renewal it was opened for has been paid and served."""
        return self.status == SubscriptionStatus.COMPLETED

    @classmethod
    def from_body(cls, subscription: Body) -> Subscription:
        shipping_method = subscription.get("shipping_method")
        discount = subscription.get("discount")
        customer = subscription.get("customer")

        return cls(
            token=_string(subscription.get("token")),
            reference=_string(subscription.get("reference")),
            description=_said(subscription.get("description")),
            payment_provider_token=_said(subscription.get("payment_provider_token")),
            status=_known(SubscriptionStatus, subscription.get("status")),
            requires_shipping=_boolean(subscription.get("requires_shipping")),
            locks_customer=_boolean(subscription.get("locks_customer")),
            emails_customer=_boolean(subscription.get("emails_customer")),
            period=_known(Period, subscription.get("period")),
            renewal_limit=_optional_integer(subscription.get("renewal_limit")),
            renewals_paid=_integer(subscription.get("renewals_paid")),
            items=[Item.from_body(_object(item)) for item in _list(subscription.get("items"))],
            shipping_method=ShippingMethod.from_body(shipping_method) if isinstance(shipping_method, dict) else None,
            subtotal=_string(subscription.get("subtotal")),
            shipping_amount=_string(subscription.get("shipping_amount")),
            tax_amount=_string(subscription.get("tax_amount")),
            amount=_string(subscription.get("amount")),
            currency=_known(Currency, subscription.get("currency")),
            discount=Discount.from_body(discount) if isinstance(discount, dict) else None,
            is_test=_optional_boolean(subscription.get("is_test")),
            renewal=Renewal.from_body(_object(subscription.get("renewal"))),
            next_payment_at=_said(subscription.get("next_payment_at")),
            cancelled_at=_said(subscription.get("cancelled_at")),
            created_at=_said(subscription.get("created_at")),
            checkout_url=_said(subscription.get("checkout_url")),
            customer=NamedCustomer.from_body(customer) if isinstance(customer, dict) else None,
            max_installments=_max_installments(subscription.get("max_installments")),
        )


@dataclass(frozen=True, kw_only=True)
class SubscriptionDetails:
    """
    One subscription, as the gateway answers when it is opened or changed:
    the subscription, and beside it who it is for. The customer is also on
    the subscription itself, the way a listed one carries it.
    """

    result: Result
    subscription: Subscription
    #: Who the subscription is for.
    customer: NamedCustomer | None

    @classmethod
    def from_body(cls, body: Body) -> SubscriptionDetails:
        customer = body.get("customer")

        return cls(
            result=Result.from_body(body),
            subscription=Subscription.from_body({**_object(body.get("subscription")), "customer": customer}),
            customer=NamedCustomer.from_body(customer) if isinstance(customer, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class SubscriptionList:
    """
    Subscriptions asked after, each with its customer on
    ``Subscription.customer``. The answer is always a list, oldest first, and an empty one when
    nothing matched. The days are the ones the gateway used, when the
    records were asked for by the days they were made on: the ones asked
    for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    subscriptions: list[Subscription]
    #: Which page this is. The gateway always sends it; None only when an answer comes without it.
    pagination: Pagination | None = None

    @classmethod
    def from_body(cls, body: Body) -> SubscriptionList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            subscriptions=[Subscription.from_body(_object(entry)) for entry in _list(body.get("subscriptions"))],
            pagination=Pagination.from_body(body["pagination"]) if isinstance(body.get("pagination"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class SavedCardDetails:
    """A kept card, as the gateway answers when it is kept or made the default."""

    result: Result
    #: The card as it now stands, or None when the provider would not keep it.
    saved_card: SavedCard | None
    #: The customer the card belongs to.
    customer: SavedCardCustomer

    @classmethod
    def from_body(cls, body: Body) -> SavedCardDetails:
        saved_card = body.get("saved_card")

        return cls(
            result=Result.from_body(body),
            saved_card=SavedCard.from_body(saved_card) if isinstance(saved_card, dict) else None,
            customer=SavedCardCustomer.from_body(_object(body.get("customer"))),
        )


@dataclass(frozen=True, kw_only=True)
class SavedCardList:
    """
    Kept cards asked after, each with the customer it is kept for. A
    customer's cards come with the one they pay with by default first. The answer is always a list, oldest first, and an empty one when
    nothing matched. The days are the ones the gateway used, when the
    records were asked for by the days they were made on: the ones asked
    for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    saved_cards: list[SavedCard]
    #: Which page this is. The gateway always sends it; None only when an answer comes without it.
    pagination: Pagination | None = None

    def default(self) -> SavedCard | None:
        """The card the customer pays with unless they say otherwise, when the cards were asked for by the customer's reference."""
        return next((card for card in self.saved_cards if card.is_default), None)

    @classmethod
    def from_body(cls, body: Body) -> SavedCardList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            saved_cards=[SavedCard.from_body(_object(entry)) for entry in _list(body.get("saved_cards"))],
            pagination=Pagination.from_body(body["pagination"]) if isinstance(body.get("pagination"), dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class DeletedSavedCard:
    """
    A kept card let go of, or not: a provider that would not let it go
    leaves it kept, and the result says why.
    """

    result: Result
    #: The token the card had.
    saved_card_token: str
    #: The customer the card belonged to.
    customer: SavedCardCustomer

    @classmethod
    def from_body(cls, body: Body) -> DeletedSavedCard:
        return cls(
            result=Result.from_body(body),
            saved_card_token=_string(_object(body.get("saved_card")).get("token")),
            customer=SavedCardCustomer.from_body(_object(body.get("customer"))),
        )


@dataclass(frozen=True, kw_only=True)
class BankField:
    """One credential a bank asks for before its accounts may be read."""

    #: The key it is sent under in ``settings``.
    key: str
    required: bool
    #: What the bank calls it.
    label: str

    @classmethod
    def from_body(cls, bank_field: Body) -> BankField:
        return cls(
            key=_string(bank_field.get("key")),
            required=_boolean(bank_field.get("required")),
            label=_string(bank_field.get("label")),
        )


@dataclass(frozen=True, kw_only=True)
class Bank:
    """A bank whose accounts may be added, and the credentials it asks for."""

    #: The bank's id, which ``CreateBankAccount.provider`` names it by.
    id: str
    title: str
    fields: list[BankField]

    @classmethod
    def from_body(cls, bank: Body) -> Bank:
        return cls(
            id=_string(bank.get("id")),
            title=_string(bank.get("title")),
            fields=[BankField.from_body(_object(entry)) for entry in _list(bank.get("fields"))],
        )


@dataclass(frozen=True, kw_only=True)
class BankList:
    """The banks whose accounts may be added."""

    result: Result
    banks: list[Bank]

    @classmethod
    def from_body(cls, body: Body) -> BankList:
        return cls(
            result=Result.from_body(body),
            banks=[Bank.from_body(_object(entry)) for entry in _list(body.get("banks"))],
        )


@dataclass(frozen=True, kw_only=True)
class BankAccount:
    """
    A bank account whose movements the gateway reads, as it shows it: never
    with the credentials it is read with.
    """

    #: The account's token in the gateway, which its movements are asked for by.
    token: str
    #: The bank's id, as ``retrieve_banks()`` lists it.
    provider: str
    name: str
    iban: str
    #: When the gateway last read the account from the bank, as an ISO 8601
    #: time in UTC; None until it has.
    synced_at: str | None
    #: Why the last reading failed, in the bank's words; None when it did not.
    last_error: str | None
    created_at: str | None

    @classmethod
    def from_body(cls, bank_account: Body) -> BankAccount:
        return cls(
            token=_string(bank_account.get("token")),
            provider=_string(bank_account.get("provider")),
            name=_string(bank_account.get("name")),
            iban=_string(bank_account.get("iban")),
            synced_at=_said(bank_account.get("synced_at")),
            last_error=_said(bank_account.get("last_error")),
            created_at=_said(bank_account.get("created_at")),
        )


@dataclass(frozen=True, kw_only=True)
class BankAccountDetails:
    """
    A bank account, as the gateway answers when it is added or changed. A
    bank that turns the credentials down is an outcome like any other: it
    arrives here with ``result.successful`` False, the bank's words in
    ``result.message``, and nothing added or changed.
    """

    result: Result
    #: The account as it now stands, or None when the bank turned the credentials down.
    bank_account: BankAccount | None

    @classmethod
    def from_body(cls, body: Body) -> BankAccountDetails:
        bank_account = body.get("bank_account")

        return cls(
            result=Result.from_body(body),
            bank_account=BankAccount.from_body(bank_account) if isinstance(bank_account, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class BankAccountList:
    """Bank accounts asked after. The answer is always a list, oldest first, and an empty one when nothing matched."""

    result: Result
    bank_accounts: list[BankAccount]

    @classmethod
    def from_body(cls, body: Body) -> BankAccountList:
        return cls(
            result=Result.from_body(body),
            bank_accounts=[BankAccount.from_body(_object(entry)) for entry in _list(body.get("bank_accounts"))],
        )


@dataclass(frozen=True, kw_only=True)
class DeletedBankAccount:
    """A bank account removed, with every movement read off it."""

    result: Result
    #: The token the account had.
    bank_account_token: str

    @classmethod
    def from_body(cls, body: Body) -> DeletedBankAccount:
        return cls(
            result=Result.from_body(body),
            bank_account_token=_string(_object(body.get("bank_account")).get("token")),
        )


@dataclass(frozen=True, kw_only=True)
class BankTransaction:
    """
    A movement on a bank account, as the bank booked it. The amount is
    signed: money coming in is above zero, money going out below it.
    """

    #: The movement's token in the gateway.
    token: str
    #: The account it was booked on.
    bank_account_token: str
    #: When the bank booked it, as an ISO 8601 time in UTC.
    booked_at: str
    #: The day it counts from at the bank, as ``YYYY-MM-DD``, when the bank says.
    value_date: str | None
    #: Signed, with the kurus behind a point: '22164.96' in, '-40.00' out.
    amount: str
    currency: Currency | str
    #: What the account held after it, the same way, when the bank says.
    balance_after: str | None
    #: The bank's own description of it.
    description: str | None
    #: What the sender wrote with it.
    sender_description: str | None
    #: The other side's IBAN, when the bank says.
    counterparty_iban: str | None
    #: The other side's tax or identity number, when the bank says.
    counterparty_tax_number: str | None

    @classmethod
    def from_body(cls, bank_transaction: Body) -> BankTransaction:
        return cls(
            token=_string(bank_transaction.get("token")),
            bank_account_token=_string(bank_transaction.get("bank_account_token")),
            booked_at=_string(bank_transaction.get("booked_at")),
            value_date=_said(bank_transaction.get("value_date")),
            amount=_string(bank_transaction.get("amount")),
            currency=_known(Currency, bank_transaction.get("currency")),
            balance_after=_said(bank_transaction.get("balance_after")),
            description=_said(bank_transaction.get("description")),
            sender_description=_said(bank_transaction.get("sender_description")),
            counterparty_iban=_said(bank_transaction.get("counterparty_iban")),
            counterparty_tax_number=_said(bank_transaction.get("counterparty_tax_number")),
        )


@dataclass(frozen=True, kw_only=True)
class BankTransactionList:
    """
    Movements asked after, a page at a time, oldest first by when the bank
    booked them, and an empty page when nothing matched. The days are the
    ones the gateway used: the ones asked for, or the last seven when none
    were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    #: Which page this is; ask for ``page + 1`` while ``has_more()``.
    pagination: Pagination
    bank_transactions: list[BankTransaction]

    @classmethod
    def from_body(cls, body: Body) -> BankTransactionList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            pagination=Pagination.from_body(_object(body.get("pagination"))),
            bank_transactions=[BankTransaction.from_body(_object(entry)) for entry in _list(body.get("bank_transactions"))],
        )


@dataclass(frozen=True, kw_only=True)
class ShopifyOrder:
    """The Shopify order a Shopify POS sale was rung up for."""

    #: Shopify's own id for the order.
    id: str
    #: The order's name as Shopify shows it, e.g. ``#1001``.
    name: str

    @classmethod
    def from_body(cls, shopify_order: Body) -> ShopifyOrder:
        return cls(
            id=_string(shopify_order.get("id")),
            name=_string(shopify_order.get("name")),
        )


@dataclass(frozen=True, kw_only=True)
class POSSaleDevice:
    """The POS device a sale went to."""

    #: The device's token in the gateway, which ``CreatePOSSale.pos_device_token`` names it by.
    token: str
    #: What the device is called in the panel, e.g. Kasa 1.
    name: str

    @classmethod
    def from_body(cls, pos_device: Body) -> POSSaleDevice:
        return cls(
            token=_string(pos_device.get("token")),
            name=_string(pos_device.get("name")),
        )


@dataclass(frozen=True, kw_only=True)
class POSSalePayment:
    """One part of what a POS sale was paid with: in cash, or one card."""

    type: POSPaymentType | str
    #: With the kurus behind a point: '250.00'.
    amount: str
    #: The bank's authorization code for a card part; None for cash or until it is paid.
    authorization_code: str | None
    #: When it was paid, as an ISO 8601 time in UTC; None until it is.
    paid_at: str | None
    #: When a card part was given back, as an ISO 8601 time in UTC; None when it was not.
    cancelled_at: str | None
    #: The card's scheme for a card part, once it is paid; None when the device does not say.
    scheme: CardScheme | str | None = None
    #: The card's last four digits, the same way.
    last_four_digit: str | None = None

    @classmethod
    def from_body(cls, payment: Body) -> POSSalePayment:
        return cls(
            type=_known(POSPaymentType, payment.get("type")),
            amount=_string(payment.get("amount")),
            authorization_code=_said(payment.get("authorization_code")),
            paid_at=_said(payment.get("paid_at")),
            cancelled_at=_said(payment.get("cancelled_at")),
            scheme=_optional_known(CardScheme, payment.get("scheme")),
            last_four_digit=_said(payment.get("last_four_digit")),
        )


@dataclass(frozen=True, kw_only=True)
class POSSaleItem:
    """One line of a POS sale, as the receipt was printed with it."""

    #: The name as the receipt carries it, cut to 40 characters.
    name: str
    quantity: int
    #: The price of one, tax included, with the kurus behind a point.
    unit_amount: str
    #: The tax inside the price, as a percentage: 0, 1, 10 or 20.
    tax_rate: int
    #: What was taken off the whole line; None when nothing was.
    discount_amount: str | None

    @classmethod
    def from_body(cls, item: Body) -> POSSaleItem:
        return cls(
            name=_string(item.get("name")),
            quantity=_integer(item.get("quantity")),
            unit_amount=_string(item.get("unit_amount")),
            tax_rate=_integer(item.get("tax_rate")),
            discount_amount=_said(item.get("discount_amount")),
        )


@dataclass(frozen=True, kw_only=True)
class POSSale:
    """
    A sale rung up on one of the team's POS devices, whether the merchant
    sent it through the gateway or it came from Shopify POS: where it
    stands, what was sold, how it was paid and the receipt the device
    printed.
    """

    #: The sale's token in the gateway, which it is asked after and given up on by.
    token: str
    #: The merchant's own reference for it; None for a Shopify POS sale.
    reference: str | None
    #: The Shopify order it was rung up for; None for a sale sent through the gateway.
    shopify_order: ShopifyOrder | None
    status: POSSaleStatus | str
    #: What the lines come to, their discounts taken off, with the kurus behind a point.
    amount: str
    currency: Currency | str
    payment_type: POSPaymentType | str
    #: The parts it was paid with.
    payments: list[POSSalePayment]
    items: list[POSSaleItem]
    #: The device it went to.
    pos_device: POSSaleDevice
    #: The receipt's number, once the device printed it.
    receipt_no: str | None
    #: The bank's authorization code for a sale paid by card.
    authorization_code: str | None
    #: What the device called its refusal, e.g. ERR_NO_PAPER, for a sale that stopped.
    error_code: str | None
    #: Why it stopped, written for a person.
    error_message: str | None
    #: Whether it was rung up in the test environment.
    is_test: bool
    #: When it went through, as an ISO 8601 time in UTC; None until it does.
    completed_at: str | None
    created_at: str | None
    #: The scheme of the card it was paid with; None until it is paid, or when the device does not say.
    scheme: CardScheme | str | None = None
    #: The last four digits of that card, the same way.
    last_four_digit: str | None = None

    @classmethod
    def from_body(cls, pos_sale: Body) -> POSSale:
        shopify_order = pos_sale.get("shopify_order")

        return cls(
            token=_string(pos_sale.get("token")),
            reference=_said(pos_sale.get("reference")),
            shopify_order=ShopifyOrder.from_body(shopify_order) if isinstance(shopify_order, dict) else None,
            status=_known(POSSaleStatus, pos_sale.get("status")),
            amount=_string(pos_sale.get("amount")),
            currency=_known(Currency, pos_sale.get("currency")),
            payment_type=_known(POSPaymentType, pos_sale.get("payment_type")),
            payments=[POSSalePayment.from_body(_object(entry)) for entry in _list(pos_sale.get("payments"))],
            items=[POSSaleItem.from_body(_object(entry)) for entry in _list(pos_sale.get("items"))],
            pos_device=POSSaleDevice.from_body(_object(pos_sale.get("pos_device"))),
            receipt_no=_said(pos_sale.get("receipt_no")),
            authorization_code=_said(pos_sale.get("authorization_code")),
            error_code=_said(pos_sale.get("error_code")),
            error_message=_said(pos_sale.get("error_message")),
            is_test=_boolean(pos_sale.get("is_test")),
            completed_at=_said(pos_sale.get("completed_at")),
            created_at=_said(pos_sale.get("created_at")),
            scheme=_optional_known(CardScheme, pos_sale.get("scheme")),
            last_four_digit=_said(pos_sale.get("last_four_digit")),
        )


@dataclass(frozen=True, kw_only=True)
class POSSaleDetails:
    """
    A POS sale, as the gateway answers when it is sent or given up on. A sale
    is queued and answered at once, usually ``PENDING``; ask after it with
    ``retrieve_pos_sales()`` or wait for its webhook. A device that refuses
    that step is an outcome like any other: it arrives here with
    ``result.successful`` False, the reason in ``result.message``, and the
    sale as it was.
    """

    result: Result
    pos_sale: POSSale | None

    @classmethod
    def from_body(cls, body: Body) -> POSSaleDetails:
        pos_sale = body.get("pos_sale")

        return cls(
            result=Result.from_body(body),
            pos_sale=POSSale.from_body(pos_sale) if isinstance(pos_sale, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class POSSaleList:
    """
    POS sales asked after, a page at a time, oldest first, and an empty
    page when nothing matched. The days are the ones the gateway used, when
    the sales were asked for by the days they were made on: the ones asked
    for, or the last seven when none were.
    """

    result: Result
    #: The first day listed, ``YYYY-MM-DD`` in the team's timezone; None
    #: when they were asked for by token or reference.
    created_from: str | None
    #: The last day listed, the same way.
    created_to: str | None
    #: Which page this is; ask for ``page + 1`` while ``has_more()``.
    pagination: Pagination
    pos_sales: list[POSSale]

    @classmethod
    def from_body(cls, body: Body) -> POSSaleList:
        return cls(
            result=Result.from_body(body),
            created_from=_said(body.get("created_from")),
            created_to=_said(body.get("created_to")),
            pagination=Pagination.from_body(_object(body.get("pagination"))),
            pos_sales=[POSSale.from_body(_object(entry)) for entry in _list(body.get("pos_sales"))],
        )



@dataclass(frozen=True, kw_only=True)
class ProviderField:
    """One setting a provider asks for before a payment account may be added for it."""

    #: The key it is sent under in ``settings``; its test twin goes behind a ``test_`` prefix.
    key: str
    #: Whether the account's environment needs it.
    required: bool
    #: How the panel asks for it: ``text``, or ``select`` from ``options``.
    type: str
    #: What the provider calls it.
    label: str
    #: For a ``select``, the values it takes, each with what the panel shows
    #: for it; None for a ``text``.
    options: dict[str, str] | None

    @classmethod
    def from_body(cls, provider_field: Body) -> ProviderField:
        options = provider_field.get("options")

        if isinstance(options, list):
            options = {str(index): label for index, label in enumerate(options)}

        return cls(
            key=_string(provider_field.get("key")),
            required=_boolean(provider_field.get("required")),
            type=_string(provider_field.get("type")),
            label=_string(provider_field.get("label")),
            options={str(value): _string(label) for value, label in options.items()} if isinstance(options, dict) else None,
        )


@dataclass(frozen=True, kw_only=True)
class Provider:
    """A provider a payment account may be added for, and the settings it asks for."""

    #: The provider's id, which ``CreatePaymentProvider.provider`` names it by.
    id: str
    title: str
    #: Whether it is an alternative payment method rather than a virtual POS;
    #: an alternative one cannot be the team's default account.
    is_alternative: bool
    fields: list[ProviderField]

    @classmethod
    def from_body(cls, provider: Body) -> Provider:
        return cls(
            id=_string(provider.get("id")),
            title=_string(provider.get("title")),
            is_alternative=_boolean(provider.get("is_alternative")),
            fields=[ProviderField.from_body(_object(entry)) for entry in _list(provider.get("fields"))],
        )


@dataclass(frozen=True, kw_only=True)
class ProviderList:
    """The providers a payment account may be added for."""

    result: Result
    providers: list[Provider]

    @classmethod
    def from_body(cls, body: Body) -> ProviderList:
        return cls(
            result=Result.from_body(body),
            providers=[Provider.from_body(_object(entry)) for entry in _list(body.get("providers"))],
        )


@dataclass(frozen=True, kw_only=True)
class PaymentProvider:
    """
    A payment account of the team's, as the gateway shows it: never with
    the settings it holds.
    """

    #: The account's token, which a payment names it by in ``payment_provider_token``.
    token: str
    name: str
    #: The provider's id, as ``retrieve_providers()`` lists it.
    provider: str
    #: Whether payments nobody routed elsewhere are made with it.
    is_default: bool
    created_at: str | None

    @classmethod
    def from_body(cls, payment_provider: Body) -> PaymentProvider:
        return cls(
            token=_string(payment_provider.get("token")),
            name=_string(payment_provider.get("name")),
            provider=_string(payment_provider.get("provider")),
            is_default=_boolean(payment_provider.get("is_default")),
            created_at=_said(payment_provider.get("created_at")),
        )


@dataclass(frozen=True, kw_only=True)
class PaymentProviderDetails:
    """A payment account, as the gateway answers when it is added or changed."""

    result: Result
    payment_provider: PaymentProvider

    @classmethod
    def from_body(cls, body: Body) -> PaymentProviderDetails:
        return cls(
            result=Result.from_body(body),
            payment_provider=PaymentProvider.from_body(_object(body.get("payment_provider"))),
        )


@dataclass(frozen=True, kw_only=True)
class PaymentProviderList:
    """Payment accounts asked after. The answer is always a whole list, and an empty one when nothing matched."""

    result: Result
    payment_providers: list[PaymentProvider]

    @classmethod
    def from_body(cls, body: Body) -> PaymentProviderList:
        return cls(
            result=Result.from_body(body),
            payment_providers=[PaymentProvider.from_body(_object(entry)) for entry in _list(body.get("payment_providers"))],
        )


@dataclass(frozen=True, kw_only=True)
class DeletedPaymentProvider:
    """A payment account removed."""

    result: Result
    #: The token the account had.
    payment_provider_token: str

    @classmethod
    def from_body(cls, body: Body) -> DeletedPaymentProvider:
        return cls(
            result=Result.from_body(body),
            payment_provider_token=_string(_object(body.get("payment_provider")).get("token")),
        )


@dataclass(frozen=True, kw_only=True)
class WebhookEndpoint:
    """An address the gateway posts the chosen events to."""

    #: The address's token in the gateway; None for an address put down
    #: before addresses carried one.
    token: str | None
    url: str
    #: The events it is sent.
    events: list[WebhookEvent | str]
    #: Whether it is sent anything.
    is_active: bool
    created_at: str | None

    @classmethod
    def from_body(cls, webhook_endpoint: Body) -> WebhookEndpoint:
        return cls(
            token=_said(webhook_endpoint.get("token")),
            url=_string(webhook_endpoint.get("url")),
            events=[_known(WebhookEvent, event) for event in _list(webhook_endpoint.get("events"))],
            is_active=_boolean(webhook_endpoint.get("is_active")),
            created_at=_said(webhook_endpoint.get("created_at")),
        )


@dataclass(frozen=True, kw_only=True)
class WebhookEndpointDetails:
    """A webhook address, as the gateway answers when it is put down or changed."""

    result: Result
    webhook_endpoint: WebhookEndpoint

    @classmethod
    def from_body(cls, body: Body) -> WebhookEndpointDetails:
        return cls(
            result=Result.from_body(body),
            webhook_endpoint=WebhookEndpoint.from_body(_object(body.get("webhook_endpoint"))),
        )


@dataclass(frozen=True, kw_only=True)
class WebhookEndpointList:
    """Webhook addresses asked after. The answer is always a whole list, and an empty one when nothing matched."""

    result: Result
    webhook_endpoints: list[WebhookEndpoint]

    @classmethod
    def from_body(cls, body: Body) -> WebhookEndpointList:
        return cls(
            result=Result.from_body(body),
            webhook_endpoints=[WebhookEndpoint.from_body(_object(entry)) for entry in _list(body.get("webhook_endpoints"))],
        )


@dataclass(frozen=True, kw_only=True)
class DeletedWebhookEndpoint:
    """A webhook address taken away."""

    result: Result
    #: The token the address had.
    webhook_endpoint_token: str

    @classmethod
    def from_body(cls, body: Body) -> DeletedWebhookEndpoint:
        return cls(
            result=Result.from_body(body),
            webhook_endpoint_token=_string(_object(body.get("webhook_endpoint")).get("token")),
        )


@dataclass(frozen=True, kw_only=True)
class Team:
    """The team, as its own gateway shows it."""

    #: The team's ten-digit number, the one in its gateway address.
    slug: str
    name: str
    #: The IANA timezone its days are counted in, e.g. ``Europe/Istanbul``.
    timezone: str

    @classmethod
    def from_body(cls, team: Body) -> Team:
        return cls(
            slug=_string(team.get("slug")),
            name=_string(team.get("name")),
            timezone=_string(team.get("timezone")),
        )


@dataclass(frozen=True, kw_only=True)
class TeamDetails:
    """The team, as the gateway answers when it is changed."""

    result: Result
    team: Team

    @classmethod
    def from_body(cls, body: Body) -> TeamDetails:
        return cls(
            result=Result.from_body(body),
            team=Team.from_body(_object(body.get("team"))),
        )


@dataclass(frozen=True, kw_only=True)
class CheckoutDesign:
    """
    How the team's checkout page is dressed. The fixed sets — layout, font,
    form style, submit type, payment method style — are read as the plain
    strings the gateway sends.
    """

    #: The logo's address; None when the page shows none.
    logo: str | None
    #: ``standard`` or ``card``.
    layout: str
    is_reversed: bool
    #: ``#rrggbb``.
    summary_color: str
    #: ``#rrggbb``.
    accent_color: str
    font: str
    #: ``rounded``, ``rectangular`` or ``pill``.
    form_style: str
    takes_coupons: bool
    offers_shipping_methods: bool
    #: ``auto``, ``pay``, ``book``, ``donate`` or ``subscribe``.
    submit_type: str
    #: ``list`` or ``tabs``.
    payment_method_style: str
    requires_terms: bool
    terms_url: str | None
    takes_company: bool

    @classmethod
    def from_body(cls, checkout_design: Body) -> CheckoutDesign:
        return cls(
            logo=_said(checkout_design.get("logo")),
            layout=_string(checkout_design.get("layout")),
            is_reversed=_boolean(checkout_design.get("is_reversed")),
            summary_color=_string(checkout_design.get("summary_color")),
            accent_color=_string(checkout_design.get("accent_color")),
            font=_string(checkout_design.get("font")),
            form_style=_string(checkout_design.get("form_style")),
            takes_coupons=_boolean(checkout_design.get("takes_coupons")),
            offers_shipping_methods=_boolean(checkout_design.get("offers_shipping_methods")),
            submit_type=_string(checkout_design.get("submit_type")),
            payment_method_style=_string(checkout_design.get("payment_method_style")),
            requires_terms=_boolean(checkout_design.get("requires_terms")),
            terms_url=_said(checkout_design.get("terms_url")),
            takes_company=_boolean(checkout_design.get("takes_company")),
        )


@dataclass(frozen=True, kw_only=True)
class CheckoutDesignDetails:
    """The team's checkout design, as it now stands."""

    result: Result
    checkout_design: CheckoutDesign

    @classmethod
    def from_body(cls, body: Body) -> CheckoutDesignDetails:
        return cls(
            result=Result.from_body(body),
            checkout_design=CheckoutDesign.from_body(_object(body.get("checkout_design"))),
        )


@dataclass(frozen=True, kw_only=True)
class LogoDetails:
    """A logo kept for the checkout page, to be set as ``logo`` with ``update_checkout_design()``."""

    result: Result
    #: The address the logo is kept at.
    url: str

    @classmethod
    def from_body(cls, body: Body) -> LogoDetails:
        return cls(
            result=Result.from_body(body),
            url=_string(_object(body.get("logo")).get("url")),
        )


@dataclass(frozen=True, kw_only=True)
class PartnerTeam:
    """
    One of the partner's teams, as the partner API shows it: with
    everything an application needs to reach the team's own gateway. The
    credentials are kept out of ``repr()``; ``PartnerClient.team_client()``
    builds a gateway client from them.
    """

    #: The team's ten-digit number, the one in its gateway address.
    slug: str
    name: str
    #: The IANA timezone its days are counted in, e.g. ``Europe/Istanbul``.
    timezone: str
    #: Whether payments on it are test ones.
    is_test: bool
    #: The modules it has on, e.g. ``api``, ``orders``, ``subscription``.
    modules: list[str]
    #: The team's gateway address, e.g. ``https://app.odemehub.com/api/1000000001/gateway``.
    gateway_url: str
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    created_at: str | None

    @classmethod
    def from_body(cls, team: Body) -> PartnerTeam:
        return cls(
            slug=_string(team.get("slug")),
            name=_string(team.get("name")),
            timezone=_string(team.get("timezone")),
            is_test=_boolean(team.get("is_test")),
            modules=[_string(module) for module in _list(team.get("modules"))],
            gateway_url=_string(team.get("gateway_url")),
            api_key=_string(team.get("api_key")),
            api_secret=_string(team.get("api_secret")),
            created_at=_said(team.get("created_at")),
        )


@dataclass(frozen=True, kw_only=True)
class PartnerTeamDetails:
    """One of the partner's teams, as the partner API answers when it is opened or its modules are switched."""

    result: Result
    team: PartnerTeam

    @classmethod
    def from_body(cls, body: Body) -> PartnerTeamDetails:
        return cls(
            result=Result.from_body(body),
            team=PartnerTeam.from_body(_object(body.get("team"))),
        )


@dataclass(frozen=True, kw_only=True)
class PartnerTeamList:
    """The partner's teams asked after, a page at a time, oldest first, and an empty page when nothing matched."""

    result: Result
    teams: list[PartnerTeam]
    #: Which page this is; ask for ``page + 1`` while ``has_more()``.
    pagination: Pagination

    @classmethod
    def from_body(cls, body: Body) -> PartnerTeamList:
        return cls(
            result=Result.from_body(body),
            teams=[PartnerTeam.from_body(_object(entry)) for entry in _list(body.get("teams"))],
            pagination=Pagination.from_body(_object(body.get("pagination"))),
        )


@dataclass(frozen=True, kw_only=True)
class DeletedTeam:
    """One of the partner's teams, deleted for good."""

    result: Result
    #: The slug the team had.
    slug: str

    @classmethod
    def from_body(cls, body: Body) -> DeletedTeam:
        return cls(
            result=Result.from_body(body),
            slug=_string(_object(body.get("team")).get("slug")),
        )
