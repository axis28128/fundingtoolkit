import pandas as pd
import os

# --- CONFIGURARE ---
FISIER_INPUT = 'companiesasp.xlsx'
FISIER_OUTPUT = 'companii_srl_active.xlsx'

if not os.path.exists(FISIER_INPUT):
    print(f"Eroare: Nu am găsit fișierul '{FISIER_INPUT}'.")
    exit()

print(f"Se încarcă '{FISIER_INPUT}'...")

# Citim fișierul
df = pd.read_excel(FISIER_INPUT)

print(f"Total rânduri inițiale: {len(df)}")

# --- IDENTIFICAREA COLOANELOR ---
coloana_idno = None
coloana_lichidare = None
coloana_forma = None

for col in df.columns:
    col_lower = str(col).lower()
    if 'idno' in col_lower or 'cod fiscal' in col_lower:
        coloana_idno = col
    if 'lichidare' in col_lower or 'lichidării' in col_lower or 'radiere' in col_lower:
        coloana_lichidare = col
    if 'forma org' in col_lower or 'forma juridic' in col_lower or 'org./jurid' in col_lower:
        coloana_forma = col

# Verificăm dacă am găsit toate coloanele necesare
if not coloana_idno:
    print("Eroare: Nu am putut identifica coloana cu IDNO.")
    exit()
if not coloana_lichidare:
    print("Eroare: Nu am putut identifica coloana cu Data lichidării.")
    exit()
if not coloana_forma:
    print("Eroare: Nu am putut identifica coloana cu Forma org./jurid.")
    exit()

print(f"Coloane identificate:")
print(f"  - IDNO: '{coloana_idno}'")
print(f"  - Lichidare: '{coloana_lichidare}'")
print(f"  - Forma: '{coloana_forma}'")

# --- FILTRAREA ---
print("\nSe aplică filtrele...")

# 1. Eliminăm rândurile fără IDNO
df = df.dropna(subset=[coloana_idno])
df = df[df[coloana_idno].astype(str).str.strip() != '']
print(f"  După eliminarea IDNO-urilor goale: {len(df)} rânduri")

# 2. Eliminăm companiile lichidate
df = df[df[coloana_lichidare].isna() | (df[coloana_lichidare].astype(str).str.strip() == '')]
print(f"  După eliminarea companiilor lichidate: {len(df)} rânduri")

# 3. Păstrăm doar SRL-urile
# Verificăm dacă textul conține "SRL", "S.R.L." sau "Răspundere Limitată"
def este_srl(forma):
    if pd.isna(forma):
        return False
    forma_str = str(forma).upper()
    return ('SRL' in forma_str) or ('S.R.L' in forma_str) or ('RASPUNDERE LIMITATA' in forma_str) or ('RĂSPUNDERE LIMITATĂ' in forma_str)

df = df[df[coloana_forma].apply(este_srl)]
print(f"  După păstrarea doar a SRL-urilor: {len(df)} rânduri")

# --- SALVAREA ---
df.to_excel(FISIER_OUTPUT, index=False)

print(f"\nGata! Fișierul a fost salvat ca '{FISIER_OUTPUT}'.")
print(f"Total companii SRL active: {len(df)}")
