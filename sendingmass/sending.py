import smtplib
import csv
import time
import random
import json
import os
import signal
import re
from datetime import datetime, time as dt_time, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from urllib.parse import urlparse

# --- CONFIGURARE ---
FISIER_CONTACTE = 'website_emails_curat.csv'
FISIER_CHECKPOINT = 'email_sending_checkpoint.json'
FISIER_LOG = 'email_sending.log'

# --- SMTP HOSTINGER ---
SMTP_SERVER = 'smtp.hostinger.com'
SMTP_PORT = 465
SENDER_EMAIL = 'axis@aristotel.xyz'
SENDER_PASSWORD = 'PAROLA_TA_AICI'  # <- pune parola reală
SENDER_NAME = 'Echipa de Robotică Axis'

# --- WARM-UP ---
WARMUP_PROGRAM = [
    (0, 25),
    (1, 35),
    (2, 50),
    (3, 65),
    (4, 80),
    (5, 100),
]
MAX_EMAILS_PER_DAY = 100

# --- PROGRAM ---
ORA_START = dt_time(9, 0)
ORA_STOP = dt_time(17, 0)
ZILE_LUCRU = [0, 1, 2, 3, 4]

# --- PAUZE ---
PAUZA_MIN = 30
PAUZA_MAX = 90

# --- SUBIECT ---
EMAIL_SUBJECT = 'Propunere de parteneriat – Echipa de robotică „Axis” (Liceul Teoretic Republican „Aristotel”)'

# --- CORPUL EMAILULUI (textul exact din fișier) ---
EMAIL_BODY_TEMPLATE = """Stimată echipă {echipa},

Vă contactăm din partea echipei de robotică „Axis”, ce reprezintă Liceul Teoretic Republican „Aristotel” la competiția internațională de robotică FIRST Tech Challenge (FTC), cu speranța de a găsi în compania dumneavoastră un partener și susținător al performanței în educație, tehnologie și inovație.

Echipa noastră este formată din elevi sârguincioși și motivați, cu un potențial real în domeniul STEM, mulți dintre ei fiind olimpici la discipline precum matematică, fizică, informatică și chimie. Sezonul 2025-2026 a marcat un progres vizibil pentru noi: am demonstrat la concursurile FTC, atât naționale, cât și internaționale, că suntem o echipă unită și ambițioasă, dedicată excelenței și implicării active în comunitatea roboticii. Eforturile noastre de promovare ne-au adus premiul Reach, distincție echivalentă cu o diplomă de olimpiadă republicană.

Pentru a ne pregăti corespunzător pentru competiția sezonului 2026-2027 avem nevoie de noi componente și materiale necesare proiectării și asamblării robotului, precum și de resurse pentru promovarea echipei. Sprijinul dumneavoastră ne-ar permite să perseverăm în continuare și să atingem un nou nivel de performanță.

În acest context, solicităm respectuos sprijinul dvs. financiar pentru achiziționarea echipamentelor necesare. Găsiți atașat la acest mail Sponsorship Form-ul nostru cu cele 3 pachete de sponsorizare disponibile, fiecare cu un nivel diferit de vizibilitate și beneficii, precum și un link către un folder Drive cu fotografii ale procesului de proiectare al robotului, dar și ale evenimentelor la care am participat sau pe care le-am organizat pentru a vă oferi o imagine completă asupra muncii realizate.
În semn de recunoștință pentru sprijinul acordat, echipa „Axis” se angajează să promoveze {echipa} pe tot parcursul sezonului competițional. Acest lucru poate include afișarea logo-ului companiei pe tricourile echipei și pe robotul de competiție, în materiale promoționale, pe paginile noastre de social media, în prezentări publice și în alte activități prin care să evidențiem contribuția dumneavoastră la succesul nostru.

În cazul în care aveți alte condiții sau idei de promovare, suntem bucuroși să le discutăm și să găsim împreună formatul de colaborare care vi se potrivește cel mai bine.

Vă mulțumim pentru timpul acordat și pentru considerarea solicitării. Rămânem disponibili pentru orice informații suplimentare despre echipă, rezultate și necesitățile noastre specifice.

Cu respect,
Echipa de Robotică „Axis”

Drive cu fotografii: https://drive.google.com/drive/folders/1GAq3NVi-s77gZCKSLN5PquX2dPYSCiqw?usp=sharing
Formular pentru sponsorizare: http://websitecdn.aristotel.xyz/form.pdf
Date adiționale de contact: 078442411 - Vlad; 069411355 - Maria;
"""

