import csv
import re
import time
import threading
import json
import os
import warnings
import heapq
import signal
import urllib.request
import urllib.error
import ssl
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import gc
gc.set_threshold(700, 10, 1000000)

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

# --- CONFIGURARE ---
FISIER_INPUT = 'website_uri.csv'
FISIER_OUTPUT = 'website_emails.csv'
FISIER_MANUAL = 'website_manual.csv'
FISIER_CHECKPOINT_EMAIL = 'email_checkpoint.json'

# --- PARAMETRI ---
TIMEOUT = 3
MAX_PAGINI_PER_SITE = 3
MAX_ADANCIME = 1
SITE_DEADLINE = 10

# --- THREADING ---
MAX_WORKERS_PHASE1 = 40
MAX_WORKERS_PHASE2 = 8

# --- SELENIUM ---
PROFIL_FIREFOX = '/home/daaaanuuuu/snap/firefox/common/.mozilla/firefox/fohoia1t.default'
FIREFOX_BINARY = '/snap/firefox/current/usr/lib/firefox/firefox'
GECKODRIVER_PATH = '/snap/bin/geckodriver'

# --- LOCK-URI ---
print_lock = threading.Lock()
site_uri_lock = threading.Lock()
stats_lock = threading.Lock()

# --- REGEX EMAIL ---
EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')

EMAIL_EXCLUDE = (
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp',
    'sentry', 'wixpress', 'example.com', 'domain.com',
    'email@', 'your@', 'name@', 'user@',
    'noreply', 'no-reply', 'donotreply',
    'test@', 'sample@', 'demo@',
    '@example', '@domain', '@test'
)

PRIORITATE_1 = ('contact', 'contacte', 'contact-us', 'contacteaza', 'contactează')
PRIORITATE_2 = ('despre', 'about', 'echipa', 'team', 'despre-noi', 'about-us')
PRIORITATE_3 = ('suport', 'support', 'ajutor', 'help', 'parteneri', 'partners', 'implicare')
PRIORITATE_4 = ('info', 'reach', 'careers', 'jobs', 'cariere')

CONTACT_KEYWORDS = PRIORITATE_1 + PRIORITATE_2 + PRIORITATE_3 + PRIORITATE_4

CAPTCHA_SIGNALS = (
    'captcha', 'recaptcha', 'hcaptcha', 'turnstile',
    'verify you are human', 'robot check', 'security check',
    'please wait', 'checking your browser', 'just a moment',
    'attention required', 'access denied', 'ddos protection',
    'cf-browser-verification', 'cloudflare', 'incapsula', 'sucuri'
)

NGINX_DEFAULT_SIGNALS = (
    'welcome to nginx', 'nginx default page',
    'if you see this page, the nginx web server is successfully installed'
)

# --- STATISTICI ---
stats = {
    "total": 0,
    "phase1_done": 0,
    "phase2_done": 0,
    "phase3_done": 0,
    "found": 0,
    "not_found": 0,
    "manual": 0,
    "duplicate_site": 0,
    "duplicate_email": 0,
    "start_time": 0
}

def log(msg):
    with print_lock:
        print(msg, flush=True)

def log_stats():
    with stats_lock:
        elapsed = time.time() - stats["start_time"]
        done = stats["phase1_done"] + stats["phase2_done"] + stats["phase3_done"]
        rate = done / elapsed if elapsed > 0 else 0
        log(f"  [STATS] {done}/{stats['total']} | Găsite: {stats['found']} | "
            f"Manual: {stats['manual']} | Dup site: {stats['duplicate_site']} | "
            f"Dup email: {stats['duplicate_email']} | Viteză: {rate:.1f}/s | Timp: {elapsed:.0f}s")

_watchdog_stop = threading.Event()

def start_watchdog():
    def _w():
        while not _watchdog_stop.wait(30):
            log_stats()
    threading.Thread(target=_w, daemon=True).start()

def stop_watchdog():
    _watchdog_stop.set()

# --- SET-URI DEDUPLICARE ---
site_uri_procesate = set()
emailuri_gasite = set()

# --- DATE ÎN RAM ---
checkpoint_mem = {}
rezultate_email = []
rezultate_manual = []

# --- PARSER ---
def parse_html(html):
    for parser in ('lxml', 'html.parser', 'html5lib'):
        try:
            return BeautifulSoup(html, parser)
        except Exception:
            continue
    return None

