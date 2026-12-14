# SPDX-License-Identifier: GPL-3.0-or-later
"""Exposition Ember+ de TOUS les paramètres caméra — vérifications HORS LIGNE.

Ce que le test prouve :

1. chaque caméra porte un nœud « Parametres » (n° 200) avec un nœud par groupe et une feuille
   par paramètre du pilote ayant une valeur ; une AW-UE160 simulée y expose ses paramètres
   de spécification ;
2. les énumérations circulent par leur RANG (contrat du service), y compris le format vidéo
   historique (id 11), qui portait à tort un libellé ;
3. les numéros Ember+ sont STABLES : persistés, identiques d'une caméra à l'autre, inchangés
   quand un paramètre s'ajoute ;
4. la règle de rafraîchissement IPG : l'arbre ne fait aucune I/O caméra, relance en fond une
   lecture quand le cache a plus de EMBER_TTL_S, retient un échec EMBER_FAIL_TTL_S, ne sonde
   pas une caméra injoignable ;
5. `ember/set` écrit par `write_param` : rang → valeur, bornes du pilote, lecture seule et clé
   inconnue refusées, valeur relue remise en cache.

Lancement : python3 tests/test_ember_params.py  (code de sortie 1 au premier échec)
"""
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="ptz-ember-")

import drivers  # noqa: E402
import fleet  # noqa: E402
import panel_fleet  # noqa: E402
import server  # noqa: E402
from drivers.base import param  # noqa: E402
from test_panasonic_ue160_spec import FakeUE160, base_state  # noqa: E402

FAIL = []
ORIG_NOTIFY = server._ember_notify          # le banc le remplace par un compteur


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAIL.append(msg)


# ---------------------------------------------------------------- caméra simple simulée
FORMATS = ["1080/50i", "1080/50p", "2160/50p"]


class FakeSimple:
    """Pilote minimal : marche, format, un entier borné, un texte, un paramètre en lecture
    seule et un paramètre sans valeur (que la caméra ne rend pas)."""
    PRESET_RANGE = (1, 10)

    def __init__(self):
        self.state = {"power": True, "video_format": "1080/50p", "gain": 6,
                      "title": "CAM", "temp": 42, "silent": None}
        self.reads = 0
        self.extra = False
        self.broken = False
        self.gate = None                  # Event : retient une lecture (test du cache froid)

    def capabilities(self):
        return {drivers.CAP_POWER, drivers.CAP_PARAMS, drivers.CAP_PRESETS}

    def params_schema(self):
        s = [param("power", "Alimentation", "bool"),
             param("video_format", "Format vidéo", "enum", heavy=True,
                   options=[{"value": f, "label": f} for f in FORMATS]),
             param("gain", "Gain", "int", group="Exposition", min=-6, max=18, unit="dB"),
             param("title", "Nom", "text", group="Général"),
             param("temp", "Température", "int", group="État", writable=False),
             param("silent", "Muet", "int", group="État")]
        if self.extra:
            s.insert(0, param("added", "Ajouté", "bool", group="Nouveau groupe"))
        return s

    def read_params(self, keys=None):
        if self.broken:
            raise drivers.DriverError("injoignable")
        if self.gate is not None:
            self.gate.wait(5)
        self.reads += 1
        keys = keys or list(self.state)
        return {k: self.state.get(k, False if k == "added" else None) for k in keys}

    def write_param(self, key, value):
        if key == "gain" and not -6 <= value <= 18:
            raise drivers.DriverError("hors bornes")
        self.state[key] = value

    def power(self, on):
        self.state["power"] = bool(on)

    def recall_preset(self, n):
        self.state["preset"] = n


