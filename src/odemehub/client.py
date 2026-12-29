"""The gateway, as the merchant's application talks to it."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from . import request, response
from .errors import (
    AuthenticationError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    SignatureError,
    TransportError,
    UnexpectedResponseError,
    ValidationError,
)
from .signature import Signature

Body = dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class Options:
    """
    The address the gateway is reached at and the credentials it is reached
    with. A credential pair belongs to a single team, and the team is part of
    the address, so a pair only ever opens its own team's endpoints.
    """

    #: The address the application is served from, e.g. https://sandbox.odemehub.com while building and https://app.odemehub.com once live.
    base_url: str
    #: The team the payments are made on behalf of: the ten-digit workspace id
    #: the Entegrasyon page shows.
    team: str
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    #: How long a request may take, in seconds.
    timeout: float = 60.0

    def path(self, endpoint: str) -> str:
        """The path of a gateway endpoint for this team, as it is signed: with its leading slash and nothing in front of it."""
        return f"/api/{self.team}/gateway/{endpoint}"

    def url(self, endpoint: str) -> str:
        """The full address of a gateway endpoint for this team."""
        return self.base_url.rstrip("/") + self.path(endpoint)


@dataclass(frozen=True, kw_only=True)
class PartnerOptions:
    """
    The address the partner API is reached at and the partner's own
    credentials, from the İş Ortağı page. A partner's pair opens only the
    partner's endpoints, never a team's gateway, and no team is named in
    the address.
    """

    #: The address the application is served from, e.g. https://sandbox.odemehub.com while building and https://app.odemehub.com once live.
    base_url: str
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    #: How long a request may take, in seconds.
    timeout: float = 60.0

    def path(self, endpoint: str) -> str:
        """The path of a partner endpoint, as it is signed: with its leading slash and nothing in front of it."""
        return f"/api/partner/{endpoint}"

    def url(self, endpoint: str) -> str:
        """The full address of a partner endpoint."""
        return self.base_url.rstrip("/") + self.path(endpoint)


@dataclass(frozen=True)
class HttpResponse:
    """What came back over the wire, before anything is made of it."""

    status: int
    headers: Mapping[str, str]
    body: bytes

    def header(self, name: str) -> str | None:
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value

        return None


class Transport(Protocol):
    """
    How a signed request reaches the gateway. The client sends through
    urllib unless it is handed another, e.g. one built on requests or httpx.
    Every request is a POST with a JSON body.
    """

    def send(self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float) -> HttpResponse: ...


class UrllibTransport:
    """Sends with the standard library, so the client needs nothing installed."""

    def send(self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float) -> HttpResponse:
        http_request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)

        try:
            with urllib.request.urlopen(http_request, timeout=timeout) as answer:
                return HttpResponse(answer.status, dict(answer.headers.items()), answer.read())
        except urllib.error.HTTPError as answer:
            return HttpResponse(answer.code, dict(answer.headers.items()), answer.read())


class _SignedClient:
    """
    What the gateway client and the partner client share: a request leaves
    signed with the holder's secret, and an answer is believed only once
    its signature is checked against the same secret, over the method and
    path of the request it answers. Only the address and the pair of
    credentials differ between the two.
    """

    #: The header the API key travels in.
    API_KEY_HEADER = "X-Api-Key"

    def __init__(self, options: Options | PartnerOptions, transport: Transport | None = None) -> None:
        self._options = options
        self._transport = transport or UrllibTransport()
        self._signature = Signature(options.api_secret)

    # The wire --------------------------------------------------------------

    def _send(self, message: request.Message) -> Body:
        """
        Sign what is being asked for, hand it to the gateway and read the
        answer back. The body is signed exactly as it is sent, byte for byte,
        so it is written once and used for both.
        """
        endpoint = message.path()
        path = self._options.path(endpoint)
        payload = json.dumps(message.to_body(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")

        headers = {
            self.API_KEY_HEADER: self._options.api_key,
            **self._signature.headers("POST", path, payload),
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        try:
            answer = self._transport.send("POST", self._options.url(endpoint), headers, payload, self._options.timeout)
        except (OSError, http.client.HTTPException) as error:
            raise TransportError(f"Ödeme geçidine ulaşılamadı: {error}") from error

        return self._read(answer, "POST", path)

    def _read(self, answer: HttpResponse, method: str, path: str) -> Body:
        """
        Read the answer. An outcome is answered with 200 and signed, however
        the payment itself turned out: a payment the provider declined is an
        outcome like any other and comes back rather than being raised. The
        signature is checked over the method and path of the request and the
        answer's own moment and body.

        Anything else is a refusal — the request never became an outcome —
        and the status says which kind. The gateway signs most of those too,
        but a signature does not make a refusal an outcome, so the status is
        read first.
        """
        payload = answer.body.decode("utf-8", errors="replace")

        if answer.status == 200:
            verified = self._signature.verify(
                method,
                path,
                answer.body,
                answer.header(Signature.TIMESTAMP_HEADER) or None,
                answer.header(Signature.HEADER) or None,
            )

            if not verified:
                raise SignatureError("Yanıtın imzası doğrulanamadı; yanıt ödeme geçidinden gelmemiş olabilir.")

            return self._decode(payload, answer.status)

        message, errors = self._refusal(payload)

        if answer.status == 401:
            raise AuthenticationError(message)

        if answer.status == 403:
            raise ForbiddenError(message)

        if answer.status == 404:
            raise NotFoundError(message)

        if answer.status == 422:
            raise ValidationError(message, errors)

        if answer.status == 429:
            raise RateLimitError(message, self._retry_after(answer))

        raise UnexpectedResponseError(message, answer.status)

    @staticmethod
    def _retry_after(answer: HttpResponse) -> int | None:
        """How long the gateway asked to wait before trying again, in seconds."""
        value = answer.header("Retry-After")

        return int(value) if value is not None and value.isdigit() else None

    def _refusal(self, payload: str) -> tuple[str, dict[str, list[str]]]:
        """
        What a refusal says. The gateway answers in the one shape it answers
        everything in, so what went wrong and which fields it is about are
        found under ``result``.
        """
        body = self._parse(payload) or {}
        result = body.get("result") if isinstance(body.get("result"), dict) else {}

        if isinstance(result.get("message"), str):
            message = result["message"]
        elif isinstance(body.get("message"), str):
            message = body["message"]
        else:
            message = "Ödeme geçidi isteği reddetti."

        if isinstance(result.get("errors"), dict):
            errors = result["errors"]
        elif isinstance(body.get("errors"), dict):
            errors = body["errors"]
        else:
            errors = {}

        return message, errors

    def _decode(self, payload: str, status: int) -> Body:
        """Read a body the signature has already vouched for."""
        body = self._parse(payload)

        if body is None:
            raise UnexpectedResponseError(f"Ödeme geçidi {status} durumuyla okunamayan bir yanıt döndü.", status)

        return body

    @staticmethod
    def _parse(payload: str) -> Body | None:
        try:
            body = json.loads(payload)
        except ValueError:
            return None

        return body if isinstance(body, dict) else None


class Client(_SignedClient):
    """
    Every request leaves signed with the team's secret and every answer is
    checked against it, so both sides can tell the other is really who it
    says it is.

    There is one method per endpoint, named after it: ``create-order`` is
    ``create_order()``, and takes a ``request.CreateOrder``.
    """

    _options: Options

    def __init__(self, options: Options, transport: Transport | None = None) -> None:
        super().__init__(options, transport)

    # Payments --------------------------------------------------------------

    def secure_payment(self, payment: request.SecurePayment) -> response.SecurePayment:
        """
        Start a payment the customer confirms with their bank. A successful
        answer is not a settled payment: the customer is still to be sent to
        the address it comes back with, and ``retrieve_payments()`` says what
        became of it once they are back.
        """
        return response.SecurePayment.from_body(self._send(payment))

    def regular_payment(self, payment: request.RegularPayment) -> response.RegularPayment:
        """Charge a payment straight to the card. A successful answer is a settled payment."""
        return response.RegularPayment.from_body(self._send(payment))

    def refund_payment(self, refund: request.RefundPayment) -> response.GiveBack:
        """
        Give money back out of a payment the provider has settled, whole or
        in part. A refund that names no amount gives back everything the
        payment has left in it.
        """
        return response.GiveBack.from_body(self._send(refund))

    def cancel_payment(self, cancel: request.CancelPayment) -> response.GiveBack:
        """
        Take back the whole of a payment the provider has not settled yet.
        Anything less than the whole of it goes back as a refund instead.
        """
        return response.GiveBack.from_body(self._send(cancel))

    def retrieve_payments(self, payments: request.RetrievePayments | None = None) -> response.PaymentList:
        """
        Payments as they stand — by token, every attempt under one of the
        merchant's own references, or the ones made between two days; the
        last seven days when nothing is named.
        """
        return response.PaymentList.from_body(self._send(payments or request.RetrievePayments()))

    def retrieve_bin(self, retrieve_bin: request.RetrieveBin) -> response.Bin:
        """
        Ask what the gateway's provider knows about a card by the head of its
        number, and how an amount may be paid off on it. Nothing is charged
        and nothing is written down.
        """
        return response.Bin.from_body(self._send(retrieve_bin))

    # Orders ----------------------------------------------------------------

    def create_order(self, order: request.CreateOrder) -> response.OrderDetails:
        """
        Open an order to be paid on the gateway's own page. Every call opens
        a new order under a new token, even under a reference sent before;
        keep the token that comes back. Nothing is charged here; the customer
        is sent to the address that comes back and pays there.
        """
        return response.OrderDetails.from_body(self._send(order))

    def retrieve_orders(self, orders: request.RetrieveOrders | None = None) -> response.OrderList:
        """Orders as they stand, each with its customer."""
        return response.OrderList.from_body(self._send(orders or request.RetrieveOrders()))

    def update_order(self, order: request.UpdateOrder) -> response.OrderDetails:
        """Change an open order. Only what is sent is written."""
        return response.OrderDetails.from_body(self._send(order))

    # Payment links ---------------------------------------------------------

    def create_payment_link(self, link: request.CreatePaymentLink) -> response.PaymentLinkDetails:
        """
        Open a payment link. Every call opens a new link under a new token,
        even under a reference sent before; keep the token that comes back.
        The address that comes back is the link itself.
        """
        return response.PaymentLinkDetails.from_body(self._send(link))

    def retrieve_payment_links(self, links: request.RetrievePaymentLinks | None = None) -> response.PaymentLinkList:
        """
        Payment links as they stand, each with the latest fifty payment
        attempts made on it and how many there have been in all.
        """
        return response.PaymentLinkList.from_body(self._send(links or request.RetrievePaymentLinks()))

    def update_payment_link(self, link: request.UpdatePaymentLink) -> response.PaymentLinkDetails:
        """
        Change a payment link: what it charges, its money, its last day,
        whether it takes payments. Only what is sent is written. A payment
        under way at it does not stand in the way; the payments to come are
        charged as it is changed.
        """
        return response.PaymentLinkDetails.from_body(self._send(link))

    def retrieve_link_payments(self, link_payments: request.RetrieveLinkPayments | None = None) -> response.LinkPaymentList:
        """
        Payments at the team's links as they stand — what was paid, by
        whom, at which link, and the attempt that paid it. They are opened
        by the payers, so they are only ever asked after.
        """
        return response.LinkPaymentList.from_body(self._send(link_payments or request.RetrieveLinkPayments()))

    # Subscriptions ---------------------------------------------------------

    def create_subscription(self, subscription: request.CreateSubscription) -> response.SubscriptionDetails:
        """
        Open a subscription, its first renewal to be paid on the gateway's
        own page and the rest taken from the card kept then. Every call opens
        a new subscription under a new token, even under a reference sent
        before; keep the token that comes back.
        """
        return response.SubscriptionDetails.from_body(self._send(subscription))

    def retrieve_subscriptions(self, subscriptions: request.RetrieveSubscriptions | None = None) -> response.SubscriptionList:
        """Subscriptions as they stand, each with its customer and the renewal it is on."""
        return response.SubscriptionList.from_body(self._send(subscriptions or request.RetrieveSubscriptions()))

    def update_subscription(self, subscription: request.UpdateSubscription) -> response.SubscriptionDetails:
        """
        Change a subscription, or call it off with the status ``cancelled``.
        Only what is sent is written. Nothing is given back on a
        cancellation: the customer is served to the end of what they paid
        for, and nothing is charged after that.
        """
        return response.SubscriptionDetails.from_body(self._send(subscription))

    # Saved cards -----------------------------------------------------------

    def create_saved_card(self, saved_card: request.CreateSavedCard) -> response.SavedCardDetails:
        """Keep a card for a customer without making a payment on it."""
        return response.SavedCardDetails.from_body(self._send(saved_card))

    def retrieve_saved_cards(self, saved_cards: request.RetrieveSavedCards | None = None) -> response.SavedCardList:
        """
        Kept cards — by token, every card of a customer by their reference, or
        the ones kept between two days — each with its customer, the default
        first.
        """
        return response.SavedCardList.from_body(self._send(saved_cards or request.RetrieveSavedCards()))

    def update_saved_card(self, saved_card: request.UpdateSavedCard) -> response.SavedCardDetails:
        """Make one of a customer's kept cards the one they pay with unless they say otherwise."""
        return response.SavedCardDetails.from_body(self._send(saved_card))

    def delete_saved_card(self, saved_card: request.DeleteSavedCard) -> response.DeletedSavedCard:
        """Let go of a kept card, at the provider and here."""
        return response.DeletedSavedCard.from_body(self._send(saved_card))

    # Bank accounts ---------------------------------------------------------

    def retrieve_banks(self, banks: request.RetrieveBanks | None = None) -> response.BankList:
        """The banks whose accounts may be added, each with the credentials it asks for."""
        return response.BankList.from_body(self._send(banks or request.RetrieveBanks()))

    def create_bank_account(self, bank_account: request.CreateBankAccount) -> response.BankAccountDetails:
        """
        Add a bank account whose movements are to be read, once the bank
        lets the credentials read it. A bank that turns them down is an
        outcome like any other and comes back with ``result.successful``
        False rather than being raised.
        """
        return response.BankAccountDetails.from_body(self._send(bank_account))

    def retrieve_bank_accounts(self, bank_accounts: request.RetrieveBankAccounts | None = None) -> response.BankAccountList:
        """Bank accounts as they stand — by token, or every account of the team's when none is named."""
        return response.BankAccountList.from_body(self._send(bank_accounts or request.RetrieveBankAccounts()))

    def update_bank_account(self, bank_account: request.UpdateBankAccount) -> response.BankAccountDetails:
        """
        Rename a bank account, or replace its credentials. New credentials
        are tried against the bank first; one it turns down comes back with
        ``result.successful`` False and changes nothing.
        """
        return response.BankAccountDetails.from_body(self._send(bank_account))

    def delete_bank_account(self, bank_account: request.DeleteBankAccount) -> response.DeletedBankAccount:
        """Remove a bank account and every movement read off it."""
        return response.DeletedBankAccount.from_body(self._send(bank_account))

    def retrieve_bank_transactions(self, bank_transactions: request.RetrieveBankTransactions) -> response.BankTransactionList:
        """
        One bank movement by its token, as a ``bank_transaction.*`` webhook
        names it, or the movements on bank accounts, by the accounts'
        tokens, over seven
        days at most — the last seven when none are named — a page at a
        time. They are read from what the gateway keeps, which it reads from
        the bank within the hour.
        """
        return response.BankTransactionList.from_body(self._send(bank_transactions))

    # POS sales -------------------------------------------------------------

    def create_pos_sale(self, pos_sale: request.CreatePOSSale) -> response.POSSaleDetails:
        """
        Send a sale to one of the team's POS devices. It is queued and
        answered at once, usually ``PENDING``, while the device waits up to
        a minute for the card; ``retrieve_pos_sales()`` or the ``pos_sale.*``
        webhooks say how it ended. The same reference sent again never
        charges twice: the sale comes back, is carried on, or starts over.
        """
        return response.POSSaleDetails.from_body(self._send(pos_sale))

    def retrieve_pos_sales(self, pos_sales: request.RetrievePOSSales | None = None) -> response.POSSaleList:
        """
        POS sales as they stand — by token, by the merchant's reference, or
        the ones made between two days; the last seven days when nothing is
        named. Shopify POS sales on the team's devices are among them.
        """
        return response.POSSaleList.from_body(self._send(pos_sales or request.RetrievePOSSales()))

    def abandon_pos_sale(self, pos_sale: request.AbandonPOSSale) -> response.POSSaleDetails:
        """
        Give up on a sale sent through the gateway that failed. A device
        that refuses comes back with ``result.successful`` False rather than
        being raised. A split sale gives its cards back one call at a time:
        call again while its status is still ``FAILED``.
        """
        return response.POSSaleDetails.from_body(self._send(pos_sale))

    # Payment accounts ------------------------------------------------------
    #
    # This section and the two below are open only to the teams a partner
    # opened; any other team is answered with ForbiddenError.

    def retrieve_providers(self, providers: request.RetrieveProviders | None = None) -> response.ProviderList:
        """The providers a payment account may be added for, each with the settings it asks for."""
        return response.ProviderList.from_body(self._send(providers or request.RetrieveProviders()))

    def create_payment_provider(self, payment_provider: request.CreatePaymentProvider) -> response.PaymentProviderDetails:
        """
        Add a payment account. Whether the provider takes the settings is not
        asked here; the first payment made with the account finds out.
        """
        return response.PaymentProviderDetails.from_body(self._send(payment_provider))

    def retrieve_payment_providers(self, payment_providers: request.RetrievePaymentProviders | None = None) -> response.PaymentProviderList:
        """Payment accounts as they stand — by token, or every account of the team's when none is named."""
        return response.PaymentProviderList.from_body(self._send(payment_providers or request.RetrievePaymentProviders()))

    def update_payment_provider(self, payment_provider: request.UpdatePaymentProvider) -> response.PaymentProviderDetails:
        """Rename a payment account, change any of its settings, or make it the team's default."""
        return response.PaymentProviderDetails.from_body(self._send(payment_provider))

    def delete_payment_provider(self, payment_provider: request.DeletePaymentProvider) -> response.DeletedPaymentProvider:
        """Remove a payment account."""
        return response.DeletedPaymentProvider.from_body(self._send(payment_provider))

    # Webhook addresses -----------------------------------------------------

    def create_webhook_endpoint(self, webhook_endpoint: request.CreateWebhookEndpoint) -> response.WebhookEndpointDetails:
        """Put down an address the gateway posts the chosen events to, signed with the team's secret."""
        return response.WebhookEndpointDetails.from_body(self._send(webhook_endpoint))

    def retrieve_webhook_endpoints(self, webhook_endpoints: request.RetrieveWebhookEndpoints | None = None) -> response.WebhookEndpointList:
        """Webhook addresses as they stand — by token, or every address of the team's when none is named."""
        return response.WebhookEndpointList.from_body(self._send(webhook_endpoints or request.RetrieveWebhookEndpoints()))

    def update_webhook_endpoint(self, webhook_endpoint: request.UpdateWebhookEndpoint) -> response.WebhookEndpointDetails:
        """Change a webhook address, its events, or switch it on or off. Only what is sent is written."""
        return response.WebhookEndpointDetails.from_body(self._send(webhook_endpoint))

    def delete_webhook_endpoint(self, webhook_endpoint: request.DeleteWebhookEndpoint) -> response.DeletedWebhookEndpoint:
        """Take a webhook address away."""
        return response.DeletedWebhookEndpoint.from_body(self._send(webhook_endpoint))

    # The team and its checkout ---------------------------------------------

    def update_team(self, team: request.UpdateTeam) -> response.TeamDetails:
        """Rename the team, or give it another timezone. Only what is sent is written."""
        return response.TeamDetails.from_body(self._send(team))

    def retrieve_checkout_design(self, checkout_design: request.RetrieveCheckoutDesign | None = None) -> response.CheckoutDesignDetails:
        """How the team's checkout page is dressed."""
        return response.CheckoutDesignDetails.from_body(self._send(checkout_design or request.RetrieveCheckoutDesign()))

    def update_checkout_design(self, checkout_design: request.UpdateCheckoutDesign) -> response.CheckoutDesignDetails:
        """
        Change how the team's checkout page is dressed; every payer sees it
        from the next page they open. Only what is sent is written.
        """
        return response.CheckoutDesignDetails.from_body(self._send(checkout_design))

    def create_logo(self, logo: request.CreateLogo) -> response.LogoDetails:
        """
        Keep a logo picture for the checkout page. It is not shown until its
        address is set as ``logo`` with ``update_checkout_design()``.
        """
        return response.LogoDetails.from_body(self._send(logo))

    # Webhooks --------------------------------------------------------------

    def webhook(self, method: str, path: str, payload: str | bytes, timestamp: str | None, signature: str | None) -> response.Webhook:
        """
        Read a word the gateway posted to one of the merchant's webhook
        addresses. Hand it the request exactly as it arrived — the method,
        the path of the address it came to (without the query string), the
        raw body byte for byte and the two headers — and nothing in it is
        believed until the signature is checked against the secret.

        The word only names what it is about; ask the gateway what became of
        it before acting on it. Answer with any 2xx once the word is taken;
        the gateway tries again, up to five times, until it hears one.

        :raises SignatureError: when the signature does not hold.
        """
        if not self.verify_webhook(method, path, payload, timestamp, signature):
            raise SignatureError("Bildirimin imzası doğrulanamadı; bildirim ödeme geçidinden gelmemiş olabilir.")

        text = payload.decode("utf-8") if isinstance(payload, bytes) else payload

        return response.Webhook.from_body(self._decode(text, 0))

    def verify_webhook(self, method: str, path: str, payload: str | bytes, timestamp: str | None, signature: str | None) -> bool:
        """
        Whether a word that arrived at a webhook address was signed by the
        gateway with this team's secret, recently enough to be taken. The
        path is the address's own, with its leading slash and without the
        query string; the body is the raw text, byte for byte.
        """
        return self._signature.verify(method, path, payload, timestamp, signature)


