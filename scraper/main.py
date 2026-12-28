import requests
import csv
import time
import random
import os
import json
import threading
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import base64

# --- CONFIGURARE ---
FISIER_CONTURI = 'conturi.json'
FISIER_INPUT = 'companii_srl_active.xlsx'
FISIER_OUTPUT = 'website_uri.csv'
FISIER_CHECKPOINT = 'progres_website.json'

COLOANA_IDNO = 'IDNO/ Cod fiscal'
COLOANA_NUME = 'Denumirea completă'

# --- SETARI DE TIMP ---
MIN_DELAY_API = 3.0
MAX_DELAY_API = 6.0
PROXY_STICKY_TIME = 30
MAX_TOTAL_WORKERS = 10

# --- LISTA DE PROXY-URI ---
PROXY_LIST_RAW = [
    "proxyscrapeuser:password@209.50.162.193:3129",
    "proxyscrapeuser:password@65.111.22.38:3129",
    "proxyscrapeuser:password@104.207.40.222:3129",
    "proxyscrapeuser:password@209.50.173.17:3129",
    "proxyscrapeuser:password@65.111.21.231:3129",
    "proxyscrapeuser:password@216.26.237.23:3129",
    "proxyscrapeuser:password@65.111.4.176:3129",
    "proxyscrapeuser:password@216.26.243.188:3129",
    "proxyscrapeuser:password@209.50.176.68:3129",
    "proxyscrapeuser:password@45.3.40.132:3129",
    "proxyscrapeuser:password@45.3.44.75:3129",
    "proxyscrapeuser:password@45.3.44.232:3129",
    "proxyscrapeuser:password@65.111.4.63:3129",
    "proxyscrapeuser:password@45.3.35.146:3129",
    "proxyscrapeuser:password@45.3.42.196:3129",
    "proxyscrapeuser:password@45.3.44.255:3129",
    "proxyscrapeuser:password@216.26.248.103:3129",
    "proxyscrapeuser:password@193.56.28.176:3129",
    "proxyscrapeuser:password@195.63.31.199:3129",
    "proxyscrapeuser:password@209.50.165.196:3129",
    "proxyscrapeuser:password@216.26.231.220:3129",
    "proxyscrapeuser:password@45.3.50.221:3129",
    "proxyscrapeuser:password@216.26.239.80:3129",
    "proxyscrapeuser:password@104.207.42.159:3129",
    "proxyscrapeuser:password@45.3.53.148:3129",
    "proxyscrapeuser:password@45.3.45.36:3129",
    "proxyscrapeuser:password@45.3.49.5:3129",
    "proxyscrapeuser:password@45.3.62.210:3129",
    "proxyscrapeuser:password@104.207.47.76:3129",
    "proxyscrapeuser:password@45.3.34.16:3129",
    "proxyscrapeuser:password@65.111.7.25:3129",
    "proxyscrapeuser:password@45.3.43.197:3129",
    "proxyscrapeuser:password@104.207.40.243:3129",
    "proxyscrapeuser:password@65.111.11.195:3129",
    "proxyscrapeuser:password@216.26.242.231:3129",
    "proxyscrapeuser:password@65.111.20.84:3129",
    "proxyscrapeuser:password@216.26.231.156:3129",
    "proxyscrapeuser:password@104.207.47.65:3129",
    "proxyscrapeuser:password@45.3.44.170:3129",
    "proxyscrapeuser:password@193.56.28.94:3129",
    "proxyscrapeuser:password@216.26.228.92:3129",
    "proxyscrapeuser:password@209.50.168.203:3129",
    "proxyscrapeuser:password@65.111.12.9:3129",
    "proxyscrapeuser:password@209.50.181.149:3129",
    "proxyscrapeuser:password@216.26.236.93:3129",
    "proxyscrapeuser:password@216.26.230.159:3129",
    "proxyscrapeuser:password@209.50.179.31:3129",
    "proxyscrapeuser:password@65.111.13.211:3129",
    "proxyscrapeuser:password@104.207.46.205:3129",
    "proxyscrapeuser:password@45.3.46.156:3129",
    "proxyscrapeuser:password@216.26.224.62:3129",
    "proxyscrapeuser:password@65.111.3.64:3129",
    "proxyscrapeuser:password@209.50.191.104:3129",
    "proxyscrapeuser:password@216.26.247.2:3129",
    "proxyscrapeuser:password@216.26.229.173:3129",
    "proxyscrapeuser:password@45.3.44.125:3129",
    "proxyscrapeuser:password@65.111.21.235:3129",
    "proxyscrapeuser:password@216.26.242.172:3129",
    "proxyscrapeuser:password@216.26.245.238:3129",
    "proxyscrapeuser:password@45.3.39.117:3129",
    "proxyscrapeuser:password@209.50.173.225:3129",
    "proxyscrapeuser:password@45.3.32.81:3129",
    "proxyscrapeuser:password@209.50.160.74:3129",
    "proxyscrapeuser:password@216.26.249.156:3129",
    "proxyscrapeuser:password@45.3.38.75:3129",
    "proxyscrapeuser:password@45.3.51.211:3129",
    "proxyscrapeuser:password@45.3.46.210:3129",
    "proxyscrapeuser:password@216.26.232.84:3129",
    "proxyscrapeuser:password@45.3.46.13:3129",
    "proxyscrapeuser:password@45.3.46.189:3129",
    "proxyscrapeuser:password@216.26.248.230:3129",
    "proxyscrapeuser:password@209.50.184.43:3129",
    "proxyscrapeuser:password@104.207.61.207:3129",
    "proxyscrapeuser:password@45.3.33.55:3129",
    "proxyscrapeuser:password@209.50.171.170:3129",
    "proxyscrapeuser:password@216.26.251.80:3129",
    "proxyscrapeuser:password@209.50.160.244:3129",
    "proxyscrapeuser:password@104.207.40.133:3129",
    "proxyscrapeuser:password@209.50.178.193:3129",
    "proxyscrapeuser:password@104.207.61.222:3129",
    "proxyscrapeuser:password@217.181.90.109:3129",
    "proxyscrapeuser:password@216.26.225.220:3129",
    "proxyscrapeuser:password@104.207.34.220:3129",
    "proxyscrapeuser:password@209.50.190.134:3129",
    "proxyscrapeuser:password@209.50.178.114:3129",
    "proxyscrapeuser:password@45.3.51.48:3129",
    "proxyscrapeuser:password@65.111.10.161:3129",
    "proxyscrapeuser:password@216.26.240.94:3129",
    "proxyscrapeuser:password@45.3.36.84:3129",
    "proxyscrapeuser:password@104.207.57.173:3129",
    "proxyscrapeuser:password@65.111.0.70:3129",
    "proxyscrapeuser:password@65.111.22.128:3129",
    "proxyscrapeuser:password@65.111.23.104:3129",
    "proxyscrapeuser:password@45.3.47.127:3129",
    "proxyscrapeuser:password@45.3.54.219:3129",
    "proxyscrapeuser:password@216.26.235.189:3129",
    "proxyscrapeuser:password@216.26.232.186:3129",
    "proxyscrapeuser:password@45.3.40.11:3129",
    "proxyscrapeuser:password@104.207.53.37:3129",
    "proxyscrapeuser:password@104.207.41.127:3129"
]