# ---------------------------------------------------------------- banc
class Bench:
    def __init__(self, cams, drvs, reachable=None):
        self.cams, self.drvs = cams, drvs
        self.reachable = reachable or {c["id"]: True for c in cams}
        fleet.load_cameras = lambda: [dict(c) for c in self.cams]
        fleet.load_identities = lambda: {}
        fleet.get = lambda cid: next((dict(c) for c in self.cams if c["id"] == cid), None)
        fleet.status_of = lambda cid: {"reachable": self.reachable.get(cid)}
        fleet.driver_for = lambda cam: self.drvs[cam["id"]]
        panel_fleet.load_panels = lambda: []
        with server._ember_lock:
            server._ember_vals.clear()
            server._ember_inflight.clear()
            server._ember_shown.clear()
        self.notified = []
        server._ember_notify = lambda: self.notified.append(1) or True
        self.h = server.Handler.__new__(server.Handler)
        self.out = None

        def send(code, body):
            self.out = (code, body)
        self.h._send = send

    def tree(self):
        self.h._ember_tree()
        return self.out[1]

    def settle(self):
        for _ in range(200):
            with server._ember_lock:
                if not server._ember_inflight:
                    return
            time.sleep(0.01)
        raise AssertionError("lecture de fond jamais terminée")

    def set(self, cid, field, value, key=None):
        ref = {"cam": cid, "field": field}
        if key:
            ref["key"] = key
        self.h._ember_set({"ref": ref, "value": value})
        return self.out

    def age(self, cid, seconds):
        with server._ember_lock:
            e = server._ember_vals[cid]
            if e.get("ts"):
                e["ts"] -= seconds
            if e.get("fail_ts"):
                e["fail_ts"] -= seconds


def cam_node(tree, idx):
    return next(n for n in tree["nodes"][0]["nodes"] if n["id"] == idx)


def params_node(node):
    return next((n for n in node.get("nodes") or [] if n["id"] == server.EMBER_PARAMS_NODE), None)


def leaves(pnode):
    out = {}
    for g in (pnode or {}).get("nodes") or []:
        for p in g["params"]:
            out[p["label"]] = dict(p, group=g["label"], group_id=g["id"])
    return out


# ---------------------------------------------------------------- tests
def test_tree_and_refresh():
    a = FakeSimple()
    b = Bench([{"id": "a", "name": "Cam A", "host": "192.0.2.1"}], {"a": a})
    a.gate = threading.Event()            # la caméra « met du temps » à répondre
    t0 = time.monotonic()
    t = b.tree()
    check(time.monotonic() - t0 < 0.5, "cache froid : l'arbre répond sans attendre la caméra")
    check(params_node(cam_node(t, 1)) is None, "cache froid : pas encore de nœud Parametres")
    a.gate.set()
    a.gate = None
    b.settle()
    check(a.reads == 1, "la demande d'arbre a lancé UNE lecture de fond")
    t = b.tree()
    n = cam_node(t, 1)
    lv = leaves(params_node(n))
    check(set(lv) == {"gain", "title", "temp"},
          "feuilles = paramètres avec valeur, hors power/video_format : %s" % sorted(lv))
    check("silent" not in lv, "un paramètre sans valeur n'apparaît pas")
    check(lv["gain"]["type"] == "int" and lv["gain"]["value"] == 6 and lv["gain"]["writable"],
          "gain : entier inscriptible, valeur relue")
    check(lv["gain"]["desc"] == "Gain (dB)", "description = libellé + unité")
    check(lv["gain"]["min"] == -6 and lv["gain"]["max"] == 18, "bornes du pilote transmises")
    check(lv["temp"]["writable"] is False, "lecture seule respectée")
    check(lv["gain"]["group"] == "Exposition" and lv["temp"]["group"] == "Etat",
          "groupes = identifiants ASCII")
    top = {p["id"]: p for p in n["params"]}
    check(top[10]["value"] is True, "Marche (id 10) depuis le cache unique")
    check(top[11]["type"] == "enum" and top[11]["value"] == 1,
          "Format vidéo (id 11) : RANG de « 1080/50p » = 1, pas son libellé")
    check([e["label"] for e in top[11]["enum"]] == FORMATS, "Format vidéo : libellés")
    check(any(s["id"] == 100 for s in n["nodes"]), "Mémoires (id 100) toujours là")

    reads = a.reads
    b.tree()
    b.settle()
    check(a.reads == reads, "cache frais (< EMBER_TTL_S) : aucune relecture")
    b.age("a", server.EMBER_TTL_S + 1)
    b.tree()
    b.settle()
    check(a.reads == reads + 1, "cache vieilli : relecture de fond au tour suivant")

    a.broken = True
    b.age("a", server.EMBER_TTL_S + 1)
    b.tree()
    b.settle()
    lv = leaves(params_node(cam_node(b.tree(), 1)))
    check(lv.get("gain", {}).get("value") == 6, "échec de lecture : dernières valeurs gardées")
    b.age("a", server.EMBER_TTL_S + 1)       # le cache a vieilli, mais l'échec est récent
    a.broken = False
    b.tree()
    b.settle()
    check(a.reads == reads + 1, "échec retenu EMBER_FAIL_TTL_S : pas de re-sondage")
    b.age("a", server.EMBER_FAIL_TTL_S + 1)
    b.tree()
    b.settle()
    check(a.reads == reads + 2, "après EMBER_FAIL_TTL_S : nouvelle tentative")

    b.reachable["a"] = False
    b.age("a", server.EMBER_FAIL_TTL_S + 1)
    b.tree()
    b.settle()
    check(a.reads == reads + 2, "caméra injoignable : jamais sondée")


