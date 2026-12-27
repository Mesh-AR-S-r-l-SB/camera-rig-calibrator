"""Interface languages: English strings in the code, Italian translations here."""
from __future__ import annotations

from .models import Language

_language = Language.EN


def set_language(code: str):
    """Selects the language; an unknown code means English."""
    global _language
    try:
        _language = Language(code)
    except ValueError:
        _language = Language.EN


def language() -> Language:
    """Code of the current language."""
    return _language


def tr(text: str) -> str:
    """`text` in the current language; placeholders are filled in by the caller."""
    return IT.get(text, text) if _language == Language.IT else text


IT = {
    # vision/board.py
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
    # vision/intrinsics.py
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
    # vision/extrinsics.py, extrinsics_session.py
    "“{name}” shares too few views with the other cameras":
        "«{name}» ha troppo poche viste in comune con le altre camere",
    "it looks the same upside down. Use a ChArUco, or a chessboard "
    "with an even number of corners on one side and an odd one on the other":
        "è uguale anche capovolto. Usa una ChArUco, o una scacchiera "
        "con un numero pari di angoli su un lato e dispari sull'altro",
    "“{name}” gives {new} images but was calibrated at {old}":
        "«{name}» fornisce immagini {new} ma è stata calibrata a {old}",
    "Target seen only by “{name}”: show it to at least two cameras":
        "Target visto solo da «{name}»: mostralo ad almeno due camere",
    "Target detected by {count} cameras - hold still":
        "Target rilevato da {count} camere - tieni fermo",
    "View {count} captured by {cameras} cameras": "Vista {count} acquisita da {cameras} camere",
    "Hold the target still to set the origin": "Tieni fermo il target per impostare l'origine",
    "Origin set, seen by {cameras}": "Origine impostata, vista da {cameras}",
    "The target at the origin cannot be used: set the origin again":
        "Il target nell'origine non è utilizzabile: imposta di nuovo l'origine",
    # ui/extrinsics_page.py
    "Place the target where the world starts, then press: x goes to the right of the "
    "print, y out of it, z towards its bottom":
        "Appoggia il target dove deve stare l'origine del mondo, poi premi: x va a destra "
        "della stampa, y esce dalla stampa, z va verso il basso della stampa",
    "Set origin": "Imposta origine",
    "Waiting for a still target…": "In attesa del target fermo…",
    "The cameras that see the origin need more views shared with the others":
        "Le camere che vedono l'origine hanno bisogno di altre viste in comune con le altre",
    "Set the origin to be able to save": "Imposta l'origine per poter salvare",
    "Views": "Viste",
    "RMS (px)": "RMS (px)",
    "Distance (mm)": "Distanza (mm)",
    "From the origin: check it with a ruler": "Dall'origine: verificala con un righello",
    "Save to the rig file (once every linked camera has {count} views)":
        "Salva nel file del rig (quando ogni camera collegata ha {count} viste)",
    "Poses · {count} views": "Pose · {count} viste",
    "Show the target to two or more cameras at a time":
        "Mostra il target a due o più camere alla volta",
    "{used} / {total} detections used": "{used} / {total} rilevamenti usati",
    "Not linked yet: {names}": "Non ancora collegate: {names}",
    "Leave without saving? The views collected will be lost.":
        "Uscire senza salvare? Le viste raccolte andranno perse.",
    "Cameras without a pose": "Camere senza posa",
    "These cameras will have no extrinsics: {names}. Save anyway?":
        "Queste camere non avranno estrinseci: {names}. Salvare comunque?",
    "Extrinsics saved in the rig": "Estrinseci salvati nel rig",
    # vision/sources.py
    "Cannot open source {source}": "Impossibile aprire la sorgente {source}",
    # storage/rig.py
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
    "Invalid data": "Dati non validi",
    "Camera “{name}” already exists": "La camera «{name}» esiste già",
    # ui/intrinsics_view.py
    "RMS reprojection": "RMS riproiezione",
    "Linearity error": "Errore di linearità",
    "Views used": "Viste usate",
    "Waiting for samples": "In attesa di campioni",
    # ui/rig_page.py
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
    "Extrinsic calibration: needs at least two cameras with valid intrinsics":
        "Calibrazione degli estrinseci: servono almeno due camere con intrinseci validi",
    "About…": "Informazioni su…",
    "Language": "Lingua",
    "Double-click a camera to calibrate its intrinsics":
        "Doppio clic su una camera per calibrarne gli intrinseci",
    "Cannot read the camera file": "File delle camere non leggibile",
    "3D view": "Vista 3D",
    "Camera list": "Elenco camere",
    "Drag to rotate, wheel to zoom, double-click to reset the view":
        "Trascina per ruotare, rotella per lo zoom, doppio clic per reimpostare la vista",
    "No camera has a pose yet: calibrate the rig first":
        "Nessuna camera ha ancora una posa: calibra prima il rig",
    # ui/rig_view.py
    "Grid: {step} mm": "Griglia: {step} mm",
    "Add camera": "Aggiungi camera",
    "Edit camera": "Modifica camera",
    "Save failed": "Salvataggio fallito",
    "Remove camera": "Rimuovi camera",
    "Remove “{name}” from the rig, including its calibration?":
        "Rimuovere «{name}» dal rig, compresa la sua calibrazione?",
    "Removal failed": "Rimozione fallita",
    "Export cameras": "Esporta camere",
    "Export failed": "Esportazione fallita",
    # rest of ui/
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
