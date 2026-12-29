# ödemehub Python SDK

ödemehub ödeme geçidini kendi uygulamanızdan kullanmak için Python istemcisi. Kart çekmek, 3D ödeme başlatmak, sipariş, abonelik ve ödeme linki açmak, kart saklamak, iade ve iptal yapmak, taksit sormak, banka hesabı hareketlerini okumak, POS cihazına satış göndermek: hepsi burada.

İstemci her isteği gizli anahtarınızla imzalar, gelen her yanıtın imzasını doğrular. Siz imza, başlık ya da JSON ayrıntılarıyla uğraşmazsınız. Her uç nokta için bir metot vardır ve adı uç noktanın adıdır: `create-order` için `create_order()`, `retrieve-saved-cards` için `retrieve_saved_cards()`. Yalnızca standart kütüphaneyi kullanır; kurulacak başka paket yoktur. Tip ipuçları pakettedir.

Uç noktaların, alanların ve akışların ayrıntılı anlatımı geliştirici dokümantasyonundadır: [dev.odemehub.com](https://dev.odemehub.com/).

## Kurulum

Python 3.10 ve üzeri gerekir.

```bash
pip install odemehub
```

## Yapılandırma

Üç bilgi gerekir. Hepsi paneldeki **Entegrasyon** sayfasındadır: Çalışma Alanı Kimliğiniz, API anahtarı ve gizli anahtar.

Entegrasyonu sandbox'ta (`https://sandbox.odemehub.com`) geliştirin; sandbox'ta hesap açın ve bilgileri oradaki panelden alın. Canlıya çıkarken `app.odemehub.com` üzerinde açtığınız hesabın bilgileriyle `base_url`'i `https://app.odemehub.com` yapın.

```python
import os

from odemehub import Client, Options

client = Client(Options(
    base_url="https://sandbox.odemehub.com",
    team="1000000001",                                     # Çalışma Alanı Kimliği
    api_key=os.environ["ODEMEHUB_API_KEY"],
    api_secret=os.environ["ODEMEHUB_API_SECRET"],
))
```

Gizli anahtar hiçbir zaman tel üzerinden gitmez; yalnızca imza üretmekte ve doğrulamakta kullanılır. Anahtarları kodun içine yazmayın, ortam değişkeninde tutun.

Geçit hiçbir yerde veritabanı numarası kullanmaz: ödeme hesabı, işlem, sipariş, abonelik, link, link ödemesi, kayıtlı kart, banka hesabı, banka hareketi, POS satışı ve POS cihazı her zaman token'ıyla anılır. `reference` sizin kendi numaranızdır ve tekil değildir; bir kaydı her zaman token'ı adlandırır.

İstek bir dakika içinde yanıt almazsa kesilir; süreyi `Options(timeout=...)` (saniye) ile değiştirebilirsiniz. İstekler standart kütüphanenin `urllib`'iyle gider; `requests` ya da `httpx` kullanmak isterseniz `send(method, url, headers, body, timeout)` metodu olan bir nesneyi `Client(options, transport=...)` ile verebilirsiniz. Bütün istekler JSON gövdeli POST'tur.

İstekler `odemehub.request` modülündeki değişmez nesnelerdir ve alanları yalnızca adla verilir. Tekil bir kaydı adlandıran alan her istekte `token`'dır (`RetrieveOrders(token=...)`, `RefundPayment(token=...)`). İsteğe bağlı bir alanı vermezseniz gövdeye hiç yazılmaz. Alanları SDK doğrulamaz; her kuralı geçit uygular ve reddettiğini `ValidationError` ile alan alan söyler. Kart numarası ve güvenlik kodu `repr()` çıktısına hiç girmez, böylece kart nesnesi yanlışlıkla loglansa da kart bilgisi görünmez.

## Sabit değerler

Para birimi, dönem, durumlar, kart şeması ve tipi gibi sabit kümeler `odemehub.enums` modülündedir ve `str` tabanlı `Enum`'dur: `Currency`, `Period`, `OrderStatus`, `SubscriptionStatus`, `LinkPaymentStatus`, `TransactionStatus`, `PaymentStatus`, `SecurityType`, `RefundType`, `CardScheme`, `CardType`, `WebhookEvent`, `AmountType`, `CurrencyType`, `TaxMode`, `POSSaleStatus`, `POSPaymentType`. Bir üye geçidin gönderdiği metnin kendisidir ve ona eşittir (`TransactionStatus.SUCCESSFUL == "successful"`).

İsteklerde bu alanlar üyeyle verilir (`currency=Currency.USD`, `period=Period.MONTHLY`). Yanıtlarda okunan değer üyeye çevrilir; geçit bu sürümün bilmediği yeni bir değer gönderirse SDK çökmez, değer geldiği gibi düz metin olarak kalır.

## İmza

Her istek üç başlıkla gider: `X-Api-Key`, `X-Timestamp` (Unix saniye) ve `X-Signature`. İmza, `"{timestamp}\n{METHOD}\n{path}\n{body}"` metni üzerinden gizli anahtarla alınan HMAC-SHA256'nın küçük harfli hex halidir. `path` adresin sorgu dizesiz yolu (`/api/1000000001/gateway/regular-payment`), `body` gönderilen JSON'ın kendisidir. Bütün uç noktalar POST'tur. Zaman damgası sunucu saatinden 5 dakikadan uzak olamaz. Geçit her yanıtı aynı yöntemle imzalar; istemci yanıtı isteğin metodu ve yoluyla, yanıtın kendi `X-Timestamp` değeriyle doğrular.

```python
import hashlib
import hmac

text = f"{timestamp}\n{method}\n{path}\n".encode() + body
hmac.new(api_secret.encode(), text, hashlib.sha256).hexdigest()
```

Test vektörü: `secret_test` anahtarıyla, `1700000000` anında, `/api/1000000001/gateway/regular-payment` yoluna `{"a":1}` gövdesiyle yapılan `POST` isteğinin imzası `4d6225c9dd46837418b40dd8140d76a24cd7520d81ff3b280bf98da8da6a8771`'dir. Aynı hesap `odemehub.Signature` sınıfındadır.

## Karttan doğrudan çekim

Müşteri hiçbir yere gitmez. Başarılı yanıt, paranın alındığı anlamına gelir.

```python
from odemehub.request import Address, Card, PaymentCustomer, RegularPayment

customer = PaymentCustomer(
    reference="musteri-88",            # sizdeki müşteri anahtarı; kart saklanacaksa zorunlu
    billing_address=Address(           # kişi alanları zorunlu (Varsayılan Ödeyen açıksa eksik olabilir)
        firstname="Ahmet", lastname="Yılmaz",
        email="ahmet@ornek.com", phone="05551112233",
        address="Kızılırmak Mah. Dumlupınar Blv. No:3",
        district="Çankaya", province="Ankara", country="TR",
    ),
)

card = Card(
    holder_name="AHMET YILMAZ",
    number="5400360000000003",
    expiry_month="12", expiry_year="2030",
    security_code="000",
    should_save=True,                  # isteğe bağlı: başarılı ödemeden sonra kartı sakla
)

payment = client.regular_payment(RegularPayment(
    reference="SIP-10231",     # sizdeki referans; en az bir rakam içermeli
    amount="450.00",
    installment_number=1,
    ip=request.remote_addr,
    customer=customer,
    card=card,
))

if payment.result.successful:
    payment.transaction.token          # iade ve iptalde ödeme bununla adlandırılır
    payment.transaction.payment_status # PaymentStatus.PAID
    payment.saved_card                 # should_save verildiyse ve kart saklandıysa
```

Reddedilen ödeme de bir sonuçtur: `result.successful` `False`, `result.message` neden. Yalnızca geçit isteğin kendisini reddederse (hatalı alan, yetki, hız sınırı) hata fırlatılır.

Yanıtın `transaction` alanı ödemeyi bütünüyle söyler: `token`, `reference`, `status`, `payment_status`, `security_type`, `amount`, `base_amount`, `currency`, `installment_number`, `is_test`, `created_at`. `customer` ödemenin dondurduğu müşteridir (`reference` ve `billing_address`).

Faturada şirket adı gerekiyorsa `company_title`, `tax_number` ve `tax_office` fatura adresine üçü birlikte verilir.

Kayıtlı kartla ödemede `card` yerine `saved_card_token` verilir; ödeme kartın saklandığı hesaptan geçer, `payment_provider_token` gönderilmez. Kart hangi müşteri referansıyla saklandıysa ödeme de aynı referansı taşımalıdır.

Ödeme ve kart saklama müşteriyi `PaymentCustomer` ile alır: yalnızca `reference` ve `billing_address`. Gönderim adresi sipariş ve aboneliğe aittir; onlar `Customer` alır.

**Varsayılan Ödeyen.** Panelde **Ödeme Ayarları → Varsayılan Ödeyen** açıksa fatura adresinin alanlarını eksik bırakabilir, `billing_address`'i hiç vermeyebilirsiniz; ödemede `customer` da verilmeyebilir. Verilmeyen alanlar gövdeye yazılmaz, ödeme sağlayıcısına varsayılan ödeyenin bilgisiyle gider. Kart saklarken `customer.reference` yine zorunludur. Ayar kapalıyken kişi alanları zorunludur; eksik istek 422 (`ValidationError`) alır.

**Yurt dışı adres.** `country` `TR` değilse `province` şehirdir, `district` eyalet / bölgedir ve verilmeyebilir. `postal_code` her ülkede isteğe bağlıdır. Türkiye'de `district` zorunludur.

**Müşteriler.** `customer.reference` gönderdiğiniz ödeme başarılı olunca geçit müşteriyi o referansla çalışma alanınızın müşteri listesine yazar ya da günceller; başarısız ödeme müşteriye dokunmaz. Referans göndermezseniz ödeme yine alınır ama müşteri kaydedilmez ve kart saklanamaz. Saklanan kart müşteriye bağlanır; müşterinin son ödeme yaptığı kart varsayılan kartı olur.

Tutarlar nokta ayraçlı ve en çok iki ondalıklı metindir: `"100"`, `"100.1"`, `"100.10"`. İmzalanıp gönderildiği gibi kalır, yolda yuvarlanmaz. Para birimi `Currency` ile verilir (`currency=Currency.USD`), boş bırakılırsa TRY'dir. Kart numarası gruplar arasında boşlukla da gönderilebilir.

## 3D ödeme

Siz ödemeyi başlatırsınız, müşteri bankasına gider, banka müşteriyi sizin adresinize geri yollar.

```python
from odemehub.request import SecurePayment

payment = client.secure_payment(SecurePayment(
    reference="SIP-10232",
    amount="450.00",
    installment_number=1,
    ip=request.remote_addr,
    customer=customer,
    callback_url="https://magazam.com/odeme/donus",
    card=card,
))

if payment.redirect_url is not None:
    return redirect(payment.redirect_url)              # müşteriyi bankaya gönderin
```

Başarılı yanıt ödeme alındı demek değildir; müşterinin gideceği adres hazır demektir. Adres 15 dakika geçerlidir ve bir kez açılır; süresinde açılmayan ödeme `expired` olur.

Banka işini bitirince müşterinin tarayıcısı `callback_url` adresinize şu alanları POST eder: `transaction_token`, `reference`, `successful` (`1`/`0`). Bu POST imzasızdır ve müşterinin tarayıcısından gelir; yalnızca ipucudur. Sonucu kendi imzalı bağlantınızdan sorun:

```python
from odemehub.request import RetrievePayments

@app.post("/odeme/donus")
def odeme_donus():
    payments = client.retrieve_payments(RetrievePayments(token=request.form["transaction_token"])).payments

    if payments and payments[0].is_successful():
        ...  # siparişi ödendi olarak işaretleyin
```

Başkasının işlemini sorarsanız liste boş döner.

Canlıda `callback_url`, `success_url` ve `cancel_url` internetten erişilebilen https adresleri olmalıdır. Sandbox'ta her http ya da https adresi geçer; geliştirirken dönüş adresi olarak `http://localhost` ya da `.test` adresi kullanabilirsiniz.

## Sipariş

Kart sizde sorulmaz. Siparişi açarsınız, geçit kendi ödeme sayfasının adresini döner, müşteri orada öder. Tutar gönderilmez: geçit kalemleri ve ödeyenin panelinizdeki listeden seçtiği gönderim yöntemini toplar. Birim tutarlar KDV dahildir.

```python
from odemehub.request import CreateOrder, Item, MaxInstallments

answer = client.create_order(CreateOrder(
    reference="SIP-10233",
    success_url="https://magazam.com/odeme/donus",
    items=[
        Item(name="Kulaklık", unit_amount="1200.00", quantity=1, tax_rate="20", reference="SKU-1", save_as_product=True),
    ],
    customer=customer,                   # bilinen kadarı; kalanı sayfada sorulur. Hiç verilmeyebilir.
    requires_shipping=True,              # ödeyen adresini ve gönderim yöntemini sayfada seçer
    cancel_url="https://magazam.com/sepet",
    emails_customer=True,                # ödeme tamamlanınca fatura adresindeki e-postaya bilgilendirme gider
    max_installments=MaxInstallments(individual=6, commercial=1),  # bireysel kartta en çok 6 taksit, ticari kartta tek çekim
))

answer.order.checkout_url      # müşteriyi buraya gönderin
answer.order.amount            # geçidin hesapladığı toplam
```

Müşteri istediğiniz kadarıyla verilir: yalnız `reference`, fatura adresi (`billing_address`), gönderim adresi (`shipping_address`) ya da hiçbiri. Gönderim adresi yalnızca kişi alanlarını (posta kodu dahil) alır; `company_title`, `tax_number` ya da `tax_office` içeren gönderim adresi 422 (`ValidationError`) ile reddedilir. Verilmeyenler ödeme sayfasında sorulur. Referans verilmezse ödeyen müşteri listenize yazılmaz. `save_as_product=True` olan kalem referansıyla ürün listenize yazılır (referans zorunlu). Gönderim yöntemleri istekte gönderilmez: panelinizdeki **Gönderim Yöntemleri** listesinden ödeyenin adresine uyanlar sunulur.

**Müşteri kilidi.** `locks_customer=True` gönderilirse ödeme sayfası müşteri bilgisi sormaz; gönderdiğiniz müşteriyi değiştirilemez şekilde gösterir ve ödemeyi onunla alır. Bu durumda fatura adresi eksiksiz olmalıdır; `requires_shipping=True` ise gönderim adresi de (gönderilmezse fatura adresi kullanılır). Eksik alan varsa geçit `ValidationError` ile reddeder.

**Taksit sınırı.** `max_installments` ödeme sayfasında sunulacak en yüksek taksit sayısını bireysel (`individual`) ve ticari (`commercial`) kart için ayrı ayrı sınırlar: her biri 1–12, `1` yalnızca tek çekim, `None` o kart tipinde sınır yok. Sipariş, abonelik ve ödeme linkinde (`Create*` / `Update*`) aynı şekilde gönderilir. Güncellemede gönderilen sınır öncekinin yerini alır, gönderilmezse değişmez; `MaxInstallments()` (ikisi de `None`) sınırı kaldırır. Yanıttaki `max_installments` (`response.MaxInstallments`; `Order`, `Subscription`, `PaymentLink`) sınır yoksa `None`'dır.

Yanıttaki `order` siparişi bütünüyle taşır (müşteri hem `answer.customer`'da hem `answer.order.customer`'dadır): `token`, `reference`, `description`, `payment_provider_token`, `status` (`open` / `paid`), `requires_shipping`, `locks_customer`, `emails_customer`, `max_installments`, `items`, seçilen `shipping_method`, `subtotal`, `shipping_amount`, `tax_amount`, `amount`, `currency`, `discount`, `is_test`, `created_at`, `checkout_url` (ödenince `None`), ödeyen işlem `transaction` (açıkken `None`) ve `customer`.

**Kupon.** API'de kupon alanı yoktur; ödeyen kodu ödeme sayfasında girer. Kupon kullanıldıysa yanıtta `discount` (`Discount`: `code`, `amount`) gelir, yoksa `None`'dır. Siparişin `subtotal`, `tax_amount` ve `amount` değerleri indirim düşülmüş hâlidir; kupon gönderim ücretinden düşülmez.

Ödendiğinde müşteri `success_url` adresinize 3D dönüşüyle aynı alanlarla POST edilir; `retrieve_orders()` kesin sonucu verir.

```python
from odemehub.request import RetrieveOrders, UpdateOrder

order = client.retrieve_orders(RetrieveOrders(token=token)).orders[0]
order.is_paid()
order.transaction.token if order.transaction else None
order.customer.reference if order.customer else None

# Açık siparişte yalnızca gönderilen alanlar değişir; kalemler gönderilirse tamamı yenilenir.
client.update_order(UpdateOrder(token=token, description="Hediye paketi", clear=["cancel_url"]))
```

Bir alanı vermemek onu olduğu gibi bırakır; boşaltmak için adını `clear` listesine yazın.

Bir sipariş, abonelik ya da ödeme linki en çok 100 kalem taşır; fazlası 422 (`ValidationError`) alır.

`create_*` her çağrıda yeni bir kayıt ve yeni bir token açar; aynı `reference` daha önce gönderilmiş olsa da eski kayıt değişmez ve istek reddedilmez. Bu yüzden her `create_*` yanıtındaki token'ı saklayın: kaydı sorgularken ve değiştirirken onu kullanırsınız. Var olan kayıt `update_*` ile değişir. Ödenmiş sipariş değişmez. Ödeme sayfasında son 15 dakika içinde başlamış bir ödeme varken `update_order` ve `update_subscription` `token` alanında reddedilir; link güncellemesini bekleyen ödeme engellemez.

## Ödeme linki

Link, elinde olan herkesin ödeyebileceği bir sayfadır; kapatılana ya da son gününe kadar tekrar tekrar ödenir. Müşterisi yoktur.

```python
from odemehub.enums import Currency
from odemehub.request import CreatePaymentLink, Item, RetrievePaymentLinks, UpdatePaymentLink

answer = client.create_payment_link(CreatePaymentLink(
    items=[Item(name="Kulaklık", unit_amount="1200.00", quantity=1, tax_rate="20")],
    currency=Currency.TRY,
    reference="LNK-1",                  # boş bırakılırsa geçit LINK{n} üretir; tekil değildir
    expires_at="2026-12-31",            # çalışma alanının saat dilimine göre son gün
    emails_customer=True,               # ödeme tamamlanınca ödeyene, sayfada verdiği adrese e-posta gider
))

link = answer.payment_link
link.token                              # saklayın: link bununla sorulur ve değiştirilir
link.checkout_url                       # linkin kendisi; ödenemezken None
link.expires_at                         # son an, UTC ISO 8601

detail = client.retrieve_payment_links(RetrievePaymentLinks(token=link.token)).payment_links[0]
detail.transactions_count               # linkteki bütün ödeme denemeleri
detail.transactions                     # son 50 deneme, yeniden eskiye
detail.successful()                     # bunlardan başarılı olanlar

client.update_payment_link(UpdatePaymentLink(token=link.token, is_active=False))
```

`is_active` linkin şu an ödeme alıp almadığını (açık ve süresi dolmamış), `is_test` ödemelerinin test ortamında alındığını söyler. Panelden açtığınız linkler de aynı uçlarla bulunur. Linkle ödeyen kişi müşteri listenize yazılmaz ve kartı saklanmaz. Süresi geçmiş link yalnızca yeni bir `expires_at` ile yeniden açılır.

**Tutar tipleri.** `amount_type` (`AmountType`) linkin neyi tahsil ettiğini söyler:

| Tip | Ödeyen ne öder |
| --- | --- |
| `FIXED` (varsayılan) | Kalemlerin toplamını; `items` zorunlu |
| `CUSTOM` | Kendi yazdığı tutarı |
| `PREDEFINED` | `predefined_amounts` içinden seçtiğini (en çok 10) |
| `PREDEFINED_AND_CUSTOM` | Hazır tutarlardan birini ya da kendi yazdığını |

Ödeyenin seçtiği tiplerde `items` gönderilmez (gönderilirse yok sayılır), `item_name` zorunludur: ödeme bu adla tek kalem olarak yazılır. `tax_rate` bu tutara uygulanır; `tax_mode` (`TaxMode`) vergi tutarın içinde mi (`INCLUSIVE`, varsayılan) yoksa üstüne mi eklenecek (`EXCLUSIVE`) söyler. Bu tiplerde yanıttaki `subtotal`, `tax_amount` ve `amount` `None`'dır; ödenen tutar link ödemesindedir.

**Para birimi seçimi.** `currency_type=CurrencyType.SELECTABLE` ile ödeyen para birimini seçer; `currencies` ödeyenin `currency` dışında seçebileceklerini verir. Yanıttaki `currencies` `currency` dahil listedir, `FIXED`'de `None`'dır.

```python
from odemehub.enums import AmountType, Currency, CurrencyType

answer = client.create_payment_link(CreatePaymentLink(
    amount_type=AmountType.PREDEFINED_AND_CUSTOM,
    item_name="Bağış",
    predefined_amounts=["100.00", "250.00", "500.00"],
    tax_rate="0",
    currency=Currency.TRY,
    currency_type=CurrencyType.SELECTABLE,
    currencies=[Currency.USD, Currency.EUR],
))

answer.payment_link.amount              # None: tutarı ödeyen seçer
```

Güncellemede `clear` listesi `description`, `payment_provider_token`, `expires_at`, `item_name`, `predefined_amounts`, `tax_rate` ve `currencies` alanlarını boşaltabilir. Yalnızca `token` verilip değiştirilecek hiçbir alan gönderilmezse geçit 422 döner. Ödeyenin seçtiği tipten `FIXED`'e dönen link kalem göndermek zorundadır.

**Link ödemeleri.** Linkte kimin ne ödediği `retrieve_link_payments()` ile okunur. Her ödeme yapıldığında geçit bir link ödemesi (`LinkPayment`) açar; referansı geçidin verdiği `LINKPAY{n}`'dir.

```python
from odemehub.request import RetrieveLinkPayments

payments = client.retrieve_link_payments(RetrieveLinkPayments(created_from="2026-09-26", created_to="2026-10-02"))

for link_payment in payments.link_payments:
    link_payment.payment_link.token     # hangi link
    link_payment.status                 # LinkPaymentStatus.OPEN ya da PAID
    link_payment.amount                 # ödenen tutar, indirim düşülmüş
    link_payment.currency               # ödenen para birimi
    link_payment.discount               # ödeyen kupon girdiyse Discount, yoksa None
    link_payment.customer.billing_address if link_payment.customer else None
    link_payment.transaction.token if link_payment.transaction else None   # iade ve iptal bununla

payments.paid()                         # ödenmiş olanlar
```

`LinkPayment` alanları: `token`, `reference`, `payment_link` (`token`, `reference`), `payment_provider_token`, `status`, `items` (görselsiz), `subtotal`, `tax_amount`, `amount`, `discount`, `currency`, `customer` (yalnız `billing_address`, müşteri referansı yoktur; yoksa `None`), `is_test`, `created_at` ve ödeyen işlem `transaction` (`token`, `reference`, `payment_status`; açıkken `None`).

## Abonelik

İlk yenileme ödeme sayfasında ödenir ve kart orada müşteriye saklanır; sonrakiler müşterinin varsayılan kartından çekilir. Müşteri referansı zorunludur. Hesap kart saklamalı ve 3D ödeme almalıdır.

```python
from odemehub.enums import Period, SubscriptionStatus
from odemehub.request import CreateSubscription, Item, RetrieveSubscriptions, UpdateSubscription

answer = client.create_subscription(CreateSubscription(
    reference="ABO-1",
    period=Period.MONTHLY,              # DAILY | WEEKLY | MONTHLY | ANNUALLY
    success_url="https://magazam.com/abonelik/donus",
    items=[Item(name="Premium", unit_amount="99.90", quantity=1, tax_rate="20")],
    customer=customer,
    renewal_limit=12,                   # boş: iptale kadar
    emails_customer=True,               # her durum değişiminde fatura adresindeki e-postaya bilgilendirme gider
))

answer.subscription.checkout_url

current = client.retrieve_subscriptions(RetrieveSubscriptions(token=token)).subscriptions[0]
current.status                          # SubscriptionStatus.ACTIVE, PAST_DUE, ...
current.renewal.paid_at                 # içinde bulunulan yenileme
current.next_payment_at
current.customer.reference

# Dönem, kalemler, ödeme sayısı değişir; iptal de buradan:
client.update_subscription(UpdateSubscription(token=token, status=SubscriptionStatus.CANCELLED))
```

İlk ödeme alındıktan sonra yalnızca iptal (`status`), ödeme sayısı (`renewal_limit`), dönem (`period`) ve aynı kalemlerin birim fiyatı değişebilir; müşteri dahil başka bir alan gönderilirse geçit `ValidationError` ile reddeder. İptalde para iade edilmez; ödenmiş dönem sonuna kadar sürer, sonra abonelik biter. Ödenmiş dönem yoksa hemen `cancelled` olur.

`locks_customer` siparişteki gibi çalışır; yanıt da siparişteki gibi `requires_shipping`, `locks_customer` ve `emails_customer` taşır. `emails_customer` açıkken dönem ödemesi alınamazsa ödeme sayfasının bağlantısı doğrudan müşteriye gider, size ayrıca e-posta gelmez.

Ödeyen ilk ödemede kupon girdiyse `subscription.discount` (`code`, `amount`) dolu gelir; kupon yalnızca ilk ödemeye uygulanır. Aboneliğin kendi `subtotal`, `tax_amount` ve `amount` değerleri indirimsizdir; ilk ödemede çekilen tutar o yenilemenin `renewal.amount` değeridir.

## Kayıtlı kartlar

Kart ödeme sırasında (`should_save=True`) ya da ödemesiz saklanır; ikisinde de `customer.reference` zorunludur. Kart o müşteriye bağlanır ve müşteri referansıyla bulunur. Ödemesiz saklamada müşteri, sağlayıcı kartı kabul edince gönderdiğiniz bilgilerle listenize yazılır.

```python
from odemehub.request import CreateSavedCard, DeleteSavedCard, RetrieveSavedCards, UpdateSavedCard

saved = client.create_saved_card(CreateSavedCard(customer=customer, card=card))
saved.saved_card.token if saved.saved_card else None   # sağlayıcı saklamadıysa None, nedeni result.message

cards = client.retrieve_saved_cards(RetrieveSavedCards(reference="musteri-88"))   # müşterinin referansı
cards.default()                         # varsayılan kart, varsa
cards.saved_cards[0].customer.reference if cards.saved_cards else None

client.update_saved_card(UpdateSavedCard(token=card_token))   # varsayılan yap
client.delete_saved_card(DeleteSavedCard(token=card_token))
```

Ödemesiz saklamada güvenlik kodu yalnızca bunu isteyen sağlayıcılarda gerekir; `security_code` verilmezse gönderilmez. Kayıtlı kart yanıtlarında kartın yalnızca ilk haneleri ve son dördü vardır.

## İade ve iptal

Ödemenin token'ı yeter. İade, sağlayıcının kapattığı ödemeden kısmen ya da tamamen; iptal, henüz kapatılmamış ödemenin tamamı.

```python
from odemehub.request import CancelPayment, RefundPayment

refund = client.refund_payment(RefundPayment(token=token, amount="50.00"))  # tutar boş: kalanın tamamı
refund.refund.amount if refund.refund else None    # gerçekten geri giden tutar

cancel = client.cancel_payment(CancelPayment(token=token))
```

Kur çevirisiyle çekilen ödemede iade tutarı çekilen para birimindedir.

## Kart sorgusu ve taksitler

Kartın ilk 6–8 hanesiyle bankası, tipi ve tutara göre taksit seçenekleri. Hiçbir şey çekilmez.

```python
from odemehub.request import RetrieveBin

bin = client.retrieve_bin(RetrieveBin(bin="415565", amount="1200.00"))

bin.issuer_name                         # Yapı Kredi
bin.scheme                              # visa
for installment in bin.installments:
    print(f"{installment.number} x {installment.amount} = {installment.total}")
```

Hesap vermezseniz taksitler ödemenin yönlendirileceği hesaptan gelir; böylece çekilen tutar gösterdiğinizle aynı olur. Taksit yalnızca TRY ödemelerde vardır; başka para biriminde liste boş döner. Taksitli satışta taksidin toplamını `amount`, sattığınız tutarı `base_amount` olarak gönderin. Sorgu başarısız dönerse satışı durdurmayın, tek çekimle devam edin.

## Banka hareketleri

Banka hesabınızı ekleyin, hesaba giren ve çıkan paraları okuyun. Uçlar **Banka Hareketleri** modülünü ister; modül kapalıysa `ForbiddenError` döner.

```python
from odemehub.request import (
    CreateBankAccount,
    DeleteBankAccount,
    RetrieveBankAccounts,
    RetrieveBankTransactions,
    UpdateBankAccount,
)

for bank in client.retrieve_banks().banks:
    bank.id                             # enpara
    [field.key for field in bank.fields]   # client_id, client_secret, access_token, refresh_token

added = client.create_bank_account(CreateBankAccount(
    provider="enpara",
    name="Enpara Vadesiz",
    iban="TR00 0000 0000 0000 0000 0000 00",   # boşluk ve küçük harf olabilir
    settings={
        "client_id": os.environ["ENPARA_CLIENT_ID"],
        "client_secret": os.environ["ENPARA_CLIENT_SECRET"],
        "access_token": os.environ["ENPARA_ACCESS_TOKEN"],
        "refresh_token": os.environ["ENPARA_REFRESH_TOKEN"],
    },
))

if added.bank_account is not None:
    account_token = added.bank_account.token   # saklayın: hareketler bununla sorulur
else:
    added.result.message                # banka kimlik bilgilerini reddetti, bankanın sözüyle

client.retrieve_bank_accounts()         # bütün hesaplar; RetrieveBankAccounts(tokens=[...]) ile seçilenler

page = client.retrieve_bank_transactions(RetrieveBankTransactions(
    bank_account_tokens=[account_token],
    created_from="2026-10-20", created_to="2026-10-26",   # boş: son 7 gün
))

for movement in page.bank_transactions:
    movement.booked_at                  # bankanın kayıt anı, UTC ISO 8601
    movement.amount                     # işaretli: "22164.96" giren, "-40.00" çıkan
    movement.description, movement.sender_description, movement.counterparty_iban

page.pagination.has_more()              # sonraki sayfa için page=page.pagination.page + 1

client.retrieve_bank_transactions(RetrieveBankTransactions(token=movement_token))   # tek hareket

client.update_bank_account(UpdateBankAccount(token=account_token, name="Ana hesap"))
client.delete_bank_account(DeleteBankAccount(token=account_token))
```

**Hesap eklemek.** Geçit hesabı eklemeden önce kimlik bilgileriyle bankaya bağlanıp IBAN'ı dener. Banka reddederse hata fırlatılmaz: `result.successful` `False`, `result.message` bankanın mesajı, `bank_account` `None` döner ve hesap eklenmez. `settings` anahtarları `retrieve_banks()`'in her banka için verdiği `fields` listesidir. IBAN boşlukları silinip büyük harfe çevrilir ve `TR` ile başlayan 26 karakter olmalıdır; aynı IBAN çalışma alanına bir kez eklenir. İkisi de 422 (`ValidationError`) ile reddedilir. Hesap eklenince son 7 günün hareketleri çekilir.

**Hesap.** `BankAccount`: `token`, `provider`, `name`, `iban`, `synced_at` (son okuma, UTC; henüz okunmadıysa `None`), `last_error` (son okuma neden başarısız oldu, bankanın sözüyle; yoksa `None`), `created_at`. Hesap yalnızca token'ıyla anılır; sizdeki bir referansı yoktur. Kimlik bilgileri hiçbir yanıtta dönmez ve `repr()` çıktısına girmez.

**Değiştirmek ve silmek.** `update_bank_account()` adı ve gönderilen kimlik bilgilerini değiştirir; gönderilmeyenler aynı kalır. Ne ad ne kimlik bilgisi gönderilirse 422 döner. Yeni kimlik bilgileri önce bankada denenir, banka reddederse hiçbir şey değişmez ve yanıt eklemedeki gibi `successful` `False` döner. Banka ve IBAN değişmez. `delete_bank_account()` hesabı ve ondan okunan bütün hareketleri siler; yanıtta yalnızca `bank_account_token` vardır. Bulunamayan token `NotFoundError` (404) alır.

**Hareketler.** `retrieve_bank_transactions()` bir ya da birden çok hesabın (en çok 50) hareketlerini sayfa sayfa, eskiden yeniye verir; birden çok hesabın hareketleri bankanın kayıt anına göre iç içe sıralanır. Tarihler çalışma alanının saat diliminde, iki uç dahil en çok 7 gündür ve bankanın kayıt günüdür; verilmezse son 7 gün. Sayfa `page` (1'den), boyutu `per_page` (en çok 250; `page` verilip `per_page` verilmezse 50, hiçbiri verilmezse 250); yanıtta `pagination` (`page`, `per_page`, `total`, `last_page`) gelir. `BankTransaction`: `token`, `bank_account_token`, `booked_at`, `value_date` (`YYYY-MM-DD` ya da `None`), `amount`, `currency`, `balance_after`, `description`, `sender_description`, `counterparty_iban`, `counterparty_tax_number`.

**Yeni hareketten haberdar olmak.** Yeni hareketi `bank_transaction.received` ve `bank_transaction.sent` [webhook'ları](#webhook) haber verir; bildirimdeki token `RetrieveBankTransactions(token=...)` ile sorulur (hesap ve gün verilmez).

Hareketler bankadan değil geçidin sakladığı kayıtlardan okunur. Geçit her hesabı saatte bir (ve panelden **Şimdi Güncelle** ile) bankadan çeker; veri en çok bir saat geride olabilir. Banka hareketleri için webhook yoktur.

## POS satışları

Satışı çalışma alanınızın POS cihazına gönderin; müşteri cihazda öder, cihaz fişi keser. Uçlar **Fiziksel POS** modülünü ister; modül kapalıysa `ForbiddenError` döner. POS cihazları yalnızca panelde (**POS Cihazları**) eklenir; cihaz için uç yoktur.

```python
from odemehub.enums import POSPaymentType, POSSaleStatus
from odemehub.request import AbandonPOSSale, CreatePOSSale, POSSaleItem, POSSalePayment, RetrievePOSSales

answer = client.create_pos_sale(CreatePOSSale(
    reference="SAT-1001",               # sizdeki referans; aynı satış için hep aynısı
    payment_type=POSPaymentType.CARD,   # CASH | CARD | SPLIT
    items=[
        POSSaleItem(name="Çay", quantity=2, unit_amount="50.00", tax_rate=20, discount_amount="10.00"),
        POSSaleItem(name="Simit", quantity=1, unit_amount="15.50", tax_rate=1),
    ],
    pos_device_token=device_token,      # boş: çalışma alanının varsayılan cihazı
))

sale = answer.pos_sale
sale.token                              # saklayın: satış bununla sorulur ve iptal edilir
sale.status                             # çoğunlukla POSSaleStatus.PENDING

sale = client.retrieve_pos_sales(RetrievePOSSales(token=sale.token)).pos_sales[0]
sale.status                             # POSSaleStatus.COMPLETED ...
sale.receipt_no, sale.authorization_code

# Parçalı ödeme: en çok bir nakit, 1–5 kart; toplam satışın tutarına eşit
client.create_pos_sale(CreatePOSSale(
    reference="SAT-1002",
    payment_type=POSPaymentType.SPLIT,
    payments=[
        POSSalePayment(type=POSPaymentType.CASH, amount="250.00"),
        POSSalePayment(type=POSPaymentType.CARD, amount="750.00"),
    ],
    items=[POSSaleItem(name="Ayakkabı", quantity=1, unit_amount="1000.00", tax_rate=20)],
))

# Tamamlanamayan satıştan vazgeçmek
abandoned = client.abandon_pos_sale(AbandonPOSSale(token=sale.token))
abandoned.result.successful             # False ise cihaz reddetti, neden result.message; satış değişmedi
```

**Satış göndermek.** Tutar gönderilmez: satışın tutarı kalemlerin toplamıdır (`quantity × unit_amount − discount_amount`). `unit_amount` KDV dahildir; `tax_rate` her kalemde zorunludur ve `0`, `1`, `10` ya da `20` olur; `discount_amount` kalemin tamamından düşülen indirimdir ve kalemin tutarından az olmalıdır. Kalem adı fişte ilk 40 karakteriyle yazılır. Bir satış 1–100 kalem taşır. `currency` yalnızca `Currency.TRY` olabilir; verilmezse TRY'dir. `payments` yalnızca `SPLIT`'te gönderilir (2–6 parça). `reference` en çok 64 karakterdir; yalnızca harf, rakam, `.`, `_` ve `-` içerir.

Geçit satışı kuyruğa alıp hemen yanıt verir; cihaz kartı bir dakika kadar bekler. Sonucu `retrieve_pos_sales()` ile sorun ya da `pos_sale.*` webhook'larını dinleyin. Çalışma alanında cihaz yoksa, cihaz başka bir satışı bekliyorsa ya da parçaların toplamı tutmuyorsa 422 (`ValidationError`) döner.

**Aynı referans iki kez çekmez.** Yanıtı alınamayan satışı aynı `reference` ile yeniden gönderin:

- satış sürüyor ya da tamamlandıysa aynı satış olduğu gibi döner;
- cihazda yarıda kaldıysa (kağıt bitti, parçalı satışın sıradaki kartı, fiş kesilmedi) aynı cihazda kaldığı yerden sürer; gövde öncekiyle aynı olmalıdır, değilse 422;
- geride bir şey bırakmadan başarısız olduysa ya da satıştan vazgeçildiyse yeni gövde ve cihazla baştan başlar;
- cihazda yarım belge bıraktıysa 422 döner; önce `abandon_pos_sale()` çağırın.

**Durumlar.** `POSSaleStatus`: `PENDING` kuyrukta, `PROCESSING` cihazda; `PRINTED` fiş kesildi ama Shopify siparişi henüz ödendi işaretlenmedi (yalnız Shopify POS); `COMPLETED` bitti; `UNPRINTED` para alındı ama fiş kesilmedi (aynı referansı yeniden gönderin, fiş kesilir); `FAILED` hiçbir şey alınmadı ya da yarıda kaldı (yeniden gönderin ya da vazgeçin); `ABANDONED` satıştan vazgeçildi; `REFUNDED` tamamlandıktan sonra iade edildi.

**Vazgeçmek.** `abandon_pos_sale()` yalnızca API ile gönderilmiş ve `FAILED` durumundaki satıştan vazgeçer; diğerleri 422 alır, çalışma alanınızın olmayan satış `NotFoundError` (404). Shopify POS satışından Shopify POS'ta vazgeçilir. Cihaz adımı reddederse hata fırlatılmaz: `result.successful` `False`, `result.message` neden, satış değişmez. Parçalı satış kartlarını her çağrıda bir kart olmak üzere geri verir: `pos_sale.status` hâlâ `FAILED` iken yeniden çağırın; `ABANDONED` olunca biter.

**Sorgu.** `retrieve_pos_sales()` (`RetrievePOSSales`) diğer sorgular gibi `token`, `reference` ya da `created_from` / `created_to` ile, sayfalı ve eskiden yeniye çalışır (bkz. [Sorgulama](#sorgulama)). Shopify POS satışları da listededir; onların `reference`'ı `None`, `shopify_order`'ı (`ShopifyOrder`: `id`, `name`) doludur.

**Satış.** `POSSale`: `token`, `reference`, `shopify_order`, `status`, `amount`, `currency`, `payment_type`, `payments` (`POSSalePayment`: `type`, `amount`, `authorization_code`, `scheme`, `last_four_digit`, `paid_at`, `cancelled_at`), `items` (`POSSaleItem`: `name`, `quantity`, `unit_amount`, `tax_rate`, `discount_amount`), `pos_device` (`POSSaleDevice`: `token`, `name`), `receipt_no`, `authorization_code`, `scheme` (ödenen kartın şeması, `CardScheme`), `last_four_digit` (son dört hanesi), `error_code` (ör. `ERR_NO_PAPER`), `error_message`, `is_test`, `completed_at`, `created_at`. `create_pos_sale()` ve `abandon_pos_sale()` `POSSaleDetails` (`result`, `pos_sale`), `retrieve_pos_sales()` `POSSaleList` (`result`, `created_from`, `created_to`, `pagination`, `pos_sales`) döner.

## Sorgulama

Her kaynak tek bir `retrieve_*` metoduyla sorulur ve yanıt her zaman bir listedir (eskiden yeniye); eşleşen yoksa boş liste döner. Kayıt üç yoldan biriyle adlandırılır: `token`, sizdeki `reference` ya da açıldığı günler (`created_from` / `created_to`). Aralık en çok 7 gündür ve çalışma alanının saat dilimindedir; hiçbiri verilmezse son 7 gün.

```python
from odemehub.request import RetrievePayments

# Yanıtı alınamayan bir ödemenin akıbeti: referanstaki bütün denemeler
client.retrieve_payments(RetrievePayments(reference="SIP-10231"))

# Belli günlerdeki bütün denemeler, reddedilenler dahil, durumu ve tutarıyla
payments = client.retrieve_payments(RetrievePayments(created_from="2026-09-26", created_to="2026-10-02"))

for transaction in payments.payments:
    transaction.status                  # TransactionStatus; TIMEOUT: sağlayıcı yanıt vermedi
    transaction.is_finished()           # SUCCESSFUL, FAILED ya da EXPIRED
    transaction.payment_status          # PaymentStatus: PAID, REFUNDED, PARTIALLY_REFUNDED...
    transaction.order_token             # ödeme sayfasından geldiyse sipariş, link ya da abonelik token'ı
    transaction.link_payment_token      # linkte alınan ödemede payment_link_token ile birlikte link ödemesinin token'ı

client.retrieve_payments()              # son 7 gün
```

Aynısı `retrieve_orders()` (`RetrieveOrders`), `retrieve_subscriptions()` (`RetrieveSubscriptions`), `retrieve_payment_links()` (`RetrievePaymentLinks`), `retrieve_link_payments()` (`RetrieveLinkPayments`; `reference` geçidin verdiği `LINKPAY{n}`'dir) `retrieve_saved_cards()` (`RetrieveSavedCards`; `reference` müşterinin referansıdır) ve `retrieve_pos_sales()` (`RetrievePOSSales`) için de geçerlidir. Sipariş ve abonelik listelerinde her kayıt kendi `customer` bilgisini taşır. Banka hesapları ve hareketleri bu kalıbın dışındadır: `retrieve_bank_accounts()` token listesiyle ya da boş sorulur, `retrieve_bank_transactions()` hareketin kendi token'ıyla ya da hesap token'larıyla sorulur (bkz. [Banka hareketleri](#banka-hareketleri)).

**Sayfalama.** Bütün sorgular (banka hareketleri dahil, banka hesapları hariç) her zaman sayfalıdır: liste yalnızca o sayfanın kayıtlarını taşır ve yanıtta her zaman `pagination` (`Pagination`: `page`, `per_page`, `total`, `last_page`, `has_more()`) gelir; sıralama değişmez. İsteğe bağlı `page` (1'den) ve `per_page` (en çok 250) filtrelerle birlikte verilebilir. `page` verilip `per_page` verilmezse sayfa 50 kayıttır; ikisi de verilmezse ilk 250 kayıt döner. Yoğun bir çalışma alanında 7 gün binlerce kayıt olabilir; `pagination.total` 250'yi aşıyorsa sayfa sayfa dolaşın.

```python
from odemehub.request import RetrievePayments

page = 1

while True:
    answer = client.retrieve_payments(RetrievePayments(created_from="2026-09-26", created_to="2026-10-02", page=page, per_page=250))

    for transaction in answer.payments:
        ...

    if answer.pagination is None or not answer.pagination.has_more():
        break

    page += 1
```

## Webhook

Sipariş ödendiğinde, link ödemesi alındığında, abonelik durum değiştirdiğinde, API ödemesi bittiğinde, bir ödeme iade ya da iptal edildiğinde, POS satışı tamamlandığında, başarısız olduğunda ya da satıştan vazgeçildiğinde ve banka hesabına para girdiğinde ya da hesaptan çıktığında geçit imzalı JSON POST eder. Adresler kodda verilmez; panelde **Ödeme Ayarları → Webhook** sayfasında tanımlanır. Bir adres birden çok olayı dinleyebilir; **Tüm olaylar** seçilirse her olay o adrese gelir. Aynı olay birden çok adreste seçilirse bildirim her adrese ayrı gider.

| Kaynak | Olaylar |
| --- | --- |
| Sipariş | `order.paid`, `order.payment_refunded`, `order.payment_cancelled` |
| Ödeme linki | `payment_link.paid`, `payment_link.payment_refunded`, `payment_link.payment_cancelled` |
| Abonelik | `subscription.active`, `subscription.past_due`, `subscription.cancelled`, `subscription.ended`, `subscription.completed`, `subscription.payment_refunded`, `subscription.payment_cancelled` |
| API ödemesi | `transaction.successful`, `transaction.failed`, `transaction.expired`, `transaction.payment_refunded`, `transaction.payment_cancelled` |
| POS satışı | `pos_sale.completed`, `pos_sale.failed`, `pos_sale.abandoned` |
| Banka hareketi | `bank_transaction.received` (gelen para), `bank_transaction.sent` (giden para) |

Sipariş, link ya da abonelikte alınan ödeme için `transaction.*` gelmez; o kaynağın kendi olayı gelir.

`pos_sale.*` olayları **Fiziksel POS** modülünü ister ve hem API'den gönderilen hem Shopify POS satışları için gelir; gövdede `transaction` yoktur, yalnızca satışın token'ı (`webhook.pos_sale_token`) vardır. Yeniden denenip yine başarısız olan satış `pos_sale.failed`'ı yeniden gönderir; `PENDING`, `PROCESSING`, `PRINTED` ve `UNPRINTED` için bildirim gelmez.

`bank_transaction.*` olayları **Banka Hareketleri** modülünü ister. Geçit hareketi bankadan okuduğunda gelir; her hesap saatte bir okunur. Hesap eklenirken okunan son 7 günün hareketleri için gelmez. Gövde yalnızca hareketin token'ını (`webhook.bank_transaction_token`) taşır; tutarı ve karşı tarafı `retrieve_bank_transactions()` verir.

**Webhook nihai sonuç değildir.** Gövde yalnızca kaynağın token'ını (para hareketi varsa yanında ödemenin token'ını; `payment_link.*` olaylarında ayrıca link ödemesinin token'ını) taşır; `discount` gibi ayrıntılar gövdede yoktur. Kararı, token ile geçide sorduğunuz yanıta göre verin ve yanıtı kendi kaydınızla (referans, tutar, durum) karşılaştırın. Gövdeyi **ham** okuyun; ayrıştırıp yeniden yazarsanız imza tutmaz.

```python
from odemehub import SignatureError
from odemehub.request import RetrieveBankTransactions, RetrieveLinkPayments, RetrieveOrders, RetrievePayments, RetrievePOSSales, RetrieveSubscriptions

@app.post("/odemehub/webhook")
def webhook():
    try:
        webhook = client.webhook(
            request.method,
            request.path,
            request.get_data(),
            request.headers.get("X-Timestamp"),
            request.headers.get("X-Signature"),
        )
    except SignatureError:
        return "", 401

    webhook.id      # aynı bildirim tekrar gelebilir; bununla ayıklayın
    webhook.event   # WebhookEvent.ORDER_PAID ...

    if webhook.order_token is not None:
        order = client.retrieve_orders(RetrieveOrders(token=webhook.order_token)).orders[0]
        order.status                          # OrderStatus.PAID
        order.transaction.payment_status      # PaymentStatus.REFUNDED ...
    elif webhook.link_payment_token is not None:  # payment_link.*
        link_payment = client.retrieve_link_payments(RetrieveLinkPayments(token=webhook.link_payment_token)).link_payments[0]
        link_payment.payment_link.token       # webhook.payment_link_token ile aynı
        link_payment.status                   # LinkPaymentStatus.PAID
        link_payment.transaction.payment_status if link_payment.transaction else None   # PaymentStatus.REFUNDED ...
    elif webhook.subscription_token is not None:
        subscription = client.retrieve_subscriptions(RetrieveSubscriptions(token=webhook.subscription_token)).subscriptions[0]
    elif webhook.transaction_token is not None:   # transaction.*
        transaction = client.retrieve_payments(RetrievePayments(token=webhook.transaction_token)).payments[0]
    elif webhook.pos_sale_token is not None:      # pos_sale.*
        pos_sale = client.retrieve_pos_sales(RetrievePOSSales(token=webhook.pos_sale_token)).pos_sales[0]
        pos_sale.status                       # POSSaleStatus.COMPLETED ...
    elif webhook.bank_transaction_token is not None:   # bank_transaction.*
        movement = client.retrieve_bank_transactions(RetrieveBankTransactions(token=webhook.bank_transaction_token)).bank_transactions[0]
        movement.amount                       # "22164.96" giren, "-40.00" çıkan

    return "", 204
```

Sipariş, abonelik ve link olaylarında para hareketi varsa `transaction_token` da gelir; `retrieve_payments()` yanıtındaki `order_token` / `payment_link_token` / `link_payment_token` / `subscription_token` ödemenin gerçekten o kaynağa ait olduğunu gösterir. Yalnızca doğrulamak için `client.verify_webhook(...)` `bool` döner. Adres https ve herkese açık olmalıdır.

İlk gönderim olaydan 30 saniye sonra yapılır. Geçit 2xx yanıt alana kadar 60 sn, 5 dk, 15 dk ve 30 dk arayla toplam 5 kez dener; yönlendirmeleri izlemez. Adres panelden kapatılır ya da silinirse otomatik gönderimler durur. Denemeleri biten bildirim panelde ilgili kaydın sayfasından elle yeniden gönderilebilir; elle gönderim beklemeden, aynı `id` ve gövdeyle, bildirim kaydındaki adrese gider.

## İş ortakları

İş ortağı, kendi müşterileri için çalışma alanı açan ve onları kendi uygulamasından yöneten hesaptır. İki anahtar vardır: iş ortağının anahtarıyla (panelde **Ayarlar → İş Ortaklığı**) çalışma alanı açılır, sorulur, modülleri değiştirilir ve silinir; çalışma alanının içindeki her iş o alanın kendi anahtarıyla, bildiğiniz `Client` ile yapılır. `PartnerClient` istekleri `/api/partner/...` adresine aynı imzayla gönderir ve yanıtı iş ortağının gizli anahtarıyla doğrular; çalışma alanı adı verilmez.

```python
import os

from odemehub import PartnerClient, PartnerOptions
from odemehub.enums import WebhookEvent
from odemehub.request import (
    CreateLogo,
    CreatePaymentProvider,
    CreateTeam,
    CreateWebhookEndpoint,
    DeleteTeam,
    RetrieveTeams,
    UpdateCheckoutDesign,
    UpdateTeamModules,
)

partner = PartnerClient(PartnerOptions(
    base_url="https://sandbox.odemehub.com",
    api_key=os.environ["ODEMEHUB_PARTNER_API_KEY"],
    api_secret=os.environ["ODEMEHUB_PARTNER_API_SECRET"],
))

team = partner.create_team(CreateTeam(
    name="Örnek Mağaza",
    timezone="Europe/Istanbul",
    modules=["api", "orders", "payment_links"],   # sandbox'ta yok sayılır, hepsi açıktır
)).team

team.slug                 # Çalışma Alanı Kimliği; saklayın
team.api_key, team.api_secret   # çalışma alanının kendi anahtarları; saklayın
team.gateway_url, team.is_test, team.modules

client = partner.team_client(team)   # aynı base_url, team=slug, çalışma alanının anahtarları

provider = client.retrieve_providers().providers[0]
provider.id, [field.key for field in provider.fields]   # her ayar bir de test_ önekiyle gönderilir

account = client.create_payment_provider(CreatePaymentProvider(
    provider="iyzico",
    name="iyzico",
    settings={"test_api_key": "...", "test_api_secret": "..."},
)).payment_provider
account.token             # ödemelerde payment_provider_token

client.create_webhook_endpoint(CreateWebhookEndpoint(
    url="https://magaza.ornek.com/odemehub/webhook",
    events=[WebhookEvent.ORDER_PAID, WebhookEvent.TRANSACTION_SUCCESSFUL],
))

logo = client.create_logo(CreateLogo.from_bytes(open("logo.png", "rb").read()))   # JPG/PNG/WEBP, en çok 2 MB
client.update_checkout_design(UpdateCheckoutDesign(logo=logo.url, accent_color="#0f766e"))

partner.retrieve_teams(RetrieveTeams(page=1))      # sayfalı; pagination.has_more()
partner.update_team_modules(UpdateTeamModules(slug=team.slug, modules=["api", "orders"]))   # gönderilmeyenler kapanır
partner.delete_team(DeleteTeam(slug=team.slug))    # geri alınamaz
```

Çalışma alanının içindeki yeni uçlar — `retrieve_providers()`, `create_payment_provider()`, `retrieve_payment_providers()`, `update_payment_provider()`, `delete_payment_provider()`, `create_webhook_endpoint()`, `retrieve_webhook_endpoints()`, `update_webhook_endpoint()`, `delete_webhook_endpoint()`, `update_team()`, `retrieve_checkout_design()`, `update_checkout_design()` ve `create_logo()` — **yalnızca iş ortağının açtığı çalışma alanlarına açıktır**; diğer çalışma alanları `ForbiddenError` alır. Ödeme hesabının ayarları hiçbir yanıtta dönmez. Logoyu ya da hizmet şartları adresini kaldırmak için `UpdateCheckoutDesign(clear=["logo"])`. Modüller: `api`, `orders`, `subscription`, `payment_links`, `saved_cards`, `bank_transactions`, `pos`. Sandbox'ta bütün modüller açıktır ve `update_team_modules()` `ForbiddenError` döner.

## Hatalar

Bütün hatalar `OdemehubError`'dan türer; tek bir `except` hepsini yakalar.

| Hata | Durum | Anlamı |
| --- | --- | --- |
| `AuthenticationError` | 401 | API anahtarı yanlış, imza tutmuyor ya da zaman damgası aralık dışında |
| `ForbiddenError` | 403 | Çalışma alanı işlem yapamıyor (ödenmemiş bakiye) ya da ucun modülü kapalı; açtırmak için bizimle iletişime geçin |
| `NotFoundError` | 404 | Token'la adlanan ve güncellenmek, silinmek, iade ya da iptal edilmek istenen kayıt yok (`update_*`, `delete_saved_card`, `delete_bank_account`, `refund_payment`, `cancel_payment`, `abandon_pos_sale`). Sorgular (token, referans ya da tarihle) bulunamayan kaydı boş liste olarak döner |
| `ValidationError` | 422 | Alan hataları; `error.errors` noktalı alan adıyla (`transaction.amount`, `order.items.0.name`) |
| `RateLimitError` | 429 | İstek sınırı; `error.retry_after` saniye |
| `SignatureError` | — | Yanıtın ya da bildirimin imzası doğrulanamadı; içeriğe güvenmeyin |
| `TransportError` | — | Geçide ulaşılamadı; ödemenin akıbetini `retrieve_payments(RetrievePayments(reference=...))` ile sorun |
| `UnexpectedResponseError` | diğer | Okunamayan yanıt ya da geçitte beklenmeyen hata (500); `error.status` |

```python
from odemehub import OdemehubError, ValidationError

try:
    payment = client.regular_payment(payment_request)
except ValidationError as error:
    print(error.errors)  # {'transaction.amount': ['...']}
except OdemehubError as error:
    print(error)         # Türkçe
```

Reddedilen ödeme, iade ya da kart saklama hata değildir; `result.successful` `False` ve `result.message` dolu döner. Ağ hatasında ödemeyi körlemesine tekrarlamayın: `TransportError` "olmadı" demek değil, "bilmiyorum" demektir.

## İstek sınırları

Sınırlar çalışma alanı başına ve dakikalıktır:

| Sınır | Kapsam |
| --- | --- |
| 300 istek / dk | bütün uç noktalar |
| 60 istek / dk | `secure-payment`, `regular-payment`, `refund-payment`, `cancel-payment`, `create-saved-card`, `delete-saved-card`, `create-pos-sale`, `abandon-pos-sale` (300'e ek olarak) |
| 30 istek / dk | `create-logo` (300'e ek olarak) |
| 60 istek / dk | iş ortağı API'si (`PartnerClient`), iş ortağı başına |

Aşıldığında 429 ve `RateLimitError` döner; `retry_after` kadar bekleyip aynı isteği yeniden gönderin.

## 1.0.11'deki değişiklikler

Kırıcı değişiklik (geçitteki adla birlikte):

- **POS satışından vazgeçme:** `cancel_pos_sale()` artık `abandon_pos_sale()`, `CancelPOSSale` artık `AbandonPOSSale`; uç `abandon-pos-sale/{token}`. Eski uç geçitten kalktığı için önceki sürümlerdeki çağrı çalışmaz. Durum `POSSaleStatus.CANCELLED` artık `POSSaleStatus.ABANDONED`, olay `pos_sale.cancelled` artık `pos_sale.abandoned` (`WebhookEvent.POS_SALE_ABANDONED`).

Eklenenler:

- **Banka hareketi webhook olayları:** `bank_transaction.received` ve `bank_transaction.sent` (`WebhookEvent.BANK_TRANSACTION_RECEIVED`, `BANK_TRANSACTION_SENT`); `Webhook` hareketin token'ını `bank_transaction_token` ile verir.
- **Tek hareket sorgusu:** `RetrieveBankTransactions(token=...)`; `bank_account_tokens` bu yüzden artık isteğe bağlı. Token'la sorulan yanıtta `created_from` ve `created_to` `None`.
- **POS satışında kart:** `POSSale` ve `POSSalePayment`'a `scheme` (`CardScheme`) ve `last_four_digit`; cihaz bildirmezse boş.
- **`POSSaleStatus.REFUNDED` durumu:** tamamlanmış ve sonradan iade edilmiş POS satışı.

## 1.0.10'daki değişiklikler

- **Posta kodu:** istek ve yanıt `Address`'ine `postal_code` eklendi; her ülkede isteğe bağlı. Türkiye dışında (`country` `TR` değilse) `district` (eyalet / bölge) de isteğe bağlıdır, `province` şehirdir. Kırıcı değişiklik yok.

## 1.0.9'daki değişiklikler

Eklenenler:

- **Fiziksel POS satışları:** `Client`'ta `create_pos_sale()`, `retrieve_pos_sales()`, `cancel_pos_sale()`. İstekler `CreatePOSSale` (`POSSaleItem`, `POSSalePayment`), `RetrievePOSSales`, `CancelPOSSale`; yanıtlar `POSSaleDetails`, `POSSaleList` (`Pagination` ile), `POSSale` (`POSSalePayment`, `POSSaleItem`, `POSSaleDevice`, `ShopifyOrder`). Sabitler `POSSaleStatus`, `POSPaymentType`. **Fiziksel POS** modülü kapalıysa `ForbiddenError`.
- **POS satış webhook olayları:** `WebhookEvent.POS_SALE_COMPLETED`, `POS_SALE_FAILED`, `POS_SALE_CANCELLED` (`pos_sale.completed` / `failed` / `cancelled`); bildirimde `pos_sale_token`.

Kırıcı değişiklik yoktur.

## 1.0.8'deki değişiklikler

Eklenenler:

- **İş ortağı istemcisi:** `PartnerClient` ve `PartnerOptions` (`base_url`, `api_key`, `api_secret`, `timeout`; `team` yok); `create_team()`, `retrieve_teams()`, `update_team_modules()`, `delete_team()` ve çalışma alanının `Client`'ını kuran `team_client()`. İstekler `CreateTeam`, `RetrieveTeams`, `UpdateTeamModules`, `DeleteTeam`; yanıtlar `PartnerTeamDetails`, `PartnerTeamList` (`Pagination` ile), `PartnerTeam`, `DeletedTeam`.
- **Yalnız iş ortağı çalışma alanlarına açık uçlar:** `Client`'ta `retrieve_providers()`, `create_payment_provider()`, `retrieve_payment_providers()`, `update_payment_provider()`, `delete_payment_provider()`, `create_webhook_endpoint()`, `retrieve_webhook_endpoints()`, `update_webhook_endpoint()`, `delete_webhook_endpoint()`, `update_team()`, `retrieve_checkout_design()`, `update_checkout_design()`, `create_logo()`. Yanıtlar `ProviderList` (`Provider`, `ProviderField`), `PaymentProviderDetails`, `PaymentProviderList`, `PaymentProvider`, `DeletedPaymentProvider`, `WebhookEndpointDetails`, `WebhookEndpointList`, `WebhookEndpoint`, `DeletedWebhookEndpoint`, `TeamDetails` (`Team`), `CheckoutDesignDetails` (`CheckoutDesign`), `LogoDetails`. Diğer çalışma alanları `ForbiddenError` alır.

Kırıcı değişiklik yoktur.

## 1.0.7'deki değişiklikler

Eklenenler:

- **Taksit sınırı:** `MaxInstallments` (`individual`, `commercial`); sipariş, abonelik ve ödeme linki oluşturma/güncelleme isteklerinde `max_installments`; `Order`, `Subscription` ve `PaymentLink` yanıtlarında `max_installments` (yoksa `None`). Güncellemede `MaxInstallments()` sınırı kaldırır.

## 1.0.6'daki değişiklikler

Eklenenler:

- **Banka hareketleri:** yeni `retrieve_banks()`, `create_bank_account()`, `retrieve_bank_accounts()`, `update_bank_account()`, `delete_bank_account()` ve `retrieve_bank_transactions()`; istekler `RetrieveBanks`, `CreateBankAccount`, `RetrieveBankAccounts`, `UpdateBankAccount`, `DeleteBankAccount`, `RetrieveBankTransactions`, yanıtlar `BankList` (`Bank`, `BankField`), `BankAccountDetails`, `BankAccountList`, `BankAccount`, `DeletedBankAccount`, `BankTransactionList`, `BankTransaction` ve `Pagination`. Uçlar Banka Hareketleri modülünü ister. Bankanın reddettiği kimlik bilgisi hata değil, `result.successful` `False` olan yanıttır. `retrieve_bank_transactions()` her zaman sayfalıdır.
- **Sorgularda sayfalama:** `RetrievePayments`, `RetrieveOrders`, `RetrieveSubscriptions`, `RetrievePaymentLinks`, `RetrieveLinkPayments` ve `RetrieveSavedCards` isteğe bağlı `page` ve `per_page` (en çok 250) alır (verilmezse gövdeye yazılmaz). Liste yanıtları (`PaymentList`, `OrderList`, `SubscriptionList`, `PaymentLinkList`, `LinkPaymentList`, `SavedCardList`) `pagination` (`Pagination`) taşır; geçit onu her zaman gönderir. `page` verilip `per_page` verilmezse sayfa 50, hiçbiri verilmezse 250 kayıttır; `retrieve_bank_transactions()` de aynı kuralla çalışır. Davranış değişikliği (SDK'nın değil, geçidin): sayfa istemeyen sorgu artık bütün kayıtları değil ilk 250'yi alır; daha fazlası olabilecekse `pagination.total`'a bakıp sayfa sayfa dolaşın.

Değişenler:

- **Dönüş adresleri:** `callback_url`, `success_url` ve `cancel_url` açıklamaları geçidin gerçek kuralını söyler: canlıda internetten erişilebilen https adresi, sandbox'ta localhost ve `.test` dahil her http/https adresi. `Item.image` http ya da https adresi olabilir.
- **Belgelenen sınırlar:** bir sipariş, abonelik ya da link en çok 100 kalem taşır. `update_payment_link()` ve `update_bank_account()` değiştirilecek alan olmadan çağrılırsa 422 döner.
- **Gönderim adresi:** `Customer.shipping_address` yalnızca sekiz kişi alanını alır; şirket alanları içeren gönderim adresi 422 alır (tip değişmedi).
- **404 açıklaması:** `NotFoundError` ve hata tablosu 404'ün yalnızca token'la adlanan güncelleme, silme, iade ve iptalde döndüğünü, sorguların boş liste döndüğünü söyler. `LinkPaymentCustomer` açıklaması geçidin yalnızca fatura adresini döndüğünü söyler.

Kırıcı değişiklik:

- `RefundStatus` kaldırıldı; geçit iade durumu döndürmediği için hiçbir yanıtta kullanılmıyordu.

## 1.0.5'teki değişiklikler

- **Varsayılan Ödeyen: fatura adresi isteğe bağlı.** `PaymentCustomer.billing_address` ve `RegularPayment` / `SecurePayment`'ın `customer` alanı artık isteğe bağlıdır (varsayılan `None`); verilmezse gövdeye yazılmaz. Çalışma alanında Varsayılan Ödeyen açıksa geçit eksik fatura bilgisini varsayılan ödeyenden tamamlar; kapalıyken eskisi gibi 422 döner. `CreateSavedCard`'da `customer` (ve `reference`) zorunlu kalır, `billing_address` verilmeyebilir. Alanlar adla verildiği için mevcut çağrılar etkilenmez.
- **403 açıklaması:** `ForbiddenError` artık ödenmemiş bakiyeyi ya da ucun modülünün kapalı olduğunu söyler (plan sistemi kalktı); modülü açtırmak için bizimle iletişime geçin. `Card.should_save` açıklaması planı değil Kayıtlı Kartlar modülünü anar.

## 1.0.4'teki değişiklikler

- **Sandbox'la başlayan kurulum:** README ve `Options.base_url` açıklaması entegrasyonu `https://sandbox.odemehub.com` üzerinde geliştirip canlıya çıkarken `base_url`'i `https://app.odemehub.com` yapmayı anlatır.
- **`PaymentCustomer`:** ödemenin ve kart saklamanın müşterisi; yalnızca `billing_address` (zorunlu) ve `reference` taşır.
- **Webhook anlatımı güncellendi:** menü **Ödeme Ayarları → Webhook**, bir adres birden çok olay (ya da **Tüm olaylar**), ilk gönderim olaydan 30 saniye sonra, kapatılan ya da silinen adrese otomatik gönderim yapılmaz, elle yeniden gönderim bildirim kaydındaki adrese gider.
- **Dokümantasyon bağlantısı:** README ve `pyproject.toml` (`Homepage`, `Documentation`) geliştirici dokümantasyonunu ([dev.odemehub.com](https://dev.odemehub.com/)) gösterir.
- **Kırıcı: `RegularPayment`, `SecurePayment` ve `CreateSavedCard` artık `Customer` değil `PaymentCustomer` alır.** Geçit ödemede ve kart saklamada gönderim adresini 422 ile reddettiği için `shipping_address` taşıyabilen `Customer` bu isteklerden çıktı. Ödeme kodunda `Customer(` → `PaymentCustomer(`; `billing_address` artık zorunludur. Sipariş ve abonelik `Customer` almaya devam eder.

## 1.0.3'teki değişiklikler

- **Müşteri kilidi ve müşteriye e-posta:** `CreateOrder`, `UpdateOrder`, `CreateSubscription` ve `UpdateSubscription` `locks_customer` ve `emails_customer` alır. `Order` ve `Subscription` yanıtları `requires_shipping`, `locks_customer` ve `emails_customer` taşır.
- **Kırıcı: ödeme linkinde `emails_payer` → `emails_customer`.** `CreatePaymentLink`, `UpdatePaymentLink` ve `PaymentLink` yanıtında alanın adı değişti; geçit eski `emails_payer` adını artık kabul etmez.

## 1.0.2'deki değişiklikler

1.0.2, SDK'yı geçidin bugünkü API'sine taşır. Eklenenler:

- **Link ödemeleri:** yeni `retrieve_link_payments()` (`RetrieveLinkPayments`: `token`, `reference` ya da `created_from`/`created_to`), yanıt modelleri `LinkPayment` / `LinkPaymentList` ve `LinkPaymentStatus` (`OPEN`, `PAID`). `PaymentTransaction`, `Transaction` ve `Webhook` linkte alınan ödemede `payment_link_token`'ın yanında `link_payment_token` taşır.
- **Ödeme linki tutar ve para birimi:** `CreatePaymentLink` ve `UpdatePaymentLink` yeni `amount_type` (`AmountType`), `item_name`, `predefined_amounts`, `tax_rate`, `tax_mode` (`TaxMode`), `currency_type` (`CurrencyType`), `currencies` ve `emails_payer` alanlarını alır; `PaymentLink` yanıtı da bu sekiz alanı taşır. Güncellemenin `clear` listesi `item_name`, `predefined_amounts`, `tax_rate` ve `currencies` alanlarını da boşaltır.
- **Kupon:** `Order`, `Subscription` ve `LinkPayment` yanıtlarında `discount` (`Discount`: `code`, `amount`; kupon yoksa `None`). Webhook gövdesinde yoktur.

Küçük kırıcı değişiklikler:

- **`create_*` artık kaydı yeniden yazmaz.** `create_order`, `create_subscription` ve `create_payment_link` her çağrıda yeni kayıt ve yeni token açar; aynı `reference` ile tekrar çağırmak eski kaydı güncellemez ve 422 dönmez. Referans tekil değildir. Her yanıtın token'ını saklayın ve değişiklik için `update_*` kullanın.
- **`CreatePaymentLink.items` isteğe bağlı oldu** (yalnızca `FIXED` tipte zorunludur); alan sıralı değil adla verildiği için mevcut çağrılar etkilenmez.
- **`PaymentLink.subtotal`, `tax_amount` ve `amount` artık `str | None`.** Ödeyenin tutarı seçtiği linklerde `None` gelir; eskiden boş metin (`''`) okunuyordu.
- **Yanıt modellerine zorunlu alanlar eklendi** (`PaymentLink`, `Order`, `Subscription`, `Transaction`, `Webhook`). Bu sınıfları testlerde elle kuruyorsanız yeni alanları da verin ya da `from_body()` kullanın.
- **Bekleyen ödeme:** son 15 dakikada başlamış ödeme yalnızca `update_order` ve `update_subscription` çağrılarını engeller; `create_*` ve `update_payment_link` çağrılarını engellemez.

## 1.0.1'deki kırıcı değişiklikler

1.0.1, SDK'yı geçidin bugünkü API'sine taşır ve 1.0.0 koduyla uyumlu değildir. 1.0.0'dan geçerken dikkat edilecekler:

- **Uçlar:** `order_payment`, `subscription_payment`, `save_product`, `cancel_subscription`, `retrieve_transactions`, `save_card`, `saved_cards` ve `default_saved_card` kaldırıldı. Yerlerine `create_order`, `create_subscription`, `update_subscription(status=CANCELLED)`, `retrieve_payments`, `create_saved_card`, `retrieve_saved_cards` ve `update_saved_card` geldi; ödeme linki, `update_*` uçları ve her kaynakta tek `retrieve_*` sorgusu eklendi. Ürün kataloğu yok: kalemler (`Item`) adı ve fiyatıyla gönderilir.
- **İmza:** gövde tek başına değil, `"{timestamp}\n{METHOD}\n{path}\n{body}"` imzalanır ve `X-Timestamp` başlığı eklenir.
- **Transport:** özel transport'lar `post(url, headers, body, timeout)` yerine `send(method, url, headers, body, timeout)` uygular.
- **İstekler:** tekil kaydı adlandıran alan her yerde `token` (`transaction_token`, `order_token`, `subscription_token`, `saved_card_token` istek alanları kalktı; kayıtlı kartla ödemedeki `saved_card_token` duruyor). Müşteri `reference` + `billing_address` / `shipping_address` (`Address`) oldu; şirket alanları fatura adresinde. Para birimi, dönem ve abonelik durumu `odemehub.enums` üyeleriyle verilir. `card` ile `saved_card_token`'ın birlikte verilmesi artık istemcide değil geçitte reddedilir.
- **Yanıtlar:** geçidin JSON'unu iç içe yansıtır: `payment.transaction.token`, `payment.transaction.status`, `payment.customer.reference`, `refund.refund.amount`, `answer.order`, `answer.subscription`, `answer.payment_link`. `OrderDetails` / `SubscriptionDetails` müşteriyi üst seviyede `customer` olarak da taşır. Sabit kümeler `odemehub.enums` üyesi olarak okunur.
- **Hatalar:** güncellenen, silinen, iade ya da iptal edilen kaydın token'ı bulunamazsa `NotFoundError` (404) atılır; eskiden bu durum 422 dönüyordu. Sorgular bulunamayan kayıtta boş liste döner. Yeni istisnalar: `ForbiddenError` (403), `NotFoundError` (404), `RateLimitError` (429, `retry_after`).
- **Webhook:** `order_webhook()`, `subscription_webhook()`, `transaction_webhook()` yerine tek `webhook(method, path, body, timestamp, signature)` (ve `verify_webhook()`); imza istek ve yanıtlarla aynı şemadadır. Gövde yalnızca token taşır (`order_token`, `payment_link_token`, `subscription_token`, `transaction_token`); durum `retrieve_*()` ile sorulur. Adresler panelde tanımlandığı için `SecurePayment`, `CreateOrder`, `UpdateOrder`, `CreateSubscription`, `UpdateSubscription` artık `webhook_url` almaz. `Signature.verify_body()` kalktı.
- **Kanal kalktı.** `Options.channel_token`, isteklerdeki `channel_token` ve `ChannelMessage` yoktur. Referans alanları `channel_reference` yerine `reference` adını taşır (ödeme, sipariş, abonelik, link, kalem); yanıtlarda `channel_token` yoktur. Geri dönüşte tarayıcı `channel_reference` değil `reference` POST eder.
- **Sorgular tek uçta.** Her kaynakta tek sorgu metodu vardır: `retrieve_payments`, `retrieve_orders`, `retrieve_subscriptions`, `retrieve_payment_links`, `retrieve_saved_cards`. İstek `token`, `reference`, `created_from`/`created_to` alır ya da boş verilir; yanıt her zaman listedir, bulunamayan kayıt `NotFoundError` değil boş listedir. GET isteği kalmadı.
- **Gönderim:** sipariş ve abonelik `requires_shipping` ile ödeme sayfasında gönderim adresi ister; gönderim yöntemleri panelde tanımlanır, istekte gönderilmez. Yanıtta yalnızca ödeyenin seçtiği yöntem (`shipping_method`: `reference`, `title`, `amount`, `tax_rate`) gelir.
- **Kalemler:** `tax_rate` isteğe bağlı; yeni `save_as_product`.
- **Müşteri:** referans gönderilmeyebilir; o zaman müşteri kaydedilmez ve kart saklanamaz. Abonelikte ve kart saklamada zorunludur. `reference` ve `billing_address` `None` olabilir.
- **Ödeme linki:** son 50 deneme ve `transactions_count` `retrieve_payment_links()` yanıtında her `PaymentLink` üzerindedir; `PaymentLinkDetails` yalnızca linki taşır.
- **Kayıtlı kart:** listede her kart kendi `customer`'ını taşır; `SavedCardList.customer` kalktı. Listelenen ödemede `saved_card`, kartın saklanması istendiyse saklanan kartı verir.