# Starea globală a proxy-urilor
proxy_state = {
    "list": [f"http://{p}" for p in PROXY_LIST_RAW],
    "current": None,
    "last_used": 0,
    "tried_accounts": set(), # Conturi încercate pe proxy-ul curent
    "lock": threading.Lock()
}

def get_next_proxy(current_account_email=None):
    """Returnează un proxy. Dacă unul funcționează, îl păstrează pentru PROXY_STICKY_TIME secunde."""
    with proxy_state["lock"]:
        acum = time.time()

        # Dacă avem un proxy curent și nu a expirat timpul sticky, îl folosim pe el
        if proxy_state["current"] and (acum - proxy_state["last_used"] < PROXY_STICKY_TIME):
            return {"http": proxy_state["current"], "https": proxy_state["current"]}

        # Altfel, alegem unul nou
        if not proxy_state["list"]:
            print("[!] Lista de proxy-uri este goală. Folosesc IP-ul local.")
            return None

        p = proxy_state["list"].pop(0)
        proxy_state["current"] = p
        proxy_state["last_used"] = acum
        proxy_state["tried_accounts"] = set() # Resetăm conturile încercate pentru noul proxy

        # Îl punem la sfârșitul listei pentru a fi refolosit mai târziu
        proxy_state["list"].append(p)

        return {"http": p, "https": p}

