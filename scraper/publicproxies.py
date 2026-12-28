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
# Public proxies scraping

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
NUMAR_PROXY_DE_TESTAT = 300

# --- FUNCTII PENTRU PROXY ---
def incarca_proxy_din_github():
    url = "https://raw.githubusercontent.com/FusionProxies/free-proxy-list/main/proxies/http.txt"
    try:
        print("[*] Descarc lista de proxy-uri de pe GitHub...")
        r = requests.get(url, timeout=30)
        if r.status_code == 200:
            lista_bruta = r.text.strip().split('\n')
            proxy_list = [f"http://{p.strip()}" for p in lista_bruta if p.strip()]
            print(f"[*] Am descărcat {len(proxy_list)} proxy-uri.")
            return proxy_list
        else:
            return []
    except Exception as e:
        print(f"[!] Eroare rețea: {e}")
        return []

def gaseste_cele_mai_rapide_proxy(lista_proxy, numar_maxim, numar_de_testat=300):
    print(f"[*] Testez {numar_de_testat} proxy-uri pentru a găsi cele mai rapide {numar_maxim}...")
    lista_amestecata = random.sample(lista_proxy, min(len(lista_proxy), numar_de_testat))
    proxy_cu_timp = []

    for i, proxy in enumerate(lista_amestecata):
        try:
            start_time = time.time()
            r = requests.get("https://httpbin.org/ip", proxies={"http": proxy, "https": proxy}, timeout=5)
            end_time = time.time()
            if r.status_code == 200:
                timp_raspuns = end_time - start_time
                proxy_cu_timp.append((proxy, timp_raspuns))
        except Exception:
            pass

    proxy_cu_timp.sort(key=lambda x: x[1])
    cele_mai_rapide = [p[0] for p in proxy_cu_timp[:numar_maxim]]
    print(f"[*] Am găsit {len(proxy_cu_timp)} proxy-uri funcționale. Le folosesc pe cele mai rapide {len(cele_mai_rapide)}.")
    return cele_mai_rapide

# --- GESTIONAREA CONTURILOR ȘI PROXY-URILOR ---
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
            # Căutăm un cont liber
            for i in range(len(self.conturi)):
                idx = (self.index_curent + i) % len(self.conturi)
                if self.conturi[idx]["blocked_until"] <= acum:
                    self.index_curent = idx
                    c = self.conturi[idx]
                    return self._build_headers(c["csrf"], c["session"])

            # Dacă toate sunt blocate, facem reshuffle și resetăm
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

# --- STARE PROXY ---
class ProxyManager:
    def __init__(self, lista_proxy):
        self.lista = lista_proxy
        self.current = None
        self.last_used = 0
        self.lock = threading.Lock()

    def get_next_proxy(self):
        with self.lock:
            acum = time.time()
            # Dacă avem un proxy curent și nu a expirat timpul sticky, îl folosim
            if self.current and (acum - self.last_used < PROXY_STICKY_TIME):
                return {"http": self.current, "https": self.current}

            # Dacă lista e goală, returnăm None (IP local)
            if not self.lista:
                return None

            # Alegem un proxy nou (round-robin)
            p = self.lista.pop(0)
            self.current = p
            self.last_used = acum
            self.lista.append(p)
            return {"http": p, "https": p}

    def report_failed(self, proxy_dict):
        if not proxy_dict:
            return
        with self.lock:
            p = proxy_dict.get("http") or proxy_dict.get("https")
            if p in self.lista:
                self.lista.remove(p)
                print(f"[!] Proxy eliminat: {p}. Rămase: {len(self.lista)}")
            self.current = None

# --- INITIALIZARE ---
print("[*] Se inițializează conturile...")
acc_manager = AccountManager(FISIER_CONTURI)
numar_conturi = len(acc_manager.conturi)

print(f"[*] Se inițializează lista de proxy-uri (țintă: {numar_conturi})...")
PROXY_LIST_RAW = incarca_proxy_din_github()
if PROXY_LIST_RAW:
    PROXY_LIST = gaseste_cele_mai_rapide_proxy(PROXY_LIST_RAW, numar_maxim=numar_conturi, numar_de_testat=NUMAR_PROXY_DE_TESTAT)
else:
    PROXY_LIST = []

proxy_manager = ProxyManager(PROXY_LIST)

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
        headers = acc_manager.get_headers()
        proxies = proxy_manager.get_next_proxy()

        try:
            r = requests.get(url, headers=headers, proxies=proxies, timeout=15)
            if r.status_code == 200:
                return r.json()
            elif r.status_code == 429:
                acc_manager.report_429()
                proxy_manager.report_failed(proxies)
            elif r.status_code in [401, 403]:
                time.sleep(1)
                proxy_manager.report_failed(proxies)
            else:
                return None
        except Exception:
            time.sleep(0.5)
            proxy_manager.report_failed(proxies)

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
