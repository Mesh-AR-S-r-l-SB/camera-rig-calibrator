"""Interface languages: English strings in the code, Italian translations here."""
from __future__ import annotations

LANGUAGES = {"en": "English", "it": "Italiano"}

_language = "en"


def set_language(code: str):
    global _language
    _language = code if code in LANGUAGES else "en"


def language() -> str:
    return _language


def tr(text: str) -> str:
    """`text` in the current language; placeholders are filled in by the caller."""
    return IT.get(text, text) if _language == "it" else text


IT = {
    # board.py
    "Chessboard": "Scacchiera",
    "Circles (symmetric grid)": "Cerchi (griglia simmetrica)",
    "Asymmetric circles": "Cerchi asimmetrici",
    "ChArUco": "ChArUco",
    "Unknown pattern: {pattern}": "Pattern sconosciuto: {pattern}",
    "At least 3 columns and 3 rows are needed": "Servono almeno 3 colonne e 3 righe",
    "The square side must be positive": "Il lato del quadrato deve essere positivo",
    "The marker must be smaller than the square": "Il marker deve essere più piccolo del quadrato",
    "{dictionary} does not have enough markers for this board":
        "{dictionary} non ha abbastanza marker per questa board",
    # core.py
    "X": "X",
    "Y": "Y",
    "Size": "Dimensione",
    "Skew": "Inclinazione",
    "Pinhole - 5 coefficients (plumb_bob)": "Pinhole - 5 coefficienti (plumb_bob)",
    "Pinhole - 8 coefficients (rational)": "Pinhole - 8 coefficienti (rational)",
    "Fisheye (equidistant)": "Fisheye (equidistant)",
    "Resolution changed from {old} to {new}: reset the samples before going on":
        "Risoluzione cambiata da {old} a {new}: azzera i campioni prima di continuare",
    "Unknown model: {model}": "Modello sconosciuto: {model}",
    "At least 3 views are needed": "Servono almeno 3 viste",
    "Calibration does not converge: collect more varied views":
        "La calibrazione non converge: raccogli viste più varie",
    "Cannot encode {path}": "Impossibile codificare {path}",
    "Target: {pattern} {cols}x{rows}, side {side:g} mm":
        "Target: {pattern} {cols}x{rows}, lato {side:g} mm",
    "Model: {model}": "Modello: {model}",
    "RMS reprojection error: {rms:.4f} px": "Errore di riproiezione RMS: {rms:.4f} px",
    "Views used: {used}, rejected: {rejected}": "Viste usate: {used}, scartate: {rejected}",
    "rejected": "scartata",
    # sources.py
    "Cannot open source {source}": "Impossibile aprire la sorgente {source}",
    # rig.py
    "To calibrate": "Da calibrare",
    "Needs recalibration": "Da ricalibrare",
    "Calibrated": "Calibrata",
    "Intrinsics": "Intrinseci",
    "Extrinsics": "Estrinseci",
    "Resolution changed": "Risoluzione cambiata",
    "Source changed": "Origine cambiata",
    "{path} is not valid YAML:\n{error}": "{path} non è uno YAML valido:\n{error}",
    "{path} is not a camera file (version {version})":
        "{path} non è un file di camere (versione {version})",
    "Camera “{name}” already exists": "La camera «{name}» esiste già",
    # intrinsics_view.py
    "RMS reprojection": "RMS riproiezione",
    "Linearity error": "Errore di linearità",
    "Views used": "Viste usate",
    "Waiting for samples": "In attesa di campioni",
    # rig_page.py
    "Index (0, 1, ...) or RTSP/HTTP URL of the camera": "Indice camera (0, 1, ...), o URL RTSP/HTTP",
    "Name": "Nome",
    "Source": "Origine",
    "Resolution": "Risoluzione",
    "Status": "Stato",
    "Name already used in the rig": "Nome già usato nel rig",
    "Cameras": "Camere",
    "Add…": "Aggiungi…",
    "Edit…": "Modifica…",
    "Remove": "Rimuovi",
    "Export…": "Esporta…",
    "Save a copy of the camera file": "Salva una copia del file delle camere",
    "Calibrate": "Calibra",
    "Extrinsic calibration: not available yet": "Calibrazione degli estrinseci: non ancora disponibile",
    "About…": "Informazioni su…",
    "Language": "Lingua",
    "Double-click a camera to calibrate its intrinsics":
        "Doppio clic su una camera per calibrarne gli intrinseci",
    "Cannot read the camera file": "File delle camere non leggibile",
    "Add camera": "Aggiungi camera",
    "Edit camera": "Modifica camera",
    "Save failed": "Salvataggio fallito",
    "Remove camera": "Rimuovi camera",
    "Remove “{name}” from the rig, including its calibration?":
        "Rimuovere «{name}» dal rig, compresa la sua calibrazione?",
    "Removal failed": "Rimozione fallita",
    "Export cameras": "Esporta camere",
    "Export failed": "Esportazione fallita",
    # gui.py
    "Camera not available": "Camera non disponibile",
    "Error: {error}": "Errore: {error}",
    "Opening the camera…": "Apertura della camera…",
    "About": "Informazioni",
    "Developed by": "Sviluppato da",
    "VAT no.": "P.IVA",
    "Released under the Apache 2.0 licence": "Distribuito con licenza Apache 2.0",
    "Uses Qt and PySide6, OpenCV and FFmpeg": "Usa Qt e PySide6, OpenCV e FFmpeg",
    "Licences": "Licenze",
    "Target": "Target",
    "Generate a printable target (SVG)": "Genera target stampabile (SVG)",
    "Dictionary": "Dizionario",
    "Type": "Tipo",
    "Calibration": "Calibrazione",
    "Accept every view (no diversity filter)": "Accetta tutte le viste (no filtro diversità)",
    "Automatically reject outlier views": "Scarta automaticamente le viste anomale",
    "Maximum target movement between two frames (0 = off). Avoids blurred samples.":
        "Movimento massimo del target tra due frame (0 = disattivato). Evita campioni mossi.",
    "Model": "Modello",
    "Max movement": "Max movimento",
    "Advanced": "Avanzate",
    "Rectified preview": "Anteprima rettificata",
    "Scale (alpha)": "Scala (alpha)",
    "Retry": "Riprova",
    "Reset": "Azzera",
    "SAVE": "SALVA",
    "Save to the rig file (once the 4 bars are at 100%)":
        "Salva nel file del rig (quando le 4 barre sono al 100%)",
    "Ready": "Pronto",
    "Squares": "Quadrati",
    "Inner corners": "Angoli interni",
    "Circles": "Cerchi",
    "Horizontal (columns)": "Orizzontali (colonne)",
    "Vertical (rows)": "Verticali (righe)",
    "Side / marker": "Lato / marker",
    "Side / spacing": "Lato / passo",
    "Square side": "Lato del quadrato",
    "Marker side": "Lato del marker",
    "Coverage · {count} samples": "Copertura · {count} campioni",
    "Settings not saved: {error}": "Impostazioni non salvate: {error}",
    "Invalid target: {error}": "Target non valido: {error}",
    "Calibration saved in the rig": "Calibrazione salvata nel rig",
    "Unsaved data": "Dati non salvati",
    "Leave without saving? The samples of “{name}” will be lost.":
        "Uscire senza salvare? I campioni di «{name}» andranno persi.",
    "Camera closed": "Camera chiusa",
    "Target not detected": "Target non rilevato",
    "Invalid target": "Target non valido",
    "Target detected - hold still": "Target rilevato - tieni fermo",
    "Target detected - pose already captured, move or tilt it":
        "Target rilevato - posizione già acquisita, spostalo o inclinalo",
    "Sample {count} captured": "Campione {count} acquisito",
    "Calibrating…": "Calibrazione in corso…",
    "More varied views are needed to calibrate": "Servono viste più varie per calibrare",
    "Calibration from the current samples": "Calibrazione dai campioni attuali",
    "Camera already calibrated": "Camera già calibrata",
    "Replace the calibration of “{name}”?": "Sostituire la calibrazione di «{name}»?",
    "Calibration of “{name}” saved in the rig": "Calibrazione di «{name}» salvata nel rig",
    "Save target": "Salva target",
    "Print at 100% (actual size) and check the side with a ruler":
        "Stampa al 100% (dimensioni reali) e verifica il lato con un righello",
}
