# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 BOBI SAS, France
# Distribué sous licence GNU GPL v3 (ou ultérieure) ; voir le fichier LICENSE.

"""AW-UE160 : paramètres pilotés, tirés de la spécification Panasonic.

Source unique : « AW-UE160 HD/4K Integrated Camera — Interface Specifications »
(Panasonic, 1er mars 2025), chapitre 8 (correspondance menu ↔ commande) et chapitre 9
(plages de données). Chaque entrée de `UE_SPEC` cite sa commande et sa plage telles que le
document les donne ; rien n'est deviné.

Ces paramètres sont déclarés `validated=False` : ils viennent de la documentation, pas
d'un aller-retour sur une caméra réelle. L'UI les marque « ⚠ » jusqu'à ce qu'on les ait
confrontés au matériel (onglet Console), conformément à la règle de `drivers/base.py`.
Exception : le groupe Audio, confronté à une AW-UE160 réelle (`VALIDATED_AUDIO`), porte
`validated=True` dans son `extra`.

Lecture groupée : la spec (§6-6) prévoit `GET /live/camdata.html`, qui renvoie TOUTES les
valeurs en une requête, au format des réponses (`OSA:0A:1`, `TLR:0`, `tAE1`…). Le pilote
la lit une fois par lecture de paramètres et ne retombe sur une requête par commande que
pour une valeur absente du lot.

Codecs (champ `codec` de `Spec`) :
  ("dec", w)          entier décimal sur `w` chiffres (0/1, 1..5…)
  ("hex", w, c)       hexadécimal sur `w` chiffres, CENTRÉ sur `c` : valeur = code − c
  ("pct", lo, hi)     hexa 3 chiffres, `lo`..`hi` ramené à 0..100 % (iris #AXI)
  ("ascii", n)        texte ASCII de `n` caractères, transmis en 2·n chiffres hexa
  ("recip", w)        hexadécimal sur `w` chiffres lu comme 1/x (obturateur), lecture seule
"""
from collections import namedtuple

# key, label, group, type, chan ("cam"/"ptz"), write (préfixe d'écriture, None = lecture
# seule), query, resp (préfixes de réponse admis), codec, extra (min/max/options/…), help
Spec = namedtuple("Spec", "key label group type chan write query resp codec extra help")

ONOFF = {"0": "OFF", "1": "ON"}


# Confronté au matériel : cf. le groupe Audio. Passé dans `extra`, il remplace le
# `validated=False` par défaut de `PanasonicAW._ue_spec_params`.
VALIDATED_AUDIO = {"validated": True}


def _enum(*labels, width=1, start=0):
    return {("%0*d" % (width, start + i)): lbl for i, lbl in enumerate(labels)}


