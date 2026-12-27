# Intrinsics Calibrator

[![ci](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/actions/workflows/ci.yaml/badge.svg)](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/actions/workflows/ci.yaml)
[![release](https://img.shields.io/github/v/release/Mesh-AR-S-r-l-SB/intrinsic-calibrator)](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/releases)
[![license](https://img.shields.io/github/license/Mesh-AR-S-r-l-SB/intrinsic-calibrator)](LICENSE)
![python](https://img.shields.io/badge/python-3.11-blue)


Tool grafico (PySide6 + OpenCV) per la calibrazione degli intrinseci di una camera, sul modello di `camera_calibration` di ROS.

## Avvio

```
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

## Uso

L'applicazione si apre sull'elenco delle **camere del rig**: aggiungile con nome, origine (indice o URL RTSP) e risoluzione, poi il doppio clic su una camera ne apre il calibratore degli intrinseci. *Calibra* (estrinseci) non è ancora disponibile. *← Rig* torna all'elenco.

1. **Target**: scegli il tipo (scacchiera, cerchi, cerchi asimmetrici, ChArUco) e inserisci le dimensioni reali.
   Per la scacchiera si contano gli **angoli interni** (una scacchiera 10x7 quadrati = 9x6 angoli).
   Il pulsante *SVG…* (accanto a *Tipo*) crea un SVG in scala reale: stampalo al 100% e misura il lato.
2. La camera si apre da sola (se non risponde c'è *Riprova*). Muovi il target in modo da riempire le 4 barre **X, Y, Dimensione, Inclinazione** (come in ROS).
   I campioni vengono acquisiti da soli, solo se il target è fermo e la posa è diversa dalle precedenti.
   Le zone già coperte si colorano di verde nell'anteprima.
3. A ogni campione (dal terzo) la calibrazione viene ricalcolata: il riquadro **Intrinseci** e l'anteprima rettificata si aggiornano (slider alpha: 0 = ritaglia, 1 = tutti i pixel).
   All'apertura di una camera già calibrata mostrano la calibrazione salvata.
4. **SALVA** si attiva con le 4 barre al 100% e scrive la calibrazione nella camera del rig; se ne ha già una chiede conferma.

I parametri di *Target* e *Calibrazione* valgono per tutte le camere e si salvano a ogni modifica in `%LOCALAPPDATA%\Mesh AR\calibrator.yaml`. Cambiare il target azzera i campioni.

Modelli: `plumb_bob` (5 coeff.), `rational_polynomial` (8 coeff.), `equidistant` (fisheye).

## Camere

Tutte le camere, calibrate o no, stanno in `%LOCALAPPDATA%\Mesh AR\cameras.yaml`.
*Esporta…* ne salva una copia in un percorso a scelta.
Una camera non ancora calibrata ha solo `source` e `resolution`.

```yaml
version: 1
cameras:
  sinistra:            # nome camera
    image_width: 1280
    image_height: 720
    # ... camera_matrix, distortion_*, rectification/projection_matrix come in camera_info
    source: '0'
    resolution: [1280, 720]
    rms: 0.21
    calibrated_at: '2026-12-27T10:00:00+01:00'
```

## Note

- Calibra sempre alla risoluzione che userai in produzione: gli intrinseci dipendono da essa.
- Un RMS sotto circa 0.5 px è buono. Con meno di ~15 viste varie il risultato è poco affidabile.

## Test

```
.venv\Scripts\python -m pytest tests
```

Codice: `calibrator/core.py` (campioni, calibrazione, salvataggio), `rig.py` (file delle camere), `rig_page.py` (pagina del rig), `intrinsics_view.py`, `settings.py`, `board.py` (target e rilevamento), `sources.py`, `gui.py`.

## Eseguibile e CI

Eseguibile singolo (Windows): `.venv\Scripts\pip install pyinstaller` poi `.venv\Scripts\python -m PyInstaller --clean --noconfirm IntrinsicsCalibrator.spec` → `dist\IntrinsicsCalibrator.exe`.

Workflow Forgejo in `.github/workflows/` (letti sia da Forgejo sia da GitHub):
- `ci.yaml`: job `test` (pytest in container `python:3.11`, runner `any`) e, se passa, job `exe` (build + smoke test + artifact, runner con label `windows`).
- `release.yaml`: su tag `v*` testa, builda e crea la release con exe e sha256. Usa il secret `PACKAGE_TOKEN` (write:repository); se manca ripiega su `GITHUB_TOKEN` / token del job.

## Licenza

Apache 2.0, vedi [LICENSE](LICENSE) e [NOTICE](NOTICE). Chi ridistribuisce il progetto o un derivato deve riportare il contenuto di `NOTICE`.

Le librerie incluse nell'eseguibile mantengono le proprie licenze: vedi [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