def test_tree_does_no_io():
    a = FakeSimple()
    b = Bench([{"id": "a", "name": "A", "host": "h"}], {"a": a})
    b.tree()
    b.settle()
    a.broken = True                       # toute lecture lèverait
    calls = []
    a.params_schema = lambda: calls.append(1) or []
    b.tree()                              # cache frais : rien ne doit toucher le pilote
    check(not calls and b.out[0] == 200, "ember/tree n'appelle pas le pilote quand le cache est frais")


def test_stable_ids():
    a1, a2 = FakeSimple(), FakeSimple()
    b = Bench([{"id": "a", "name": "A", "host": "h1"}, {"id": "b", "name": "B", "host": "h2"}],
              {"a": a1, "b": a2})
    b.tree()
    b.settle()
    t = b.tree()
    l1, l2 = leaves(params_node(cam_node(t, 1))), leaves(params_node(cam_node(t, 2)))
    check({k: v["id"] for k, v in l1.items()} == {k: v["id"] for k, v in l2.items()},
          "une clé a le même numéro sur toutes les caméras")
    before = {k: (v["id"], v["group_id"]) for k, v in l1.items()}
    a1.extra = True                       # le pilote ajoute un paramètre EN TÊTE de liste
    b.age("a", server.EMBER_TTL_S + 1)
    b.tree()
    b.settle()
    l1 = leaves(params_node(cam_node(b.tree(), 1)))
    after = {k: (v["id"], v["group_id"]) for k, v in l1.items() if k in before}
    check(after == before, "ajout d'un paramètre en tête : aucun numéro existant ne glisse")
    check("added" in l1 and l1["added"]["id"] not in [v[0] for v in before.values()],
          "le nouveau paramètre reçoit un numéro neuf")
    saved = fleet._read(server.EMBER_IDS_FILE, {})
    check(saved.get("params", {}).get("gain") == before["gain"][0],
          "numéros persistés dans ember_ids.json")


def test_set():
    a = FakeSimple()
    b = Bench([{"id": "a", "name": "A", "host": "h"}], {"a": a})
    b.tree()
    b.settle()
    check(b.set("a", "format", 2)[0] == 200 and a.state["video_format"] == "2160/50p",
          "format : le rang 2 écrit « 2160/50p »")
    check(b.set("a", "format", "1080/50i")[0] == 200 and a.state["video_format"] == "1080/50i",
          "format : un libellé reste accepté (consumer non-VSM)")
    check(b.set("a", "format", 9)[0] == 400, "format : rang hors liste refusé (400)")
    check(b.set("a", "param", 12, key="gain")[0] == 200 and a.state["gain"] == 12,
          "gain écrit par write_param")
    check(server._ember_get("a")["values"]["gain"] == 12, "valeur relue remise en cache")
    try:
        b.set("a", "param", 40, key="gain")
        check(False, "gain hors bornes aurait dû être refusé par le pilote")
    except drivers.DriverError:
        check(a.state["gain"] == 12, "hors bornes : DriverError du pilote (→ 502), rien écrit")
    check(b.set("a", "param", 1, key="temp")[0] == 400, "lecture seule refusée (400)")
    check(b.set("a", "param", 1, key="nope")[0] == 404, "clé inconnue refusée (404)")
    check(b.set("a", "power", False)[0] == 200 and a.state["power"] is False, "marche → veille")
    check(server._ember_get("a")["values"]["power"] is False, "marche relue en cache")
    check(b.set("a", "param", "REGIE", key="title")[0] == 200 and a.state["title"] == "REGIE",
          "texte écrit")
    with server._ember_lock:
        server._ember_vals.clear()            # redémarrage : cache froid
    check(b.set("a", "param", 3, key="gain")[0] == 200 and a.state["gain"] == 3,
          "cache froid : le schéma du pilote fait foi pour l'écriture")


