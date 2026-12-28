import csv
import re
from urllib.parse import urlparse

FISIER_INPUT = 'website_emails.csv'
FISIER_OUTPUT = 'website_emails_curat.csv'
FISIER_DUPLICATE = 'website_emails_duplicate.csv'

def normalizeaza_website(url):
    """Normalizează URL-ul: scoate http/https, www., trailing slash, lowercase."""
    if not url:
        return ''
    url = url.strip().lower()
    # Scoate schema
    url = re.sub(r'^https?://', '', url)
    # Scoate www.
    url = re.sub(r'^www\.', '', url)
    # Scoate trailing slash
    url = url.rstrip('/')
    return url

def normalizeaza_email(email):
    """Normalizează emailul: lowercase, strip."""
    if not email:
        return ''
    return email.strip().lower()

def main():
    if not os.path.exists(FISIER_INPUT):
        print(f"Eroare: Nu am găsit '{FISIER_INPUT}'.")
        return

    with open(FISIER_INPUT, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        randuri = list(reader)

    print(f"Total rânduri în '{FISIER_INPUT}': {len(randuri)}")
    print(f"Coloane: {reader.fieldnames}")

    # Verifică coloanele
    if 'Website' not in reader.fieldnames or 'Email Găsit' not in reader.fieldnames:
        print("Eroare: CSV-ul trebuie să aibă coloanele 'Website' și 'Email Găsit'.")
        return

    # Deduplicare
    vazute = set()           # (website_normalizat, email_normalizat)
    website_uri_vazute = {}  # website_normalizat -> email (primul găsit)
    emailuri_vazute = {}     # email_normalizat -> website (primul găsit)

    randuri_curate = []
    randuri_duplicate = []

    for rand in randuri:
        website_orig = rand.get('Website', '').strip()
        email_orig = rand.get('Email Găsit', '').strip()

        if not website_orig or not email_orig:
            continue

        website_norm = normalizeaza_website(website_orig)
        email_norm = normalizeaza_email(email_orig)

        cheie = (website_norm, email_norm)

        # 1. Duplicat exact (website + email)
        if cheie in vazute:
            randuri_duplicate.append({**rand, 'Motiv': 'DUPLICATE_EXACT'})
            continue

        # 2. Același website cu alt email
        if website_norm in website_uri_vazute:
            email_existent = website_uri_vazute[website_norm]
            randuri_duplicate.append({**rand, 'Motiv': f'WEBSITE_DUPLICATE (deja: {email_existent})'})
            continue

        # 3. Același email pe alt website
        if email_norm in emailuri_vazute:
            website_existent = emailuri_vazute[email_norm]
            randuri_duplicate.append({**rand, 'Motiv': f'EMAIL_DUPLICATE (deja pe: {website_existent})'})
            continue

        # Rând valid
        vazute.add(cheie)
        website_uri_vazute[website_norm] = email_orig
        emailuri_vazute[email_norm] = website_orig
        randuri_curate.append({
            'Website': website_orig,
            'Email Găsit': email_orig,
        })

    # Scrie CSV-ul curat
    with open(FISIER_OUTPUT, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['Website', 'Email Găsit'])
        writer.writeheader()
        writer.writerows(randuri_curate)

    # Scrie duplicatele (pentru verificare manuală)
    if randuri_duplicate:
        fieldnames_dup = list(randuri[0].keys()) + ['Motiv']
        with open(FISIER_DUPLICATE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames_dup)
            writer.writeheader()
            writer.writerows(randuri_duplicate)

    print(f"\n=== Rezultat ===")
    print(f"  Rânduri curate: {len(randuri_curate)}")
    print(f"  Rânduri duplicate: {len(randuri_duplicate)}")
    print(f"  Fișier curat: '{FISIER_OUTPUT}'")
    if randuri_duplicate:
        print(f"  Fișier duplicate: '{FISIER_DUPLICATE}'")

    # Statistici pe motive
    if randuri_duplicate:
        from collections import Counter
        motive = Counter()
        for r in randuri_duplicate:
            motiv = r.get('Motiv', '')
            if motiv.startswith('DUPLICATE_EXACT'):
                motive['Duplicat exact (website + email)'] += 1
            elif motiv.startswith('WEBSITE_DUPLICATE'):
                motive['Website duplicat (alt email)'] += 1
            elif motiv.startswith('EMAIL_DUPLICATE'):
                motive['Email duplicat (alt website)'] += 1
        print("\n  Motive duplicate:")
        for motiv, count in motive.most_common():
            print(f"    - {motiv}: {count}")

if __name__ == "__main__":
    import os
    main()
