"""
Biletinial'de ücretsiz / 10 TL'ye kadar YENİ etkinlik çıkınca Telegram'dan resimli haber verir.

Kurulum:
    pip install requests beautifulsoup4
Çalıştırma (token'ı koda yazma, ortam değişkeni kullan):
    Windows (PowerShell):
        $env:TG_TOKEN="YENI_TOKEN"; $env:TG_CHAT_ID="5451721858"; python biletinial_bot.py
    Linux/Mac:
        TG_TOKEN="YENI_TOKEN" TG_CHAT_ID="5451721858" python biletinial_bot.py
"""
import os, re, json, time, html
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
BASE = "https://biletinial.com"
CHECK_EVERY = 60  # saniye

# Taranacak kategoriler (istediğini ekle/çıkar). Fiyat filtresi URL'de.
CATEGORIES = ["muzik", "tiyatro", "stand-up", "cocuk", "sinema", "egitim", "gösteri"]
CITY = "istanbul"  # tüm şehirler için "" bırak
URL_TMPL = BASE + "/tr-tr/{cat}/{city}?minprice=0&maxprice=10"

SEEN_FILE = "seen.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9",
}


def load_seen():
    try:
        return set(json.load(open(SEEN_FILE, encoding="utf-8")))
    except Exception:
        return set()


def save_seen(seen):
    json.dump(sorted(seen), open(SEEN_FILE, "w", encoding="utf-8"))


def listing_links(cat):
    url = URL_TMPL.format(cat=cat, city=CITY).replace("//?", "/?")
    r = requests.get(url, headers=HEADERS, timeout=20)
    if r.status_code != 200:
        print(f"[{cat}] HTTP {r.status_code}")
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        # etkinlik detay linkleri: /tr-tr/<kategori>/<etkinlik-slug>
        if re.match(rf"^/tr-tr/{cat}/[^/?#]+$", href) and href.rstrip("/").split("/")[-1] != CITY:
            links.add(urljoin(BASE, href))
    return links


def event_details(url):
    r = requests.get(url, headers=HEADERS, timeout=20)
    soup = BeautifulSoup(r.text, "html.parser")

    def meta(prop):
        t = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
        return t["content"].strip() if t and t.get("content") else ""

    title = meta("og:title") or (soup.title.string.strip() if soup.title else url)
    image = meta("og:image")
    desc = meta("og:description")
    text = soup.get_text(" ", strip=True)
    price = "Ücretsiz" if re.search(r"Ücretsiz", text) else ""
    m = re.search(r"(\d{1,2}\s(Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)[^|]{0,30})", text)
    date = m.group(1).strip() if m else ""
    return title, image, desc, date, price


def send(title, image, desc, date, price, url):
    caption = f"🎟 <b>{html.escape(title)}</b>\n"
    if date:
        caption += f"📅 {html.escape(date)}\n"
    caption += f"💸 {price or '0-10 TL arası'}\n"
    if desc:
        caption += f"\n{html.escape(desc[:300])}\n"
    caption += f"\n🔗 {url}"
    api = f"https://api.telegram.org/bot{TOKEN}"
    if image:
        resp = requests.post(f"{api}/sendPhoto", data={
            "chat_id": CHAT_ID, "photo": image, "caption": caption[:1024], "parse_mode": "HTML"})
        if resp.ok:
            return
    requests.post(f"{api}/sendMessage", data={
        "chat_id": CHAT_ID, "text": caption, "parse_mode": "HTML"})


def scan(seen, first_run):
    for cat in CATEGORIES:
        try:
            for link in listing_links(cat):
                if link in seen:
                    continue
                seen.add(link)
                if first_run:
                    continue  # eski etkinliklerle spam yapma
                send(*event_details(link), link)
                print("Bildirildi:", link)
        except Exception as e:
            print(f"[{cat}] hata:", e)


def main():
    once = os.environ.get("ONCE") == "1"  # GitHub Actions: tek tarama yapıp çık
    first_run = not os.path.exists(SEEN_FILE)
    seen = load_seen()
    while True:
        scan(seen, first_run)
        if first_run:
            print(f"{len(seen)} mevcut etkinlik kaydedildi, artık yenileri bildirilecek.")
            first_run = False
        save_seen(seen)
        if once:
            break
        time.sleep(CHECK_EVERY)


if __name__ == "__main__":
    main()