# --- FUNCȚII ---
def extrage_email_valid(text):
    if not text:
        return None
    for email in EMAIL_REGEX.findall(text):
        email_low = email.lower()
        if any(ext in email_low for ext in EMAIL_EXCLUDE):
            continue
        local_part = email_low.split('@')[0]
        if len(local_part) < 2:
            continue
        return email
    return None

def extrage_linkuri_interne(soup, base_url):
    linkuri = []
    base_domain = urlparse(base_url).netloc
    for a_tag in soup.find_all('a', href=True):
        href = a_tag['href'].strip()
        if not href or href.startswith(('#', 'mailto:', 'tel:', 'javascript:')):
            continue
        url_absolut = urljoin(base_url, href)
        parsed = urlparse(url_absolut)
        if parsed.netloc == base_domain:
            url_curat = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            if url_curat not in linkuri:
                linkuri.append(url_curat)
    return linkuri

def calculeaza_prioritate(url):
    url_low = url.lower()
    for kw in PRIORITATE_1:
        if kw in url_low:
            return 1
    for kw in PRIORITATE_2:
        if kw in url_low:
            return 2
    for kw in PRIORITATE_3:
        if kw in url_low:
            return 3
    for kw in PRIORITATE_4:
        if kw in url_low:
            return 4
    return 5

def este_captcha(text):
    low = text.lower()
    return any(s in low for s in CAPTCHA_SIGNALS)

def este_nginx_default(text):
    low = text.lower()
    return any(s in low for s in NGINX_DEFAULT_SIGNALS)

def este_pagina_goala(text):
    return not text or len(text.strip()) < 200

def fetch_html(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        }
    )
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=context) as resp:
            if resp.status != 200:
                return None
            raw = resp.read()
            charset = resp.headers.get_content_charset() or 'utf-8'
            try:
                return raw.decode(charset, errors='ignore')
            except Exception:
                return raw.decode('utf-8', errors='ignore')
    except Exception:
        return None

# --- FAZA 1 ---
def faza1(website):
    start = time.time()
    if not website.startswith('http'):
        website = 'http://' + website

    with site_uri_lock:
        if website in site_uri_procesate:
            with stats_lock:
                stats["duplicate_site"] += 1
            return None, "DUPLICATE"
        site_uri_procesate.add(website)

    coada = [(0, 0, website)]
    vizitate = set()
    pagini_verificate = 0

    while coada and pagini_verificate < MAX_PAGINI_PER_SITE:
        if time.time() - start > SITE_DEADLINE:
            return None, "TIMEOUT"

        prioritate, adancime, url_curent = heapq.heappop(coada)

        if url_curent in vizitate:
            continue
        vizitate.add(url_curent)

        html = fetch_html(url_curent)
        if not html:
            continue

        soup = parse_html(html)
        if soup is None:
            continue

        text_extras = soup.get_text(" ", strip=True)

        if este_captcha(text_extras):
            return None, "CAPTCHA"
        if este_nginx_default(text_extras):
            return None, "NGINX_DEFAULT"
        if este_pagina_goala(text_extras):
            return None, "EMPTY"

        pagini_verificate += 1

        email = extrage_email_valid(html)
        if email:
            with site_uri_lock:
                if email in emailuri_gasite:
                    with stats_lock:
                        stats["duplicate_email"] += 1
                    return None, "DUPLICATE_EMAIL"
                emailuri_gasite.add(email)
            return email, None

        if adancime < MAX_ADANCIME:
            linkuri_noi = extrage_linkuri_interne(soup, url_curent)
            linkuri_contact = [l for l in linkuri_noi if any(kw in l.lower() for kw in CONTACT_KEYWORDS)]

            if adancime == 0 and not linkuri_contact:
                return None, "NO_EMAIL"

            for link in linkuri_contact[:3]:
                p = calculeaza_prioritate(link)
                heapq.heappush(coada, (p, adancime + 1, link))

    return None, "NO_EMAIL"

# --- SELENIUM ---
_selenium_loaded = False
_webdriver = None
_Options = None
_Service = None

def load_selenium():
    global _selenium_loaded, _webdriver, _Options, _Service
    if _selenium_loaded:
        return True
    if not os.path.isfile(GECKODRIVER_PATH):
        log(f"[!] geckodriver nu există la {GECKODRIVER_PATH}. Selenium nu poate fi folosit.")
        return False
    try:
        log("[*] Se încarcă Selenium...")
        from selenium import webdriver as wd
        from selenium.webdriver.firefox.options import Options as Opt
        from selenium.webdriver.firefox.service import Service as Serv
        _webdriver = wd
        _Options = Opt
        _Service = Serv
        _selenium_loaded = True
        log(f"[*] Selenium încărcat. geckodriver: {GECKODRIVER_PATH}")
        return True
    except Exception as e:
        log(f"[!] Eroare la încărcarea Selenium: {e}")
        return False