# --- LOCK ---
import threading
print_lock = threading.Lock()
checkpoint_lock = threading.Lock()

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    with print_lock:
        print(line, flush=True)
    try:
        with open(FISIER_LOG, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass

# --- CHECKPOINT ---
checkpoint_mem = {}

def incarca_checkpoint():
    global checkpoint_mem
    if os.path.exists(FISIER_CHECKPOINT):
        try:
            with open(FISIER_CHECKPOINT, 'r', encoding='utf-8') as f:
                checkpoint_mem = json.load(f)
        except Exception:
            checkpoint_mem = {}
    return checkpoint_mem

def salveaza_checkpoint():
    with checkpoint_lock:
        tmp = FISIER_CHECKPOINT + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(checkpoint_mem, f, indent=2)
        os.replace(tmp, FISIER_CHECKPOINT)

# --- WARM-UP ---
def get_daily_limit():
    data_start_str = checkpoint_mem.get('_data_start')
    if not data_start_str:
        checkpoint_mem['_data_start'] = datetime.now().strftime('%Y-%m-%d')
        salveaza_checkpoint()
        data_start_str = checkpoint_mem['_data_start']

    data_start = datetime.strptime(data_start_str, '%Y-%m-%d').date()
    azi = datetime.now().date()
    zile_trecute = (azi - data_start).days

    for zi, limita in WARMUP_PROGRAM:
        if zile_trecute <= zi:
            return limita
    return MAX_EMAILS_PER_DAY

# --- TIMP ---
def este_ora_de_lucru():
    acum = datetime.now()
    if acum.weekday() not in ZILE_LUCRU:
        return False
    return ORA_START <= acum.time() <= ORA_STOP

def secunde_pana_la_ora_de_lucru():
    acum = datetime.now()
    if acum.weekday() >= 5:
        zile_pana_luni = 7 - acum.weekday()
        target = (acum + timedelta(days=zile_pana_luni)).replace(hour=9, minute=0, second=0, microsecond=0)
        return (target - acum).total_seconds()
    if acum.time() < ORA_START:
        target = acum.replace(hour=9, minute=0, second=0, microsecond=0)
        return (target - acum).total_seconds()
    target = (acum + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    if target.weekday() >= 5:
        zile_pana_luni = 7 - target.weekday()
        target = target + timedelta(days=zile_pana_luni)
    return (target - acum).total_seconds()

# --- NUME COMPANIE DIN WEBSITE ---
def extrage_nume_companie(website):
    """
    Extrage numele din website:
    - 'http://www.ultra-distribution.md' -> 'Ultra Distribution'
    - 'https://firma.com' -> 'Firma'
    - 'solitex.md' -> 'Solitex'
    """
    if not website:
        return 'companie'
    try:
        url = website.strip().lower()
        url = re.sub(r'^https?://', '', url)
        url = re.sub(r'^www\.', '', url)
        url = url.split('/')[0]
        # Scoate TLD
        parts = url.split('.')
        if len(parts) >= 2:
            nume = parts[0]
        else:
            nume = url
        # Înlocuiește - și _ cu spațiu, title case
        nume = re.sub(r'[-_]+', ' ', nume)
        nume = nume.title()
        return nume if nume else 'companie'
    except Exception:
        return 'companie'

# --- TRIMITERE ---
def trimite_email(destinatar, nume_companie):
    try:
        msg = MIMEMultipart()
        msg['From'] = f"{SENDER_NAME} <{SENDER_EMAIL}>"
        msg['To'] = destinatar
        msg['Subject'] = EMAIL_SUBJECT

        body = EMAIL_BODY_TEMPLATE.replace('{echipa}', nume_companie)
        msg.attach(MIMEText(body, 'plain', 'utf-8'))

        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=30) as server:
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.send_message(msg)
        return True, None
    except smtplib.SMTPAuthenticationError as e:
        return False, f"AUTH_ERROR: {e}"
    except smtplib.SMTPException as e:
        return False, f"SMTP_ERROR: {e}"
    except Exception as e:
        return False, f"ERROR: {e}"

# --- MAIN ---
def main():
    if not os.path.exists(FISIER_CONTACTE):
        log(f"Eroare: Nu am găsit '{FISIER_CONTACTE}'.")
        return

    incarca_checkpoint()
    log(f"Checkpoint încărcat: {len([k for k in checkpoint_mem.keys() if not k.startswith('_')])} trimise anterior.")

    with open(FISIER_CONTACTE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        coloane = reader.fieldnames
        if 'Website' not in coloane or 'Email Găsit' not in coloane:
            log(f"Eroare: CSV-ul trebuie să aibă 'Website' și 'Email Găsit'. Coloane: {coloane}")
            return
        contacte = list(reader)

    log(f"Total contacte în CSV: {len(contacte)}")

    de_trimis = []
    for row in contacte:
        website = row.get('Website', '').strip()
        email = row.get('Email Găsit', '').strip()
        if not email or '@' not in email:
            continue
        if checkpoint_mem.get(website) == 'SENT':
            continue
        de_trimis.append((website, email))

    log(f"Contacte rămase de trimis: {len(de_trimis)}")

    if not de_trimis:
        log("Toate emailurile au fost trimise!")
        return

    azi_str = datetime.now().strftime('%Y-%m-%d')
    trimise_azi = checkpoint_mem.get('_trimise_azi', {})
    if trimise_azi.get('data') != azi_str:
        trimise_azi = {'data': azi_str, 'count': 0}
        checkpoint_mem['_trimise_azi'] = trimise_azi
        salveaza_checkpoint()

    limita_zi = get_daily_limit()
    log(f"Ziua curentă: {azi_str} | Limita warm-up: {limita_zi} | Trimise azi: {trimise_azi['count']}")

    if trimise_azi['count'] >= limita_zi:
        log(f"Limita zilei atinsă ({trimise_azi['count']}/{limita_zi}). Aștept până mâine.")
        return

    _stop = {'flag': False}
    def _shutdown(signum, frame):
        log(f"Semnal {signum} primit. Salvez checkpoint...")
        _stop['flag'] = True
        salveaza_checkpoint()
        os._exit(0)
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    idx = 0
    while idx < len(de_trimis) and not _stop['flag']:
        if not este_ora_de_lucru():
            sec = secunde_pana_la_ora_de_lucru()
            log(f"Nu e ora de lucru. Aștept {int(sec/60)} minute...")
            while sec > 0 and not _stop['flag']:
                așteaptă = min(sec, 300)
                time.sleep(așteaptă)
                sec -= așteaptă
                if _stop['flag']:
                    break
            continue

        azi_str = datetime.now().strftime('%Y-%m-%d')
        if checkpoint_mem['_trimise_azi']['data'] != azi_str:
            checkpoint_mem['_trimise_azi'] = {'data': azi_str, 'count': 0}
            salveaza_checkpoint()
            limita_zi = get_daily_limit()
            log(f"Zi nouă: {azi_str} | Limita: {limita_zi}")

        if checkpoint_mem['_trimise_azi']['count'] >= limita_zi:
            log(f"Limita zilei atinsă ({checkpoint_mem['_trimise_azi']['count']}/{limita_zi}). Aștept până mâine.")
            time.sleep(1800)
            continue

        website, email = de_trimis[idx]
        nume = extrage_nume_companie(website)

        log(f"[{idx+1}/{len(de_trimis)}] Trimit către {email} (nume: {nume})...")
        ok, motiv = trimite_email(email, nume)

        if ok:
            checkpoint_mem[website] = 'SENT'
            checkpoint_mem['_trimise_azi']['count'] += 1
            salveaza_checkpoint()
            log(f"  [✓] Trimis. Total azi: {checkpoint_mem['_trimise_azi']['count']}/{limita_zi}")
            idx += 1

            if idx < len(de_trimis):
                pauza = random.uniform(PAUZA_MIN, PAUZA_MAX)
                log(f"  Pauză {int(pauza)}s...")
                rămas = pauza
                while rămas > 0 and not _stop['flag']:
                    așteaptă = min(rămas, 5)
                    time.sleep(așteaptă)
                    rămas -= așteaptă
        else:
            log(f"  [X] Eroare: {motiv}")
            if 'AUTH_ERROR' in (motiv or ''):
                log("  [!] Autentificare eșuată. Verifică parola. Oprește scriptul.")
                break
            checkpoint_mem[website] = f'ERROR: {motiv[:100]}'
            salveaza_checkpoint()
            idx += 1

    salveaza_checkpoint()
    log("Gata. Checkpoint salvat.")

if __name__ == "__main__":
    main()