UE_SPEC = [
    # --- Général -------------------------------------------------------------------------
    Spec("camera_title", "Nom de la caméra", "Général", "text", "cam", "OSJ:5C:", "QSJ:5C",
         ("OSJ:5C:",), ("ascii", 20), {"bulk": False},
         "OSJ:5C — 20 caractères ASCII (spec §9, OTHERS > CAMERA TITLE)."),
    Spec("shooting_mode", "Mode de prise de vue", "Général", "enum", "cam", "OSI:30:", "QSI:30",
         ("OSI:30:",), ("dec", 1), {"options": _enum("NORMAL", "LOW LIGHT")},
         "OSI:30 — 0 NORMAL, 1 LOW LIGHT (BASIC CONFIG > SHOOTING MODE)."),

    # --- Tally -----------------------------------------------------------------------------
    Spec("tally_enable", "Tally actif", "Tally", "bool", "ptz", "#TAE", "#TAE", ("tAE",),
         ("dec", 1), {}, "#TAE — 0 DISABLE, 1 ENABLE (TALLY > TALLY)."),
    Spec("tally_red", "Tally rouge", "Tally", "bool", "cam", "TLR:", "QLR", ("OLR:", "TLR:"),
         ("dec", 1), {"bulk": False}, "TLR (lecture QLR) — R-Tally OFF/ON. Équivalent à #DA."),
    Spec("tally_green", "Tally vert", "Tally", "bool", "cam", "TLG:", "QLG", ("OLG:", "TLG:"),
         ("dec", 1), {"bulk": False}, "TLG (lecture QLG) — G-Tally OFF/ON."),
    Spec("tally_yellow", "Tally jaune", "Tally", "bool", "cam", "TLY:", "QLY", ("OLY:", "TLY:"),
         ("dec", 1), {"bulk": False}, "TLY (lecture QLY) — Y-Tally OFF/ON."),
    Spec("tally_brightness", "Luminosité du tally", "Tally", "enum", "cam", "OSA:D3:", "QSA:D3",
         ("OSA:D3:",), ("dec", 1), {"options": _enum("LOW", "MID", "HIGH")},
         "OSA:D3 — 0 LOW, 1 MID, 2 HIGH (TALLY > TALLY BRIGHTNESS)."),

    # --- Mire --------------------------------------------------------------------------------
    Spec("color_bar", "Mire de barres", "Mire", "bool", "cam", "DCB:", "QBR", ("OBR:",),
         ("dec", 1), {"bulk": False}, "DCB (lecture QBR → OBR) — barres OFF/ON."),
    Spec("bar_type", "Type de mire", "Mire", "enum", "cam", "OSD:BA:", "QSD:BA", ("OSD:BA:",),
         ("dec", 1), {"options": _enum("TYPE2 : FULL", "TYPE1 : SMPTE", "TYPE3 : ARIB (MULTI)")},
         "OSD:BA — 0 FULL, 1 SMPTE, 2 ARIB (BAR > COLOR BAR TYPE)."),
    Spec("bar_tone", "Tonalité sur la mire", "Mire", "bool", "cam", "OSJ:27:", "QSJ:27",
         ("OSJ:27:",), ("dec", 1), {}, "OSJ:27 — tonalité audio avec la mire (BAR > TONE)."),

    # --- Audio (spec p. 43, menu AUDIO) --------------------------------------------------------
    # Entrées et volumes sont des commandes À DEUX DONNÉES : la première désigne l'entrée
    # (0 INPUT1, 1 INPUT2) ou le canal (0 CH1, 1 CH2), la seconde la valeur. Elle fait donc
    # partie du préfixe : écriture `OSL:1C:0:2`, lecture `QSL:1C:0` → `OSL:1C:0:2`.
    # VALIDÉ sur une AW-UE160 réelle (firmware V01.67) le 2026-12-15 : les 11 commandes
    # répondent avec la première donnée (`QSL:1C:0` → `OSL:1C:0:0`), camdata les liste sous
    # la même forme (volumes écrits `0x80` dans camdata, `80` en requête : les deux se
    # lisent), écriture puis relecture de chaque paramètre, entrée 1 / entrée 2 et CH1 / CH2
    # indépendants, MIC+48V sur chaque entrée. Un réglage indisponible dans l'état courant
    # (gain micro d'une entrée en LINE, niveau ligne d'une entrée en MIC) répond ER2 et ne
    # change rien.
    Spec("audio", "Audio", "Audio", "bool", "cam", "OSA:D0:", "QSA:D0", ("OSA:D0:",),
         ("dec", 1), VALIDATED_AUDIO, "OSA:D0 — 0 OFF, 1 ON (AUDIO > AUDIO)."),
    *[s for n in (1, 2) for s in (
        Spec("audio_in%d_select" % n, "Entrée %d : sélection" % n, "Audio", "enum", "cam",
             "OSL:1C:%d:" % (n - 1), "QSL:1C:%d" % (n - 1), ("OSL:1C:%d:" % (n - 1),),
             ("dec", 1), dict(VALIDATED_AUDIO, options=_enum("LINE", "MIC", "MIC+48V"), bulk=False),
             "OSL:1C:%d — 0 LINE, 1 MIC, 2 MIC+48V (AUDIO > INPUT%d SETTING > INPUT SELECT). "
             "MIC+48V envoie l'alimentation fantôme sur l'entrée : exclu du rappel groupé."
             % (n - 1, n)),
        Spec("audio_in%d_mic_gain" % n, "Entrée %d : gain micro" % n, "Audio", "enum", "cam",
             "OSL:1D:%d:" % (n - 1), "QSL:1D:%d" % (n - 1), ("OSL:1D:%d:" % (n - 1),),
             ("dec", 1), dict(VALIDATED_AUDIO, options=_enum("60dB", "40dB")),
             "OSL:1D:%d — 0 60dB, 1 40dB (AUDIO > INPUT%d SETTING > MIC GAIN). Sans effet "
             "quand l'entrée est en LINE." % (n - 1, n)),
        Spec("audio_in%d_line_level" % n, "Entrée %d : niveau ligne" % n, "Audio", "enum", "cam",
             "OSA:D4:%d:" % (n - 1), "QSA:D4:%d" % (n - 1), ("OSA:D4:%d:" % (n - 1),),
             ("dec", 1), dict(VALIDATED_AUDIO, options=_enum("+4dB", "0dB")),
             "OSA:D4:%d — 0 +4dB, 1 0dB (AUDIO > INPUT%d SETTING > LINE LEVEL). Sans effet "
             "quand l'entrée est en MIC ou MIC+48V." % (n - 1, n)),
    )],
    Spec("audio_ch_select", "Sortie : affectation des canaux", "Audio", "enum", "cam", "OSL:1E:",
         "QSL:1E", ("OSL:1E:",), ("dec", 1),
         dict(VALIDATED_AUDIO, options=_enum("INPUT1/INPUT2", "INPUT1", "INPUT2")),
         "OSL:1E — 0 INPUT1/INPUT2, 1 INPUT1, 2 INPUT2 (AUDIO > OUTPUT SETTING > CH SELECT)."),
    *[Spec("audio_ch%d_level" % n, "Sortie : volume CH%d" % n, "Audio", "int", "cam",
           "OSA:D5:%d:" % (n - 1), "QSA:D5:%d" % (n - 1), ("OSA:D5:%d:" % (n - 1),),
           ("hex", 2, 0x80), dict(VALIDATED_AUDIO, min=-40, max=20, step=1, big=5, unit="dB"),
           "OSA:D5:%d — 58h (−40 dB) … 80h (0 dB) … 94h (+20 dB), pas de 1 dB "
           "(AUDIO > OUTPUT SETTING > CH%d VOLUME LEVEL)." % (n - 1, n))
      for n in (1, 2)],
    Spec("audio_head_room", "Sortie : headroom", "Audio", "enum", "cam", "OSA:D6:", "QSA:D6",
         ("OSA:D6:",), ("dec", 1), dict(VALIDATED_AUDIO, options=_enum("FS-12dB", "FS-18dB", "FS-20dB")),
         "OSA:D6 — 0 FS-12dB, 1 FS-18dB, 2 FS-20dB (AUDIO > OUTPUT SETTING > HEAD ROOM)."),

    # --- Exposition ----------------------------------------------------------------------------
    Spec("iris", "Iris (ouverture)", "Exposition", "int", "ptz", "#AXI", "#AXI", ("axi",),
         ("pct", 0x555, 0xFFF), {"min": 0, "max": 100, "step": 1, "big": 5, "unit": "%",
                                 "color": True, "role": "iris", "order": 32},
         "#AXI — 555h (fermé) … FFFh (ouvert), affiché en % d'ouverture. Sans effet si l'iris "
         "auto est actif."),
    Spec("auto_iris", "Iris auto", "Exposition", "bool", "cam", "ORS:", "QRS", ("ORS:",),
         ("dec", 1), {"color": True, "order": 31}, "ORS (équivalent #D3) — iris auto OFF/ON."),
    Spec("picture_level", "Picture level", "Exposition", "int", "cam", "OSD:48:", "QSD:48",
         ("OSD:48:",), ("hex", 2, 0x32), {"min": -50, "max": 50, "step": 1, "big": 5, "color": True},
         "OSD:48 — 00h…32h…64h = −50…0…+50. Actif seulement avec iris, shutter ou AGC auto."),
    Spec("peak_ratio", "Peak ratio (mesure)", "Exposition", "int", "cam", "OSL:29:", "QSL:29",
         ("OSL:29:",), ("hex", 2, 0), {"min": 0, "max": 100, "step": 1, "big": 10},
         "OSL:29 — 00h…64h = 0…100."),
    Spec("iris_close_limit", "Limite de fermeture iris auto", "Exposition", "enum", "cam",
         "OSJ:C0:", "QSJ:C0", ("OSJ:C0:",), ("dec", 1),
         {"options": _enum("NORMAL", "F8", "F7", "F5.6")}, "OSJ:C0 — 0 NORMAL, 1 F8, 2 F7, 3 F5.6."),
    Spec("agc", "AGC (gain auto)", "Exposition", "bool", "cam", "OSL:26:", "QSL:26", ("OSL:26:",),
         ("dec", 1), {"color": True}, "OSL:26 — AGC OFF/ON."),
    Spec("agc_max_gain", "Gain max de l'AGC", "Exposition", "enum", "cam", "OSD:69:", "QSD:69",
         ("OSD:69:",), ("dec", 2), {"options": {"01": "6 dB", "02": "12 dB"}},
         "OSD:69 — 01 = 6 dB, 02 = 12 dB."),
    Spec("shutter_sw", "Obturateur", "Exposition", "bool", "cam", "OSG:59:", "QSG:59",
         ("OSG:59:",), ("dec", 1), {"color": True}, "OSG:59 — SHUTTER SW OFF/ON."),
    Spec("shutter_mode", "Mode d'obturation", "Exposition", "enum", "cam", "OSJ:03:", "QSJ:03",
         ("OSJ:03:",), ("dec", 1), {"options": _enum("OFF", "STEP", "SYNCHRO", "ELC")},
         "OSJ:03 — 0 OFF, 1 STEP, 2 SYNCHRO, 3 ELC."),
    Spec("auto_shutter", "Obturateur auto", "Exposition", "bool", "cam", "OSL:2E:", "QSL:2E",
         ("OSL:2E:",), ("dec", 1), {}, "OSL:2E — inactif si l'obturateur est OFF."),
    Spec("auto_shutter_limit", "Limite de l'obturateur auto", "Exposition", "enum", "cam",
         "OSD:BF:", "QSD:BF", ("OSD:BF:",), ("dec", 1),
         {"options": {"2": "1/100", "3": "1/120", "4": "1/250"}},
         "OSD:BF — 2 = 1/100, 3 = 1/120, 4 = 1/250."),
    Spec("shutter_speed", "Vitesse d'obturation", "Exposition", "text", "cam", None, "QSJ:06",
         ("OSJ:06:",), ("recip", 4), {},
         "OSJ:06 — 0001h…07D0h = 1/1…1/2000. LECTURE SEULE : la caméra n'accepte que ses "
         "crans, dont la table dépend du format."),

    # --- Balance des blancs ------------------------------------------------------------------
    Spec("atw", "ATW (balance auto continue)", "Balance des blancs", "bool", "cam", "OSL:2A:",
         "QSL:2A", ("OSL:2A:",), ("dec", 1), {"color": True}, "OSL:2A — ATW OFF/ON."),
    Spec("wb_mode", "Mode de balance des blancs", "Balance des blancs", "enum", "cam", "OSL:2B:",
         "QSL:2B", ("OSL:2B:",), ("dec", 1),
         {"options": _enum("AWB A", "AWB B", "PRESET 3200K", "PRESET 5600K", "VAR"),
          "color": True, "order": 40},
         "OSL:2B — 0 AWB A, 1 AWB B, 2 3200K, 3 5600K, 4 VAR. Inactif quand l'ATW est ON. "
         "Écrit AVANT les gains et la température (ordre de restauration)."),
    Spec("atw_speed", "Vitesse ATW", "Balance des blancs", "enum", "cam", "OSI:25:", "QSI:25",
         ("OSI:25:",), ("dec", 1), {"options": _enum("NORMAL", "SLOW", "FAST")},
         "OSI:25 — 0 NORMAL, 1 SLOW, 2 FAST (actif si ATW ON)."),
    Spec("shockless_wb", "Shockless WB", "Balance des blancs", "bool", "cam", "OSL:2C:", "QSL:2C",
         ("OSL:2C:",), ("dec", 1), {}, "OSL:2C — transition douce de la balance."),

    # --- Gamma -------------------------------------------------------------------------------
    Spec("gamma_sw", "Gamma", "Gamma", "bool", "cam", "OSA:0A:", "QSA:0A", ("OSA:0A:",),
         ("dec", 1), {"color": True}, "OSA:0A — inactif en V-LOG ou HDR."),
    Spec("gamma_mode", "Courbe de gamma", "Gamma", "enum", "cam", "OSJ:D7:", "QSJ:D7",
         ("OSJ:D7:",), ("dec", 2), {"options": _enum("HD", "NORMAL", "CINEMA1", "CINEMA2", width=2),
                                    "color": True},
         "OSJ:D7 — 00 HD, 01 NORMAL, 02 CINEMA1, 03 CINEMA2."),
    Spec("master_gamma", "Gamma maître (×0,01)", "Gamma", "int", "cam", "OSA:6A:", "QSA:6A",
         ("OSA:6A:",), ("hex", 2, 0x58 - 15), {"min": 15, "max": 75, "step": 1, "big": 5,
                                               "color": True},
         "OSA:6A — 58h…94h = 0,15…0,75, affiché en centièmes (45 = 0,45)."),
    Spec("black_gamma_sw", "Black gamma", "Gamma", "bool", "cam", "OSA:0B:", "QSA:0B",
         ("OSA:0B:",), ("dec", 1), {"color": True}, "OSA:0B — black gamma OFF/ON."),
    Spec("black_gamma_r", "Black gamma", "Gamma", "int", "cam", "OSA:08:", "QSA:08", ("OSA:08:",),
         ("hex", 2, 0x80), {"min": -20, "max": 20, "step": 1, "big": 5, "color": True,
                            "triplet": "bgamma", "channel": "R"},
         "OSA:08 — R black gamma, 6Ch…80h…94h = −20…0…+20."),
    Spec("black_gamma_b", "Black gamma", "Gamma", "int", "cam", "OSA:09:", "QSA:09", ("OSA:09:",),
         ("hex", 2, 0x80), {"min": -20, "max": 20, "step": 1, "big": 5, "color": True,
                            "triplet": "bgamma", "channel": "B"},
         "OSA:09 — B black gamma, 6Ch…80h…94h = −20…0…+20."),

    # --- Knee / White clip -----------------------------------------------------------------
    Spec("knee_sw", "Knee", "Knee", "bool", "cam", "OSL:45:", "QSL:45", ("OSL:45:",), ("dec", 1),
         {"color": True}, "OSL:45 — knee OFF/ON (inactif en V-LOG ou HDR)."),
    Spec("knee_mode", "Mode knee", "Knee", "enum", "cam", "OSL:46:", "QSL:46", ("OSL:46:",),
         ("dec", 1), {"options": _enum("MANUAL", "AUTO"), "color": True},
         "OSL:46 — 0 MANUAL, 1 AUTO. Point et pente ne s'appliquent qu'en MANUAL."),
    Spec("white_clip_sw", "White clip", "Knee", "bool", "cam", "OSA:2E:", "QSA:2E", ("OSA:2E:",),
         ("dec", 1), {"color": True}, "OSA:2E — white clip OFF/ON."),
    Spec("white_clip_level", "Niveau de white clip", "Knee", "int", "cam", "OSA:2A:", "QSA:2A",
         ("OSA:2A:",), ("hex", 2, 0), {"min": 80, "max": 109, "step": 1, "unit": "%",
                                       "color": True},
         "OSA:2A — 50h…6Dh = 80…109 %."),

    # --- Détail / Image ------------------------------------------------------------------------
    Spec("detail_peak_freq", "Fréquence de crête du détail", "Détail", "int", "cam", "OSG:30:",
         "QSG:30", ("OSG:30:",), ("hex", 2, 0), {"min": 1, "max": 8, "step": 1, "color": True},
         "OSG:30 — 01h…08h = 1…8 (actif si détail ON)."),
    Spec("drs", "DRS", "Image", "bool", "cam", "OSA:0D:", "QSA:0D", ("OSA:0D:",), ("dec", 1),
         {"color": True}, "OSA:0D — Dynamic Range Stretcher OFF/ON."),
    Spec("drs_depth", "Profondeur DRS", "Image", "int", "cam", "OSL:4B:", "QSL:4B", ("OSL:4B:",),
         ("dec", 1), {"min": 1, "max": 5, "step": 1, "color": True}, "OSL:4B — 1…5."),
    Spec("dnr", "Réduction de bruit (DNR)", "Image", "bool", "cam", "OSD:3A:", "QSD:3A",
         ("OSD:3A:",), ("dec", 2), {"color": True}, "OSD:3A — 00 OFF, 01 ON."),
    Spec("dnr_level", "Niveau DNR", "Image", "int", "cam", "OSG:B5:", "QSG:B5", ("OSG:B5:",),
         ("dec", 1), {"min": 1, "max": 5, "step": 1, "color": True}, "OSG:B5 — 1…5."),
    Spec("flare", "Flare", "Image", "bool", "cam", "OSA:11:", "QSA:11", ("OSA:11:",), ("dec", 1),
         {"color": True}, "OSA:11 — flare OFF/ON."),
    Spec("chroma_sw", "Chroma", "Matrice/Chroma", "bool", "cam", "OSG:93:", "QSG:93",
         ("OSG:93:",), ("dec", 1), {"color": True},
         "OSG:93 — interrupteur du niveau de chroma (le niveau lui-même reste OSD:B0)."),
    Spec("matrix_sw", "Matrice linéaire", "Matrice/Chroma", "bool", "cam", "OSA:84:", "QSA:84",
         ("OSA:84:",), ("dec", 1), {"color": True}, "OSA:84 — matrice OFF/ON."),
    Spec("preset_matrix", "Matrice préréglée", "Matrice/Chroma", "enum", "cam", "OSE:31:",
         "QSE:31", ("OSE:31:",), ("dec", 1),
         {"options": _enum("NORMAL", "CINEMA1", "CINEMA2", "USER", "HD"), "color": True},
         "OSE:31 — 0 NORMAL, 1 CINEMA1, 2 CINEMA2, 3 USER, 4 HD."),

    # --- Optique -------------------------------------------------------------------------------
    Spec("nd_filter_sel", "Filtre ND", "Optique", "enum", "cam", "OFT:", "QFT", ("OFT:",),
         ("dec", 1), {"options": _enum("THROUGH", "1/4", "1/16", "1/64"), "color": True},
         "OFT — 0 THROUGH, 1 1/4, 2 1/16, 3 1/64."),
    Spec("ois", "Stabilisateur (O.I.S.)", "Optique", "bool", "cam", "OSL:8B:", "QSL:8B",
         ("OSL:8B:",), ("dec", 1), {}, "OSL:8B — O.I.S. OFF/ON."),
    Spec("ois_mode", "Mode du stabilisateur", "Optique", "enum", "cam", "OIS:", "QIS", ("OIS:",),
         ("dec", 1), {"options": _enum("OFF", "O.I.S (STABLE)", "O.I.S (PAN/TILT)",
                                       "HYBRID (STABLE)", "HYBRID (PAN/TILT)")},
         "OIS — 0 OFF, 1 O.I.S STABLE, 2 O.I.S PAN/TILT, 3 HYBRID STABLE, 4 HYBRID PAN/TILT."),
]

