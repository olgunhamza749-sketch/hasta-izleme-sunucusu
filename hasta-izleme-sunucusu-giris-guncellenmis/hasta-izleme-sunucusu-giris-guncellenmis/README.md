# Hasta İzleme Sunucusu — Yönetici Girişi Eklenmiş Sürüm

Bu sürüm mobil APK'nın beklediği şu oturum uçlarını ekler:
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/ws-ticket`
- `WS /ws/events?ticket=...` (30 saniyelik, tek kullanımlık bilet)

## Render ayarları
Render > Hasta İzleme Sunucusu > Environment bölümünde:
- `EVENT_API_KEY`: Mevcut değerini koru.
- `ADMIN_USERNAME`: `admin`
- `ADMIN_PASSWORD`: Kendin oluşturacağın uzun ve benzersiz bir parola.

Parolayı kaynak koda yazma ve kimseyle paylaşma. Bu değişkenleri kaydedince Render yeniden deploy eder. Deploy tamamlanmadan APK'da giriş denemesi yapma.

## Önemli kapsam notu
Bu ekleme yalnızca yönetici girişi, oturum kapatma ve WebSocket bilet doğrulamasını sağlar. APK'nın hasta/oda yönetimi, REST olay/uyarı listeleri, bildirim ve push özellikleri için API sözleşmesindeki diğer uçlar henüz bu küçük sunucuya eklenmiş değildir. Mevcut `/api/events` olay akışı korunmuştur. Oturumlar sunucu belleğinde tutulur; yeniden başlatma/deploy sonrası tekrar giriş gerekir.

Sunucu tıbbi teşhis yapmaz. Gerçek hasta verileriyle kullanımdan önce güvenlik, erişim kontrolü, kalıcı veritabanı ve bildirim altyapısı ayrıca değerlendirilmelidir.