def test_ue160():
    cam = FakeUE160(base_state())
    b = Bench([{"id": "u", "name": "UE160", "host": "192.0.2.10", "model": "AW-UE160"}],
              {"u": cam})
    b.tree()
    b.settle()
    lv = leaves(params_node(cam_node(b.tree(), 1)))
    from drivers.panasonic_ue_spec import UE_SPEC
    spec_keys = {s.key for s in UE_SPEC}
    missing = sorted(spec_keys - set(lv))
    check(not missing, "UE160 : les %d paramètres de spécification exposés (manque : %s)"
          % (len(spec_keys), missing))
    tr = lv.get("tally_red", {})
    check(tr.get("type") == "bool" and tr.get("writable") and tr.get("group") == "Tally",
          "tally_red : booléen inscriptible dans le groupe Tally")
    check("[non validé]" in tr.get("desc", ""), "paramètre non validé signalé en description")
    wb = lv.get("wb_mode", {})
    check(wb.get("type") == "enum" and isinstance(wb.get("value"), int),
          "wb_mode : énumération transportée par son rang")
    camdata = sum(1 for p, _c in cam.calls if p == "/live/camdata.html")
    check(camdata >= 1, "UE160 : la relève passe par camdata")
    # écriture d'une énumération par son rang : on vise un rang DIFFÉRENT du courant
    enum_key = next(k for k, v in sorted(lv.items())
                    if k in spec_keys and v["type"] == "enum" and v["writable"]
                    and len(v["enum"]) > 1)
    cur = lv[enum_key]["value"]
    target = (cur + 1) % len(lv[enum_key]["enum"])
    check(b.set("u", "param", target, key=enum_key)[0] == 200, "%s écrit par rang" % enum_key)
    b.age("u", server.EMBER_TTL_S + 1)
    b.tree()
    b.settle()
    lv2 = leaves(params_node(cam_node(b.tree(), 1)))
    check(lv2[enum_key]["value"] == target,
          "%s : rang %d relu sur la caméra simulée (avant : %d)" % (enum_key, target, cur))
    code, _ = b.set("u", "param", 1, key="tally_red")
    check(code == 200 and cam.read_params(["tally_red"])["tally_red"] in (True, 1),
          "tally_red écrit puis relu sur la caméra simulée")


def paths(tree):
    """Tous les chemins de l'arbre, comme les indexe le service (structure)."""
    out = set()

    def walk(prefix, node):
        path = prefix + (node["id"],)
        out.add(path)
        for c in node.get("nodes") or []:
            walk(path, c)
        for p in node.get("params") or []:
            out.add(path + (p["id"],))
    for n in tree["nodes"]:
        walk((), n)
    return out


def refresh(b, cid="a"):
    b.age(cid, server.EMBER_FAIL_TTL_S + 1)
    b.tree()
    b.settle()