class PartnerClient(_SignedClient):
    """
    The partner API, reached with the partner's own credentials rather than
    a team's: it opens the partner's teams, asks after them, switches their
    modules and deletes them. Requests and answers are signed exactly the
    way the gateway's are, with the partner's secret.

    Everything done inside a team — payment accounts, webhook addresses,
    the checkout page, payments — goes through that team's own gateway,
    with the credentials every team here comes back with; ``team_client()``
    builds a ``Client`` from them.
    """

    _options: PartnerOptions

    def __init__(self, options: PartnerOptions, transport: Transport | None = None) -> None:
        super().__init__(options, transport)

    def create_team(self, team: request.CreateTeam | None = None) -> response.PartnerTeamDetails:
        """
        Open a team the partner owns, with the modules asked for, at no
        charge. Every call opens a new team; keep the slug and the
        credentials that come back.
        """
        return response.PartnerTeamDetails.from_body(self._send(team or request.CreateTeam()))

    def retrieve_teams(self, teams: request.RetrieveTeams | None = None) -> response.PartnerTeamList:
        """The partner's teams — by slug, or every team it opened — a page at a time, oldest first."""
        return response.PartnerTeamList.from_body(self._send(teams or request.RetrieveTeams()))

    def update_team_modules(self, team_modules: request.UpdateTeamModules) -> response.PartnerTeamDetails:
        """
        Leave the team with just the modules sent turned on, at no charge;
        the ones only ödemehub switches stay as they are.
        """
        return response.PartnerTeamDetails.from_body(self._send(team_modules))

    def delete_team(self, team: request.DeleteTeam) -> response.DeletedTeam:
        """Delete a team for good, with everything in it. Its credentials stop working at once."""
        return response.DeletedTeam.from_body(self._send(team))

    def team_client(self, team: response.PartnerTeam, transport: Transport | None = None) -> Client:
        """
        A gateway client for one of the partner's teams, built from what
        the partner API answered with: this client's address and timeout,
        the team's slug and the team's own credentials. It sends through
        this client's transport unless handed another.
        """
        return Client(
            Options(
                base_url=self._options.base_url,
                team=team.slug,
                api_key=team.api_key,
                api_secret=team.api_secret,
                timeout=self._options.timeout,
            ),
            transport or self._transport,
        )