def report_proxy_error(proxy_dict, account_email, is_critical_error=False):
    """
    Gestionează eroarea unui proxy.
    Elimină proxy-ul doar dacă au fost încercate toate conturile sau dacă eroarea e critică.
    """
    if not proxy_dict:
        return
    with proxy_state["lock"]:
        p = proxy_dict.get("http") or proxy_dict.get("https")
        if p != proxy_state["current"]:
            return # Nu e proxy-ul curent, ignorăm

        proxy_state["tried_accounts"].add(account_email)

        # Dacă am încercat deja toate conturile pe acest proxy, îl eliminăm
        # sau dacă e o eroare critică (ex: conexiune refuzată)
        if len(proxy_state["tried_accounts"]) >= len(acc_manager.conturi) or is_critical_error:
            if p in proxy_state["list"]:
                proxy_state["list"].remove(p)
                print(f"[!] Proxy eliminat după ce a eșuat pe toate conturile: {p}. Rămase: {len(proxy_state['list'])}")
            proxy_state["current"] = None
            proxy_state["tried_accounts"] = set()
        else:
            print(f"[*] Proxy-ul {p} a eșuat pentru contul {account_email}. Încerc următorul cont pe același proxy.")
            proxy_state["current"] = None # Forțăm schimbarea contului la următorul request

# --- GESTIONAREA CONTURILOR ---
class AccountManager:
    def __init__(self, fisier):
        self.conturi = []
        self.index_curent = 0
        self.lock = threading.Lock()

        if not os.path.exists(fisier):
            print(f"Eroare: Nu am găsit '{fisier}'.")
            exit(1)

        with open(fisier, 'r', encoding='utf-8') as f:
            date = json.load(f)
            for item in date:
                self.conturi.append({
                    "csrf": item["csrf"],
                    "session": item["session"],
                    "blocked_until": 0
                })

        print(f"[*] Am încărcat {len(self.conturi)} conturi.")

    def get_headers(self):
        with self.lock:
            acum = time.time()
            for i in range(len(self.conturi)):
                idx = (self.index_curent + i) % len(self.conturi)
                if self.conturi[idx]["blocked_until"] <= acum:
                    self.index_curent = idx
                    c = self.conturi[idx]
                    return self._build_headers(c["csrf"], c["session"])

            print("\n[!] Toate conturile sunt blocate. Fac reshuffle și le resetez pe toate...")
            random.shuffle(self.conturi)
            self.index_curent = 0
            for c in self.conturi:
                c["blocked_until"] = 0

            c = self.conturi[0]
            return self._build_headers(c["csrf"], c["session"])

    def report_429(self):
        with self.lock:
            c = self.conturi[self.index_curent]
            c["blocked_until"] = time.time() + 60
            self.index_curent = (self.index_curent + 1) % len(self.conturi)

    def _build_headers(self, csrf, session):
        cookie = f"csrftoken={csrf}; sessionid={session}; django_language=ro"
        return {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Cookie": cookie,
            "X-Csrftoken": csrf,
            "Referer": "https://data2b.md/ro/search",
            "Origin": "https://data2b.md",
        }

acc_manager = AccountManager(FISIER_CONTURI)

# --- LOCK PENTRU FISIERE ---
file_lock = threading.Lock()

# --- FUNCTII AUXILIARE ---
def getHash(idno):
    cipher = AES.new(b"AAAAAAAAAAAAAAAA", AES.MODE_CBC, b"BBBBBBBBBBBBBBBB")
    encrypted = cipher.encrypt(pad(str(idno).encode("utf-8"), AES.block_size))
    return base64.b64encode(base64.b64encode(encrypted)).decode("utf-8")

def get_details_from_api(hash_id):
    url = f"https://data2b.md/api/companies/{hash_id}/"

    while True:
        time.sleep(random.uniform(MIN_DELAY_API, MAX_DELAY_API))

        # Obținem headers (care includ contul curent) și proxy
        headers = acc_manager.get_headers()
        email_cont = headers['Cookie'].split('sessionid=')[1].split(';')[0] # Extragem un ID de sesiune pentru tracking
        proxies = get_next_proxy(email_cont)

        try:
            r = requests.get(url, headers=headers, proxies=proxies, timeout=15)
            if r.status_code == 200:
                return r.json()
            elif r.status_code == 429:
                acc_manager.report_429()
                report_proxy_error(proxies, email_cont, is_critical_error=False)  # Nu e critic, încercăm alt cont
            elif r.status_code in [401, 403]:
                time.sleep(1)
                report_proxy_error(proxies, email_cont, is_critical_error=True)  # Eroare critică, eliminăm proxy-ul
            else:
                return None
        except requests.exceptions.ProxyError:
            report_proxy_error(proxies, email_cont, is_critical_error=True)  # Conexiune refuzată, eliminăm
        except Exception:
            time.sleep(0.5)
            report_proxy_error(proxies, email_cont, is_critical_error=False)  # Timeout, poate fi temporar

