# DFSS
Distributed File Storage System — projekt grupor në Inxhinieri Softuerike.

## Instalimi (Windows, PowerShell)

Kërkohet Python 3.14. Komandat ekzekutohen nga folderi kryesor.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Llogaritë

Faqja kryesore (`/`) ka hyrjen dhe regjistrimin. Llogaria e regjistruar ka rolin `user` dhe është joaktive derisa ta aktivizojë administratori te **Përdoruesit**, sepse sipas TOR-it (BR-01) qasja u lejohet vetëm anëtarëve të organizatës. Administratori i parë krijohet me `create_user.py`.

## Çelësi i sesioneve

Aplikacioni nuk niset pa `DFSS_SECRET_KEY`. Krijojeni një herë:

```powershell
$celesi = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
[Environment]::SetEnvironmentVariable("DFSS_SECRET_KEY", $celesi, "User")
$env:DFSS_SECRET_KEY = $celesi
```

Çelësi nuk vendoset në Git. Nëse ndryshohet, të gjithë duhet të hyjnë përsëri.

## Nisja

```powershell
.\.venv\Scripts\python.exe create_user.py   # krijon një llogari dhe pyet për rolin
.\.venv\Scripts\python.exe app.py
```

Adresa: http://127.0.0.1:5000/

| Variabli | Parazgjedhja | Kuptimi |
|---|---|---|
| `DFSS_SECRET_KEY` | (i detyrueshëm) | Nënshkruan cookie-t e sesionit |
| `DFSS_STORAGE_DIR` | `storage` | Folderi i databazave dhe skedarëve |
| `DFSS_AUTH_PROVIDER` | `local` | Vetëm `local` mbështetet |

## Testet

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Testet përdorin folderë të përkohshëm dhe nuk e prekin `storage/`.

## Lejet

| Leja mbi dosjen | Lejon |
|---|---|
| Lexim | Shikim, kërkim, shkarkim |
| Lexim dhe shkrim | Edhe ngarkim, fshirje në kosh, rikthim, krijim nëndosjesh |
| Udhëheqës i njësisë | Edhe dhënie e heqje lejesh, për dosjet e njësisë së vet |
| Pronar | Edhe caktim i njësisë, fshirje e dosjes së zbrazët |

- Lejet u jepen përdoruesve ose grupeve lokale dhe trashëgohen te nëndosjet. Vlen leja më e lartë; nuk ka leje mohuese.
- Njësia është një grup lokal. Pronari ia cakton dosjen njësisë, dhe drejtuesi i grupit me rolin `leader` i menaxhon lejet e saj.
- Tentimi pa leje kthen 403 me mesazhin “Nuk keni leje për këtë veprim” dhe regjistrohet në auditim.
- Skedari pa dosje është privat. Pronari i skedarit e mban qasjen në skedarin e vet edhe kur i hiqet leja mbi dosjen.
- Nëndosja i takon pronarit të dosjes kryesore, edhe kur e krijon dikush tjetër.

| Roli | Të drejtat shtesë |
|---|---|
| `user` | Asnjë |
| `leader` | Krijon grupe (njësi), i menaxhon ato dhe lejet e dosjeve të tyre |
| `data_officer` | Asnjë për momentin; sipas TOR-it cakton afatet e ruajtjes dhe nivelin Kritik (FR-09, FR-10) |
| `admin` | Paneli, auditimi, rolet, kuotat, aktivizimi, të gjitha grupet |

Roli `admin` nuk jep qasje në përmbajtjen e skedarëve. Admini mund ta shtojë veten në një grup dhe ta marrë qasjen e atij grupi; ky veprim regjistrohet në auditim.

## Kuotat

Kuota është 10 GB (10 000 000 000 bajte) për përdorues. Llogaritet madhësia logjike e skedarëve që ka ngarkuar vetë, përfshirë koshin deri në fshirjen përfundimtare. Replikat nuk llogariten. Hapësira rezervohet para shkrimit dhe lirohet nëse ngarkimi dështon.

## Për modulet e tjera

- Çdo rrugë e re kërkon automatikisht identifikim. Përdoruesi gjendet te `g.current_user`.
- Çdo POST, PUT, PATCH ose DELETE kërkon tokenin CSRF: fusha `csrf_token` ose header-i `X-CSRF-Token`. Në JavaScript përdorni `dfssRequest` nga `static/js/dfss.js`.
- Rifreskimi automatik i një faqeje duhet të dërgojë header-in `X-DFSS-Background: 1`, që të mos e zgjasë sesionin.
- `FileService.store_file` është vendi ku mund të lidhet ruajtja me chunks. Rezervimi i kuotës mbetet jashtë saj.

## Kufizimet e prototipit

- **AD/LDAP nuk është realizuar.** Hyrja bëhet me llogari lokale, prandaj FR-01 është plotësuar pjesërisht. Një ofrues LDAP shtohet te `src/auth/identity_provider.py`; duhen serveri, konfigurimi dhe krijimi i rreshtave lokalë për përdoruesit e direktorisë. TOR-i kërkon LDAPS, leximin e emrit të plotë dhe të grupeve, dhe që DFSS të mos ruajë fjalëkalime.
- **SQLite në vend të PostgreSQL** që parasheh TOR-i. Mjafton për një proces në një kompjuter.
- Aplikacioni duhet të ekzekutohet si një proces i vetëm, sepse `FileService` e mban metadata-n edhe në memorie.
- Serveri është ai zhvillimor i Flask, me `debug=True` dhe pa HTTPS. Mos e hapni në rrjet. Me HTTPS duhet edhe `SESSION_COOKIE_SECURE=True`.
- Sesioni ruhet në cookie të nënshkruar. Dalja e fshin nga shfletuesi, por një cookie e kopjuar më parë nuk anulohet nga serveri; bllokohet duke çaktivizuar llogarinë.
- Nuk ka kufizim të numrit të hyrjeve të gabuara ose të regjistrimeve, as ndryshim ose rivendosje fjalëkalimi.