def test_publish_only_on_change():
    a = FakeSimple()
    b = Bench([{"id": "a", "name": "A", "host": "h"}], {"a": a})
    b.tree()
    b.settle()
    check(len(b.notified) == 1, "première lecture : un signalement (l'arbre se peuple)")
    ref = paths(b.tree())
    check(any(len(x) == 3 and x[2] == 3 for x in ref), "Modèle (id 3) émis même vide")

    n = len(b.notified)
    refresh(b)
    check(len(b.notified) == n, "relecture SANS changement : aucun signalement")

    a.state["gain"] = 9
    refresh(b)
    lv = leaves(params_node(cam_node(b.tree(), 1)))
    check(len(b.notified) == n + 1 and lv["gain"]["value"] == 9,
          "une valeur change : UN signalement, nouvelle valeur dans l'arbre")

    n = len(b.notified)
    a.state["gain"] = None                   # lecture ratée de ce paramètre
    refresh(b)
    t = b.tree()
    lv = leaves(params_node(cam_node(t, 1)))
    check(paths(t) == ref and lv["gain"]["value"] == 9,
          "paramètre non relu : feuille gardée avec sa dernière valeur, structure intacte")
    check(len(b.notified) == n, "paramètre non relu : rien à signaler")

    a.state["video_format"] = "720/50p"     # hors liste
    refresh(b)
    t = b.tree()
    top = {p["id"]: p for p in cam_node(t, 1)["params"]}
    check(paths(t) == ref and top[11]["value"] == 1,
          "format hors liste : feuille gardée sur son dernier rang, structure intacte")

    orig = a.params_schema
    a.params_schema = lambda: [q for q in orig() if q["key"] != "title"]
    refresh(b)
    t = b.tree()
    lv = leaves(params_node(cam_node(t, 1)))
    check(paths(t) == ref, "paramètre que le pilote ne déclare plus : structure intacte")
    check(lv["title"]["writable"] is False and lv["title"]["value"] == "CAM",
          "… gardé en lecture seule avec sa dernière valeur")
    code, _ = b.set("a", "param", "X", key="title")
    check(code == 400, "… et refusé en écriture")
    a.params_schema = orig

    b.reachable["a"] = False
    a.broken = True
    t = b.tree()
    check(paths(t) == ref, "caméra injoignable : structure intacte (seul « Joignable » change)")


def test_restart_same_tree():
    a = FakeSimple()
    b = Bench([{"id": "a", "name": "A", "host": "h"}], {"a": a})
    b.tree()
    b.settle()
    before = b.tree()
    # redémarrage de l'outil : mémoire perdue, caméra pas encore relue (injoignable)
    with server._ember_lock:
        server._ember_vals.clear()
        server._ember_shown.clear()
    server._ember_cache_load()
    b.reachable["a"] = False
    after = b.tree()
    check(paths(after) == paths(before), "redémarrage : même structure, sans relire la caméra")
    lb = leaves(params_node(cam_node(before, 1)))
    la = leaves(params_node(cam_node(after, 1)))
    check({k: v["value"] for k, v in la.items()} == {k: v["value"] for k, v in lb.items()},
          "redémarrage : mêmes valeurs (cache persisté)")


def test_notify_call():
    import types
    calls = []
    fake = types.SimpleNamespace(post=lambda url, **kw: calls.append((url, kw))
                                 or types.SimpleNamespace(status_code=200))
    sys.modules["requests"] = fake
    fn = ORIG_NOTIFY
    old_tok = server.EMBER_NOTIFY_TOKEN
    try:
        server.EMBER_NOTIFY_TOKEN = ""
        check(fn() is False and not calls, "sans jeton : pas de signalement")
        server.EMBER_NOTIFY_TOKEN = "jeton"
        check(fn() is True, "avec jeton : signalement lancé")
        for _ in range(100):
            if calls:
                break
            time.sleep(0.01)
        url, kw = calls[0] if calls else ("", {})
        check(url.endswith("/api/ember/notify") and kw.get("json") == {"type": "ptz"}
              and kw.get("headers", {}).get("X-BT-Ember-Token") == "jeton",
              "POST /api/ember/notify {type: ptz} avec l'en-tête X-BT-Ember-Token")
    finally:
        server.EMBER_NOTIFY_TOKEN = old_tok
        del sys.modules["requests"]


def test_ident():
    check(server._ember_ident("Balance des blancs") == "Balance_des_blancs", "espaces → _")
    check(server._ember_ident("Détail/Image") == "Detail_Image", "accents et / retirés")
    check(server._ember_ident("") == "x", "jamais vide")


if __name__ == "__main__":
    for t in (test_ident, test_tree_and_refresh, test_tree_does_no_io, test_stable_ids,
              test_set, test_ue160, test_publish_only_on_change, test_restart_same_tree,
              test_notify_call):
        print("—", t.__name__)
        try:
            t()
        except Exception as e:          # une exception est un ÉCHEC, pas un arrêt
            import traceback
            traceback.print_exc()
            check(False, "%s a levé %s: %s" % (t.__name__, type(e).__name__, e))
    print("\n%d échec(s)" % len(FAIL))
    sys.exit(1 if FAIL else 0)