def creeaza_driver(headless=True):
    options = _Options()
    if os.path.exists(PROFIL_FIREFOX):
        options.add_argument('-profile')
        options.add_argument(PROFIL_FIREFOX)
    if headless:
        options.add_argument('--headless')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--window-size=1920,1080')
    options.add_argument('--disable-gpu')
    options.binary_location = FIREFOX_BINARY

    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    options.set_preference("general.useragent.override", "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/119.0")
    options.set_preference("privacy.trackingprotection.enabled", False)
    options.set_preference("network.cookie.cookieBehavior", 0)
    options.set_preference("permissions.default.image", 2)
    options.set_preference("dom.ipc.processCount", 1)

    driver = _webdriver.Firefox(
        service=_Service(GECKODRIVER_PATH),
        options=options
    )
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver

def extrage_email_din_driver(driver):
    html = driver.page_source
    email = extrage_email_valid(html)
    if email:
        return email

    try:
        soup = parse_html(html)
        if soup is None:
            return None
        linkuri = extrage_linkuri_interne(soup, driver.current_url)
    except Exception:
        linkuri = []

    linkuri_contact = [l for l in linkuri if any(kw in l.lower() for kw in CONTACT_KEYWORDS)]
    linkuri_contact.sort(key=calculeaza_prioritate)

    for link in linkuri_contact[:3]:
        try:
            driver.get(link)
            time.sleep(0.3)
            email = extrage_email_valid(driver.page_source)
            if email:
                return email
        except Exception:
            continue
    return None

# --- FAZA 2 ---
def faza2(website):
    if not website.startswith('http'):
        website = 'http://' + website

    driver = None
    try:
        driver = creeaza_driver(headless=True)
        driver.get(website)
        time.sleep(0.5)

        email = extrage_email_din_driver(driver)
        if email:
            with site_uri_lock:
                if email in emailuri_gasite:
                    with stats_lock:
                        stats["duplicate_email"] += 1
                    return None, "DUPLICATE_EMAIL"
                emailuri_gasite.add(email)
            return email, None
        return None, "NO_EMAIL"
    except Exception as e:
        log(f"[SEL2] Eroare la {website}: {e}")
        return None, "SELENIUM_ERROR"
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

# --- FAZA 3 ---
def faza3(website):
    if not website.startswith('http'):
        website = 'http://' + website

    log(f"\n{'='*60}")
    log(f"[MANUAL] {website}")
    log(f"{'='*60}")
    log("Firefox vizibil deschis. Te rog:")
    log("  1. Rezolvă CAPTCHA / anti-bot.")
    log("  2. Navighează la pagina cu emailul (ex: /contact).")
    log("  3. Apasă ENTER aici când ești gata.")
    log(f"{'='*60}\n")

    driver = None
    try:
        driver = creeaza_driver(headless=False)
        driver.get(website)
        time.sleep(1)

        input("Apasă ENTER când ești pe pagina cu emailul... ")

        email = extrage_email_valid(driver.page_source)
        if email:
            with site_uri_lock:
                if email not in emailuri_gasite:
                    emailuri_gasite.add(email)
            return email

        email = extrage_email_din_driver(driver)
        if email:
            with site_uri_lock:
                if email not in emailuri_gasite:
                    emailuri_gasite.add(email)
            return email

        return None
    except Exception as e:
        log(f"[MANUAL] Eroare la {website}: {e}")
        return None
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

# --- SALVARE ---
def salveaza_email(website, email, status):
    checkpoint_mem[website] = status
    if email:
        rezultate_email.append((website, email))

def salveaza_manual(website, motiv):
    rezultate_manual.append((website, motiv))