def salveaza_rezultat(idno, row, status):
    with file_lock:
        if row:
            with open(FISIER_OUTPUT, 'a', newline='', encoding='utf-8') as f:
                csv.writer(f).writerow(row)

        checkpoint = {}
        if os.path.exists(FISIER_CHECKPOINT):
            try:
                with open(FISIER_CHECKPOINT, 'r', encoding='utf-8') as f: checkpoint = json.load(f)
            except Exception: pass

        checkpoint[str(idno)] = status
        temp_file = FISIER_CHECKPOINT + ".tmp"
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(checkpoint, f, indent=2)
        os.replace(temp_file, FISIER_CHECKPOINT)

def process_idno(idno, nume_excel):
    detalii = get_details_from_api(getHash(idno))
    if not detalii:
        return ("API_ERR", None)

    nume = detalii.get('name', nume_excel)
    website = None
    telefon = None

    if 'kompass' in detalii and detalii['kompass']:
        contacts = detalii['kompass'].get('contacts', {})
        if contacts.get('web'): website = contacts['web'][0][1]
        if contacts.get('phones'): telefon = contacts['phones'][0]

    if not website and 'contacts' in detalii:
        contacts = detalii.get('contacts', {})
        if contacts.get('web'): website = contacts['web'][0][1]
        if contacts.get('phones'): telefon = contacts['phones'][0]

    if not website:
        return ("NO_WEBSITE", None)

    return ("OK", [nume, telefon if telefon else "", website, idno])

def main():
    if not os.path.exists(FISIER_INPUT):
        print(f"Eroare: Nu am găsit '{FISIER_INPUT}'.")
        return

    print(f"Se încarcă '{FISIER_INPUT}'...")
    df = pd.read_excel(FISIER_INPUT)

    if COLOANA_IDNO not in df.columns:
        print(f"Eroare: Coloana '{COLOANA_IDNO}' nu există în Excel.")
        return
    if COLOANA_NUME not in df.columns:
        print(f"Eroare: Coloana '{COLOANA_NUME}' nu există în Excel.")
        return

    companii = []
    for _, row in df.iterrows():
        idno = str(row[COLOANA_IDNO]).strip()
        nume = str(row[COLOANA_NUME]).strip()
        if idno and idno != 'nan':
            companii.append((idno, nume))

    checkpoint = {}
    if os.path.exists(FISIER_CHECKPOINT):
        try:
            with open(FISIER_CHECKPOINT, 'r', encoding='utf-8') as f: checkpoint = json.load(f)
        except Exception: pass

    companii_de_procesat = [
        (idno, nume) for idno, nume in companii
        if checkpoint.get(idno) not in ["OK", "NO_WEBSITE", "INVALID"]
    ]

    total_ramase = len(companii_de_procesat)
    print(f"Companii rămase: {total_ramase}\n")
    if total_ramase == 0:
        print("Toate companiile au fost procesate!")
        return

    if not os.path.exists(FISIER_OUTPUT) or os.path.getsize(FISIER_OUTPUT) == 0:
        with open(FISIER_OUTPUT, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['Nume Companie', 'Telefon', 'Website', 'IDNO'])

    statistici = {"OK": 0, "NO_WEBSITE": 0, "API_ERR": 0, "INVALID": 0}
    start = time.time()

    with ThreadPoolExecutor(max_workers=MAX_TOTAL_WORKERS) as pool:
        futures = {pool.submit(process_idno, idno, nume): (idno, nume) for idno, nume in companii_de_procesat}

        for idx, future in enumerate(as_completed(futures), start=1):
            idno, nume = futures[future]
            try:
                status, row = future.result()
            except Exception as e:
                print(f"[{idx}/{total_ramase}] [X] Eroare thread {idno}: {e}")
                statistici["API_ERR"] += 1
                continue

            statistici[status] += 1

            if status == "OK":
                print(f"[{idx}/{total_ramase}] [+] {row[0]} -> {row[2]}")
                salveaza_rezultat(idno, row, "OK")
            elif status == "NO_WEBSITE":
                print(f"[{idx}/{total_ramase}] [-] Fără website, ignorat: {nume} ({idno})")
                salveaza_rezultat(idno, None, "NO_WEBSITE")
            elif status == "API_ERR":
                print(f"[{idx}/{total_ramase}] [!] Eroare API: {idno}")
            elif status == "INVALID":
                print(f"[{idx}/{total_ramase}] [X] IDNO invalid: {idno}")
                salveaza_rezultat(idno, None, "INVALID")

    durata = time.time() - start
    print(f"\n=== Gata în {durata:.1f}s ===")
    print(f"  Salvate (cu website): {statistici['OK']}")
    print(f"  Fără website (ignorate): {statistici['NO_WEBSITE']}")
    print(f"  Erori API (se reîncearcă): {statistici['API_ERR']}")
    print(f"  Fișier output: '{FISIER_OUTPUT}'")

if __name__ == "__main__":
    main()
