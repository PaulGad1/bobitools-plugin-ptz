# SPDX-License-Identifier: GPL-3.0-or-later
"""Pilote Panasonic AW-UE160 — vérifications HORS LIGNE, sans caméra.

Une caméra simulée répond comme la spécification Panasonic l'indique : requête `Qxx` →
`Oxx:…`, écriture `Oxx:…` → écho, lecture groupée `/live/camdata.html`. Le test prouve :

1. chaque paramètre déclaratif (`UE_SPEC`) fait l'aller-retour écriture → relecture, et
   ses bornes refusent une valeur hors plage ;
2. la lecture groupée camdata est utilisée (une seule requête HTTP pour tous les
   paramètres présents) et le repli unitaire marche quand camdata manque ;
3. les trois corrections : détail maître sur OSA:30 (pas OSJ:15), black gamma sur
   OSA:07 (pas OSI:3D), gains de balance routés selon OSL:2B (AWB A → OSJ:4B/4D/4C,
   AWB B → OSL:32/34/33, VAR → OSL:36/37/38).

Pourquoi ces données : l'état simulé met des valeurs DIFFÉRENTES sur l'ancienne et la
nouvelle commande de chaque correction (OSJ:15 ≠ OSA:30, OSI:3D ≠ OSA:07, OSJ:4B ≠
OSL:36), pour qu'un retour à l'ancienne commande se voie à la lecture.

Lancement : python3 tests/test_panasonic_ue160_spec.py  (sort en code 1 au premier échec)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from drivers import DriverError  # noqa: E402
from drivers import panasonic_aw  # noqa: E402
from drivers.panasonic_ue_spec import UE_SPEC, decode, encode  # noqa: E402

panasonic_aw.PanasonicAW._SETTLE_S = 0          # pas d'attente anti-rebond en test

# Requête de lecture → préfixe de réponse, pour les commandes dont la forme diffère.
_Q_ALIAS = {"QLR": "OLR:", "QLG": "OLG:", "QLY": "OLY:", "QBR": "OBR:", "QRS": "ORS:",
            "QIS": "OIS:", "QFT": "OFT:", "QAW": "OAW:"}
# Écriture → clé d'état (la lecture correspondante relit la même clé).
_W_ALIAS = {"TLR:": "OLR:", "TLG:": "OLG:", "TLY:": "OLY:", "DCB:": "OBR:"}


class FakeUE160(panasonic_aw.PanasonicAW):
    def __init__(self, state, camdata=True):
        super().__init__("192.0.2.10", model="AW-UE160")
        self.state = dict(state)       # préfixe de réponse ("OSA:0A:") → donnée
        self.calls = []
        self.with_camdata = camdata

    def _get(self, path, params=None, raw=False, session=None):
        self.calls.append((path, (params or {}).get("cmd")))
        if path == "/live/camdata.html":
            if not self.with_camdata:
                raise DriverError("HTTP 404 sur /live/camdata.html")
            return "\n".join(k + v for k, v in self.state.items())
        cmd = params["cmd"]
        if path == "/cgi-bin/aw_ptz":
            if cmd in ("#TAE", "#AXI"):
                pfx = {"#TAE": "tAE", "#AXI": "axi"}[cmd]
                return pfx + self.state.get(pfx, "0")
            for c, pfx in (("#TAE", "tAE"), ("#AXI", "axi")):
                if cmd.startswith(c):
                    self.state[pfx] = cmd[len(c):]
                    return pfx + self.state[pfx]
            return "ER1"
        if cmd in _Q_ALIAS:
            pfx = _Q_ALIAS[cmd]
            return pfx + self.state[pfx] if pfx in self.state else "ER1"
        if cmd.startswith("Q") and len(cmd) in (6, 8) and cmd[3] == ":":
            pfx = "O" + cmd[1:] + ":"                # QSL:1C:0 → OSL:1C:0: (deux données)
            return pfx + self.state[pfx] if pfx in self.state else "ER1"
        for w, pfx in _W_ALIAS.items():
            if cmd.startswith(w):
                self.state[pfx] = cmd[len(w):]
                return cmd
        if cmd.startswith("O") and cmd[3] == ":":
            if len(cmd) > 9 and cmd[6] == ":" and cmd[:9] in self.state:   # OSx:YY:n:data
                self.state[cmd[:9]] = cmd[9:]
            elif len(cmd) > 7 and cmd[6] == ":":        # OSx:YY:data
                self.state[cmd[:7]] = cmd[7:]
            else:                                         # OFT:x, ORS:x, OIS:x
                self.state[cmd[:4]] = cmd[4:]
            return cmd
        return "ER1"


def base_state():
    s = {}
    for sp in UE_SPEC:
        if sp.codec[0] == "ascii":
            s[sp.resp[0]] = "43414D2D41" + "00" * 15
        elif sp.codec[0] == "recip":
            s[sp.resp[0]] = "0x003C"
        elif sp.codec[0] == "pct":
            s[sp.resp[0]] = "FFF"
        elif sp.type == "enum":
            s[sp.resp[0]] = next(iter(sp.extra["options"]))
        elif sp.codec[0] == "hex":
            lo = sp.extra.get("min", 0)
            s[sp.resp[0]] = "%02X" % (max(lo, 0 if lo <= 0 <= sp.extra.get("max", 0) else lo)
                                      + sp.codec[2])
        else:
            s[sp.resp[0]] = "%0*d" % (sp.codec[1], sp.extra.get("min", 0) or 0)
    s.update({
        # corrections : anciennes et nouvelles commandes à des valeurs DIFFÉRENTES
        "OSA:30:": "87", "OSJ:15:": "0x80",           # détail : +7 (bon) vs 0 (ancien)
        "OSA:07:": "0x90", "OSI:3D:": "0x80",         # black gamma : +16 vs 0
        "OSL:2A:": "0", "OSL:2B:": "4", "OAW:": "9",  # balance VAR, ATW off
        "OSL:36:": "0x829", "OSL:37:": "0x800", "OSL:38:": "0x822",
        "OSJ:4B:": "0x800", "OSJ:4C:": "0x800", "OSJ:4D:": "0x800",
        "OSL:32:": "0x7F0", "OSL:33:": "0x810", "OSL:34:": "0x800",
        "OSI:20:": "0x012C0:0", "OSJ:4A:": "0x00C80:0", "OSL:2F:": "0x01450:0",
    })
    return s


FAIL = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAIL.append(msg)


def sample_value(sp):
    if sp.type == "bool":
        return True
    if sp.type == "enum":
        return list(sp.extra["options"])[-1]
    if sp.type == "text":
        return "REGIE-2"
    return sp.extra.get("max")


def test_spec_roundtrip():
    cam = FakeUE160(base_state())
    for sp in UE_SPEC:
        if sp.write is None:
            continue
        v = sample_value(sp)
        cam.write_param(sp.key, v)
        got = cam.read_params([sp.key])[sp.key]
        check(got == v, "aller-retour %s (%s) : écrit %r, relu %r" % (sp.key, sp.write, v, got))
        if sp.type == "int":
            try:
                cam.write_param(sp.key, sp.extra["max"] + 1)
                check(False, "%s : valeur hors bornes acceptée" % sp.key)
            except DriverError:
                check(True, "%s : valeur hors bornes refusée" % sp.key)


def test_codecs():
    sp = {s.key: s for s in UE_SPEC}
    check(decode(sp["master_gamma"], "0x76") == 45, "gamma maître 0x76 → 45 (0,45)")
    check(decode(sp["picture_level"], "0x41") == 15, "picture level 0x41 → +15")
    check(decode(sp["white_clip_level"], "0x64") == 100, "white clip 0x64 → 100 %")
    check(decode(sp["shutter_speed"], "0x003C") == "1/60", "obturateur 0x003C → 1/60")
    check(decode(sp["iris"], "555") == 0 and decode(sp["iris"], "FFF") == 100, "iris 555h/FFFh → 0/100 %")
    check(decode(sp["camera_title"], "43414D2D43" + "00" * 15) == "CAM-C", "titre hexa → CAM-C")
    check(encode(sp["camera_title"], "CAM-C") == "43414D2D43" + "00" * 15, "titre → 40 hexa")
    check(decode(sp["dnr"], "0x00") is False, "DNR 0x00 → OFF")
    check(encode(sp["agc_max_gain"], "12 dB") == "02", "enum par libellé → code")
    check(decode(sp["shutter_speed"], None) is None, "valeur absente → None (jamais 0)")


def test_camdata_batch_and_fallback():
    cam = FakeUE160(base_state())
    keys = [s.key for s in UE_SPEC]
    vals = cam.read_params(keys)
    http = [c for c in cam.calls]
    check(len(http) == 1 and http[0][0] == "/live/camdata.html",
          "lecture groupée : 1 requête pour %d paramètres (vu %d)" % (len(keys), len(http)))
    check(vals["camera_title"] == "CAM-A", "titre lu dans camdata")
    cam2 = FakeUE160(base_state(), camdata=False)
    vals2 = cam2.read_params(keys)
    check(vals2 == vals, "repli unitaire sans camdata : mêmes valeurs")


def test_audio():
    """Audio (spec p. 43) : la première donnée désigne l'entrée ou le canal. Les deux
    entrées et les deux canaux sont mis à des valeurs DIFFÉRENTES, pour qu'une écriture ou
    une lecture qui confondrait INPUT1 et INPUT2 (ou CH1 et CH2) se voie."""
    st = base_state()
    st.update({"OSL:1C:0:": "0", "OSL:1C:1:": "2", "OSA:D5:0:": "58", "OSA:D5:1:": "94"})
    sp = {s.key: s for s in UE_SPEC}
    for cd in (True, False):
        cam = FakeUE160(st, camdata=cd)
        v = cam.read_params(["audio_in1_select", "audio_in2_select",
                             "audio_ch1_level", "audio_ch2_level"])
        how = "camdata" if cd else "repli unitaire"
        check(v["audio_in1_select"] == "0" and v["audio_in2_select"] == "2",
              "%s : entrée 1 LINE, entrée 2 MIC+48V (vu %r)" % (how, v))
        check(v["audio_ch1_level"] == -40 and v["audio_ch2_level"] == 20,
              "%s : CH1 −40 dB, CH2 +20 dB" % how)
    cam = FakeUE160(st)
    cam.write_param("audio_in2_select", "MIC")
    check(cam.state["OSL:1C:1:"] == "1" and cam.state["OSL:1C:0:"] == "0",
          "écriture entrée 2 → OSL:1C:1:1, entrée 1 intacte")
    cam.write_param("audio_ch1_level", 0)
    check(cam.state["OSA:D5:0:"] == "80" and cam.state["OSA:D5:1:"] == "94",
          "volume CH1 0 dB → OSA:D5:0:80, CH2 intact")
    check(encode(sp["audio_ch2_level"], -40) == "58", "volume −40 dB → 58h")
    check(decode(sp["audio_ch1_level"], "0x80") == 0 and decode(sp["audio_ch1_level"], "80") == 0,
          "volume : `0x80` (camdata, relevé sur caméra) et `80` (requête) → 0 dB")
    try:
        cam.write_param("audio_ch1_level", -41)
        check(False, "volume −41 dB accepté")
    except DriverError:
        check(True, "volume −41 dB refusé")
    check([s.key for s in UE_SPEC if s.group == "Audio" and s.extra.get("bulk") is False]
          == ["audio_in1_select", "audio_in2_select"],
          "sélection d'entrée (48 V) exclue du rappel groupé, et elle seule")
    sch = {p["key"]: p for p in FakeUE160(st).params_schema()}
    audio = [s.key for s in UE_SPEC if s.group == "Audio"]
    check(len(audio) == 11 and all(sch[k]["validated"] is True for k in audio),
          "les 11 paramètres audio sont validés (confrontés à une AW-UE160 réelle)")
    check(all(sch[s.key]["validated"] is False for s in UE_SPEC if s.group != "Audio"),
          "le reste de la table UE160 reste non validé")


def test_corrections():
    cam = FakeUE160(base_state())
    v = cam.read_params(["detail_level", "gamma_black", "color_gain_r", "color_gain_g",
                         "color_gain_b", "wb_color_temp"])
    check(v["detail_level"] == 7, "détail maître lu sur OSA:30 (+7), pas OSJ:15 (0)")
    check(v["gamma_black"] == 16, "black gamma lu sur OSA:07 (+16), pas OSI:3D (0)")
    check((v["color_gain_r"], v["color_gain_g"], v["color_gain_b"]) == (41, 0, 34),
          "VAR : gains lus sur OSL:36/37/38 (+41, 0, +34)")
    check(v["wb_color_temp"] == 0x12C0, "VAR : température OSI:20 (4800 K)")
    cam.write_param("detail_level", -5)
    check(cam.state["OSA:30:"] == "7B" and cam.state["OSJ:15:"] == "0x80",
          "écriture détail → OSA:30:7B, OSJ:15 intact")
    cam.write_param("gamma_black", -48)
    check(cam.state["OSA:07:"] == "50", "écriture black gamma −48 → OSA:07:50")
    # AWB A → OSJ:4B/4D/4C, température lecture seule
    cam.state["OSL:2B:"] = "0"
    cam.write_param("color_gain_r", 100)
    check(cam.state["OSJ:4B:"] == "864" and cam.state["OSL:36:"] == "0x829",
          "AWB A : gain R → OSJ:4B, OSL:36 intact")
    schema = {p["key"]: p for p in cam.params_schema()}
    check(schema["wb_color_temp"]["writable"] is False, "AWB A : température en lecture seule")
    check(schema["color_gain_r"]["max"] == 400, "AWB A : gains bornés à ±400")
    # AWB B → OSL:32/34/33
    cam.state["OSL:2B:"] = "1"
    check(cam.read_params(["color_gain_r"])["color_gain_r"] == -16, "AWB B : gain R lu sur OSL:32 (−16)")
    # ATW → gains non pilotables
    cam.state["OSL:2A:"] = "1"
    try:
        cam.write_param("color_gain_b", 10)
        check(False, "ATW : écriture de gain acceptée")
    except DriverError:
        check(True, "ATW : écriture de gain refusée")
    # repli OAW quand OSL:2A/2B manquent : spec 1 = AWC A
    cam.state.pop("OSL:2A:"); cam.state.pop("OSL:2B:"); cam.state["OAW:"] = "1"
    check(cam._wb_mode() == "awb_a", "repli OAW : 1 = AWC A (spec), pas 2")


def test_schema():
    cam = FakeUE160(base_state())
    keys = [p["key"] for p in cam.params_schema()]
    check(len(keys) == len(set(keys)), "aucune clé de paramètre en double")
    check("nd_filter" not in keys and "nd_filter_sel" in keys, "UE : ND en liste (OFT), plus en code brut")
    he = panasonic_aw.PanasonicAW("192.0.2.11", model="AW-HE130")
    he._freq = "1"
    he.freq = lambda refresh=False: "1"
    he.out_options = lambda k: []
    he_keys = {p["key"] for p in he.params_schema()}
    check(not (he_keys & {s.key for s in UE_SPEC}), "HE130 : aucun paramètre UE160 exposé")
    ue150 = FakeUE160(base_state()); ue150.model = "AW-UE150"
    check(not ({p["key"] for p in ue150.params_schema()} & {s.key for s in UE_SPEC}),
          "UE150 : table UE160 non exposée (autre spécification)")
    try:
        ue150.write_param("tally_red", True)
        check(False, "UE150 : écriture d'un paramètre UE160 acceptée")
    except Exception:
        check(True, "UE150 : écriture d'un paramètre UE160 refusée")
    v = FakeUE160(base_state()); v.model = "AW-UE160W"
    check(v._is_ue160(), "AW-UE160W (variante de coloris) reconnue")


if __name__ == "__main__":
    for t in (test_codecs, test_spec_roundtrip, test_camdata_batch_and_fallback,
              test_audio, test_corrections, test_schema):
        print("—", t.__name__)
        try:
            t()
        except Exception as e:          # une exception est un ÉCHEC, pas un arrêt
            check(False, "%s a levé %s: %s" % (t.__name__, type(e).__name__, e))
    print("\n%d échec(s)" % len(FAIL))
    sys.exit(1 if FAIL else 0)