def scrie_tot_la_final(eticheta="final"):
    log(f"[*] Scriu progresul ({eticheta})...")

    if rezultate_email:
        with open(FISIER_OUTPUT, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows(rezultate_email)
        rezultate_email.clear()

    if rezultate_manual:
        with open(FISIER_MANUAL, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows(rezultate_manual)
        rezultate_manual.clear()

    if checkpoint_mem:
        temp_file = FISIER_CHECKPOINT_EMAIL + ".tmp"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(checkpoint_mem, f)
        os.replace(temp_file, FISIER_CHECKPOINT_EMAIL)

    log(f"[*] Progres salvat ({eticheta}). Total checkpoint: {len(checkpoint_mem)}.")

# --- SIGNAL HANDLERS ---
def _shutdown(signum, frame):
    log(f"\n[!] Semnal {signum} primit. Salvez progresul...")
    stop_watchdog()
    try:
        scrie_tot_la_final("shutdown")
    except Exception as e:
        log(f"[!] Eroare la salvare: {e}")
    os._exit(0)

signal.signal(signal.SIGINT, _shutdown)
signal.signal(signal.SIGTERM, _shutdown)

# --- MAIN ---
def main():
    if not os.path.exists(FISIER_INPUT):
        log(f"Eroare: Nu am găsit '{FISIER_INPUT}'.")
        return

    with open(FISIER_INPUT, 'r', encoding='utf-8') as f:
        toate = [row for row in csv.DictReader(f)]

    log(f"Total companii în CSV: {len(toate)}")

    if os.path.exists(FISIER_CHECKPOINT_EMAIL):
        try:
            with open(FISIER_CHECKPOINT_EMAIL, 'r', encoding='utf-8') as f:
                checkpoint_mem.update(json.load(f))
            log(f"[*] Checkpoint încărcat: {len(checkpoint_mem)} intrări.")
        except Exception as e:
            log(f"[!] Eroare la citirea checkpoint-ului: {e}")

    faza1_sites = []
    faza2_sites = []
    faza3_sites = []

    for row in toate:
        site = row.get('Website', '').strip()
        if not site:
            continue
        if not site.startswith('http'):
            site = 'http://' + site

        status = checkpoint_mem.get(site)
        if status is None:
            faza1_sites.append(site)
        elif status == "PENDING_PHASE2":
            faza2_sites.append((site, "RESUMED"))
        elif status == "PENDING_PHASE3":
            faza3_sites.append((site, "RESUMED"))

    log(f"De procesat: Faza1={len(faza1_sites)}, Faza2={len(faza2_sites)}, Faza3={len(faza3_sites)}")

    if not faza1_sites and not faza2_sites and not faza3_sites:
        log("Toate website-urile au fost procesate!")
        return

    stats["total"] = len(faza1_sites) + len(faza2_sites) + len(faza3_sites)
    stats["start_time"] = time.time()

    if not os.path.exists(FISIER_OUTPUT) or os.path.getsize(FISIER_OUTPUT) == 0:
        with open(FISIER_OUTPUT, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['Website', 'Email Găsit'])

    if not os.path.exists(FISIER_MANUAL) or os.path.getsize(FISIER_MANUAL) == 0:
        with open(FISIER_MANUAL, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['Website', 'Motiv'])

    start_watchdog()

    # === FAZA 1 ===
    if faza1_sites:
        log(f"\n[*] FAZA 1: urllib + BeautifulSoup ({MAX_WORKERS_PHASE1} thread-uri, {len(faza1_sites)} site-uri)...")

        try:
            with ThreadPoolExecutor(max_workers=MAX_WORKERS_PHASE1) as pool:
                for idx, (site, rezultat) in enumerate(zip(faza1_sites, pool.map(faza1, faza1_sites)), start=1):
                    try:
                        email, motiv = rezultat
                        if email:
                            with stats_lock:
                                stats["found"] += 1
                            log(f"[1/{idx}/{len(faza1_sites)}] [+] {site} -> {email}")
                            salveaza_email(site, email, "FOUND")
                        elif motiv == "DUPLICATE":
                            log(f"[1/{idx}/{len(faza1_sites)}] [DUP] {site}")
                            salveaza_email(site, None, "NOT_FOUND")
                        elif motiv == "DUPLICATE_EMAIL":
                            log(f"[1/{idx}/{len(faza1_sites)}] [DUP-EMAIL] {site}")
                            salveaza_email(site, None, "NOT_FOUND")
                        else:
                            log(f"[1/{idx}/{len(faza1_sites)}] [-] {site} -> {motiv}")
                            faza2_sites.append((site, motiv))
                            salveaza_email(site, None, "PENDING_PHASE2")
                    except Exception as e:
                        log(f"[1/{idx}/{len(faza1_sites)}] [X] {site}: {e}")
                        faza2_sites.append((site, "ERROR"))

                    with stats_lock:
                        stats["phase1_done"] += 1

                    if idx % 10 == 0:
                        log_stats()
        except Exception as e:
            log(f"[!] Eroare majoră în Faza 1: {e}")

        log_stats()
        scrie_tot_la_final("după Faza 1")
        log(f"[*] Faza 1 terminată. Găsite: {stats['found']}, pentru Faza 2: {len(faza2_sites)}\n")

    # === FAZA 2 ===
    if faza2_sites:
        if not load_selenium():
            log("[!] Selenium nu e disponibil. Sar peste Faza 2.")
            log(f"[*] Cele {len(faza2_sites)} site-uri rămân cu status PENDING_PHASE2.")
        else:
            log(f"\n[*] FAZA 2: Selenium headless ({MAX_WORKERS_PHASE2} thread-uri, {len(faza2_sites)} site-uri)...")

            try:
                with ThreadPoolExecutor(max_workers=MAX_WORKERS_PHASE2) as pool:
                    sites_f2 = [s for s, _ in faza2_sites]
                    for idx, ((site, motiv_initial), rezultat) in enumerate(zip(faza2_sites, pool.map(faza2, sites_f2)), start=1):
                        try:
                            email, motiv = rezultat
                            if email:
                                with stats_lock:
                                    stats["found"] += 1
                                log(f"[2/{idx}/{len(faza2_sites)}] [+] {site} -> {email} (Selenium)")
                                salveaza_email(site, email, "FOUND")
                            elif motiv == "DUPLICATE_EMAIL":
                                log(f"[2/{idx}/{len(faza2_sites)}] [DUP-EMAIL] {site}")
                                salveaza_email(site, None, "NOT_FOUND")
                            else:
                                log(f"[2/{idx}/{len(faza2_sites)}] [-] {site} -> {motiv}")
                                faza3_sites.append((site, motiv_initial))
                                salveaza_email(site, None, "PENDING_PHASE3")
                        except Exception as e:
                            log(f"[2/{idx}/{len(faza2_sites)}] [X] {site}: {e}")
                            faza3_sites.append((site, "ERROR"))

                        with stats_lock:
                            stats["phase2_done"] += 1

                        if idx % 5 == 0:
                            log_stats()
            except Exception as e:
                log(f"[!] Eroare majoră în Faza 2: {e}")

            log_stats()
            scrie_tot_la_final("după Faza 2")
            log(f"[*] Faza 2 terminată. Găsite: {stats['found']}, pentru Faza 3: {len(faza3_sites)}\n")

    # === FAZA 3 ===
    if faza3_sites:
        if not load_selenium():
            log(f"[!] Selenium nu e disponibil. Cele {len(faza3_sites)} site-uri rămân PENDING_PHASE3.")
        else:
            log(f"\n[*] FAZA 3: Selenium vizibil (manual) — {len(faza3_sites)} site-uri...")
            log("Poți apăsa Ctrl+C oricând — progresul e salvat automat.\n")

            for idx, (site, motiv) in enumerate(faza3_sites, start=1):
                log(f"\n[3/{idx}/{len(faza3_sites)}] {site}")
                try:
                    email = faza3(site)
                    if email:
                        with stats_lock:
                            stats["found"] += 1
                        log(f"[3/{idx}/{len(faza3_sites)}] [+] {site} -> {email} (manual)")
                        salveaza_email(site, email, "FOUND")
                    else:
                        with stats_lock:
                            stats["manual"] += 1
                        log(f"[3/{idx}/{len(faza3_sites)}] [!] {site} -> Fără email")
                        salveaza_manual(site, motiv)
                        salveaza_email(site, None, "MANUAL")
                except KeyboardInterrupt:
                    log("\n[!] Întrerupt. Salvez progresul...")
                    scrie_tot_la_final("întrerupere")
                    stop_watchdog()
                    return
                except Exception as e:
                    with stats_lock:
                        stats["manual"] += 1
                    log(f"[3/{idx}/{len(faza3_sites)}] [X] {site}: {e}")
                    salveaza_manual(site, "ERROR")
                    salveaza_email(site, None, "MANUAL")

                with stats_lock:
                    stats["phase3_done"] += 1

                if idx % 5 == 0:
                    log_stats()
                    scrie_tot_la_final("progres Faza 3")

    stop_watchdog()
    scrie_tot_la_final("final")

    durata = time.time() - stats["start_time"]
    log(f"\n{'='*60}")
    log(f"=== Gata în {durata:.1f}s ===")
    log(f"  Email-uri găsite: {stats['found']}")
    log(f"  Verificare manuală: {stats['manual']}")
    log(f"  Duplicate site: {stats['duplicate_site']}")
    log(f"  Duplicate email: {stats['duplicate_email']}")
    log(f"  Fișier output: '{FISIER_OUTPUT}'")
    log(f"  Fișier manual: '{FISIER_MANUAL}'")
    log(f"{'='*60}")

if __name__ == "__main__":
    main()
