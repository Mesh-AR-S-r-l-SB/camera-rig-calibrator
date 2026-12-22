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

1. **Target**: scegli il tipo (scacchiera, cerchi, cerchi asimmetrici, ChArUco) e inserisci le dimensioni reali.
   Per la scacchiera si contano gli **angoli interni** (una scacchiera 10x7 quadrati = 9x6 angoli).
   Il pulsante *Genera target stampabile* crea un SVG in scala reale: stampalo al 100% e misura il lato.
2. **Sorgente**: camera (indice o URL RTSP), video o cartella di immagini. Premi *Avvia*.
3. Muovi il target in modo da riempire le 4 barre **X, Y, Dimensione, Inclinazione** (come in ROS).
   I campioni vengono acquisiti da soli, solo se il target è fermo e la posa è diversa dalle precedenti.
   Le zone già coperte si colorano di verde nell'anteprima.
4. A copertura completa il tasto **CALIBRA** diventa verde; con l'opzione attiva la calibrazione parte da sola.
5. Controlla RMS e *errore di linearità*, prova l'anteprima rettificata (slider alpha: 0 = ritaglia, 1 = tutti i pixel).
6. **SALVA** scrive in una sottocartella: `ost.yaml` (formato `camera_info` ROS), `opencv.yaml`, `report.txt` e le immagini dei campioni.

Modelli: `plumb_bob` (5 coeff.), `rational_polynomial` (8 coeff.), `equidistant` (fisheye).

## Note

- Calibra sempre alla risoluzione che userai in produzione: gli intrinseci dipendono da essa.
- Un RMS sotto circa 0.5 px è buono. Con meno di ~15 viste varie il risultato è poco affidabile.
- Da cartella o video il filtro di diversità e quello sul movimento sono disattivati per default.

## Test

```
.venv\Scripts\python -m pytest tests
```

Codice: `calibrator/core.py` (campioni, calibrazione, salvataggio), `board.py` (target e rilevamento), `sources.py`, `gui.py`.

## Eseguibile e CI

Eseguibile singolo (Windows): `.venv\Scripts\pip install pyinstaller` poi `.venv\Scripts\python -m PyInstaller --clean --noconfirm IntrinsicsCalibrator.spec` → `dist\IntrinsicsCalibrator.exe`.

Workflow Forgejo in `.github/workflows/` (letti sia da Forgejo sia da GitHub):
- `ci.yaml`: job `test` (pytest in container `python:3.11`, runner `any`) e, se passa, job `exe` (build + smoke test + artifact, runner con label `windows`).
- `release.yaml`: su tag `v*` testa, builda e crea la release con exe e sha256. Usa il secret `PACKAGE_TOKEN` (write:repository); se manca ripiega su `GITHUB_TOKEN` / token del job.

## Licenza

Apache 2.0, vedi [LICENSE](LICENSE) e [NOTICE](NOTICE).