SPEC_BY_KEY = {s.key: s for s in UE_SPEC}


# -- codecs ---------------------------------------------------------------------------------

def decode(spec, raw):
    """Réponse brute (sans préfixe) → valeur typée. `None` si illisible."""
    if raw is None:
        return None
    raw = raw.strip()
    kind = spec.codec[0]
    try:
        if kind == "ascii":
            hx = raw.split(":")[0]
            txt = bytes.fromhex(hx[: 2 * spec.codec[1]]).split(b"\x00")[0]
            return txt.decode("ascii", "replace")
        if kind == "recip":
            n = int(raw, 16)
            return "1/%d" % n if n else None
        if kind == "pct":
            lo, hi = spec.codec[1], spec.codec[2]
            n = int(raw, 16)
            return max(0, min(100, int(round((n - lo) * 100.0 / (hi - lo)))))
        if kind == "hex":
            return int(raw, 16) - spec.codec[2]
        # dec
        n = int(raw, 16) if raw.lower().startswith("0x") else int(raw)
    except (ValueError, IndexError):
        return None
    if spec.type == "bool":
        return n != 0
    if spec.type == "enum":
        w = spec.codec[1]
        code = "%0*d" % (w, n)
        return code if code in spec.extra.get("options", {}) else None
    return n


def encode(spec, value):
    """Valeur → donnée à concaténer au préfixe d'écriture. Lève ValueError si hors bornes."""
    kind = spec.codec[0]
    ex = spec.extra
    if kind == "ascii":
        s = str(value or "")
        if any(ord(ch) > 126 or ord(ch) < 32 for ch in s):
            raise ValueError("caractères ASCII imprimables uniquement")
        b = s.encode("ascii")[: spec.codec[1]]
        return (b + b"\x00" * (spec.codec[1] - len(b))).hex().upper()
    if spec.type == "bool":
        return "%0*d" % (spec.codec[1], 1 if value in (True, 1, "1", "true", "on", "ON") else 0)
    if spec.type == "enum":
        v = str(value)
        opts = ex.get("options", {})
        if v not in opts:
            # tolère le libellé à la place du code
            v = next((c for c, lbl in opts.items() if lbl == str(value)), None)
            if v is None:
                raise ValueError("valeur hors liste : %r" % (value,))
        return v
    n = int(value)
    lo, hi = ex.get("min"), ex.get("max")
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise ValueError("%s hors bornes [%s, %s] : %s" % (spec.key, lo, hi, n))
    if kind == "pct":
        a, b = spec.codec[1], spec.codec[2]
        return "%03X" % int(round(a + (b - a) * n / 100.0))
    if kind == "hex":
        return "%0*X" % (spec.codec[1], n + spec.codec[2])
    if kind == "dec":
        return "%0*d" % (spec.codec[1], n)
    raise ValueError("paramètre en lecture seule : %s" % spec.key)


def parse_camdata(text):
    """Lignes de /live/camdata.html → liste de lignes nettoyées (ordre conservé)."""
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


def lookup(lines, prefixes):
    """Première ligne commençant par l'un des préfixes → la donnée qui suit, sinon None."""
    for p in prefixes:
        for ln in lines:
            if ln.startswith(p):
                return ln[len(p):]
    return None
