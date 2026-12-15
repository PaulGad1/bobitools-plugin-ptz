# Plugin Caméras (PTZ) — paramètres pilotés de la Panasonic AW-UE160, et leur exposition Ember+

> **v0.32.1** ajoute le **lot 3 = paramètres audio** au-dessus de la v0.32.0 publique, qui portait le **lot 1** (paramètres AW-UE160, lecture camdata et trois corrections) et le **lot 2** (exposition Ember+ de tous les paramètres).

*Document généré depuis `drivers/panasonic_ue_spec.py` et `drivers/panasonic_aw.py`. Source des commandes : « AW-UE160 HD/4K Integrated Camera — Interface Specifications », Panasonic, 1er mars 2025 (chapitres 6, 8 et 9).*

## Ce que change le lot 1 : paramètres AW-UE160

- **48 nouveaux paramètres** pilotables sur l'**AW-UE160** (variantes de coloris comprises), visibles dans l'onglet Paramètres et, pour les réglages colorimétriques, dans le RCP.
- **Lecture groupée** : toutes les valeurs sont lues en **une seule requête** `GET /live/camdata.html` (spec §6-6) au lieu d'une requête par paramètre. Si la page manque, le pilote revient à une requête par commande.
- **Trois corrections** de commandes déjà exposées (détail, black gamma, gains de balance), détaillées plus bas.
- **Statut « non validé » (⚠)** : tous les nouveaux paramètres et les trois corrections viennent de la documentation Panasonic, pas d'un essai sur une caméra. L'interface les marque ⚠ jusqu'à confirmation en direct, comme le prévoit la règle du plugin (`validated`).
- Ces paramètres ne sont exposés **qu'à l'AW-UE160** : la spécification ne couvre qu'elle. Les autres UE (UE150, UE100…) et les AW-HE ne voient aucun changement, sauf les trois corrections ci-dessous qui s'appliquent à toute la famille UE comme avant. Tant que la caméra n'est pas identifiée (modèle inconnu), les nouveaux paramètres n'apparaissent pas.

## Ce que change le lot 3 (v0.32.1) : paramètres audio

- **11 paramètres audio** de l'AW-UE160, tirés de la page 43 de la spécification (menu AUDIO), détaillés dans la section [Audio](#audio) : audio ON/OFF ; pour chacune des deux entrées, la sélection LINE / MIC / MIC+48V, le gain micro et le niveau ligne ; en sortie, l'affectation des canaux, le volume de CH1 et de CH2, et le headroom.
- Les réglages d'entrée et de volume sont des commandes **à deux données** : la première désigne l'entrée (`0` INPUT1, `1` INPUT2) ou le canal (`0` CH1, `1` CH2). Elle fait partie de la commande : écriture `OSL:1C:1:2` (entrée 2 en MIC+48V), lecture `QSL:1C:1`. Chaque entrée et chaque canal est donc un paramètre distinct.
- La **sélection d'entrée** peut envoyer l'alimentation fantôme 48 V : elle est **exclue du rappel groupé** (pas d'application de la même valeur à plusieurs caméras d'un coup). Elle reste réglable caméra par caméra et par Ember+.
- **Validés sur une AW-UE160 réelle** (firmware V01.67, 2026-12-15) : contrairement au reste de la table, ils portent `validated=True`, donc ni marqueur ⚠ dans l'interface ni « [non validé] » dans Ember+. Ils n'apparaissent que sur l'AW-UE160 et arrivent dans l'arbre Ember+ sans autre changement, sous `Parametres › Audio`.
- **Ce qui a été vérifié sur la caméra** :
  - `camdata.html` liste les 11 réglages avec leur première donnée (`OSL:1C:0:0`, `OSA:D5:1:0x80`…) : la lecture groupée les couvre. Les volumes y sont écrits `0x80`, contre `80` en requête unitaire ; le pilote lit les deux.
  - En requête unitaire, chaque commande répond avec sa première donnée (`QSL:1C:0` → `OSL:1C:0:0`).
  - Écriture puis relecture de chaque paramètre par le pilote ; changer l'entrée 2 ne touche pas l'entrée 1, changer CH1 ne touche pas CH2 ; MIC+48V testé sur chaque entrée. État d'origine restauré et relu.
- **À savoir** : un réglage indisponible dans l'état courant (gain micro d'une entrée en LINE, niveau ligne d'une entrée en MIC ou MIC+48V) est refusé par la caméra avec `ER2` et ne change rien. Le plugin affiche alors l'erreur brute « commande refusée (OSL:1D:0:1) : ER2:OSL ».

## Ce que change le lot 2 : tous les paramètres dans Ember+

Jusqu'ici, l'arbre Ember+ du plugin ne portait, par caméra, que Numéro, Joignable, Modèle, Marche, Format vidéo et le rappel de mémoire. Avec le lot 2, **tous les paramètres que le pilote déclare pour une caméra** y sont exposés, pour **toutes les caméras du parc**, quel que soit le modèle. Sur une AW-UE160, cela comprend les 59 paramètres décrits plus bas (48 du lot 1, 11 audio du lot 3) et tous ceux d'avant.

**Emplacement dans l'arbre** :

```
<racine du plugin> › Caméras › <caméra> › Parametres (200) › <groupe> › <paramètre>
```

| Élément | Règle |
|---|---|
| Identifiant d'un paramètre | sa **clé** (colonne « Clé » des tableaux ci-dessous : `tally_red`, `master_gamma`…) |
| Description | libellé, puis unité, sortie vidéo éventuelle, et « [non validé] » si la commande n'est pas confirmée sur du matériel |
| Identifiant d'un groupe | nom du groupe sans accent ni espace (`Balance_des_blancs`, `Tally`…) ; le nom lisible est en description |
| Numéros | attribués au **premier passage** puis **conservés** (`ember_ids.json`, dans les données de l'outil) et jamais réattribués. Une clé a le **même numéro sur toutes les caméras**, et l'ajout d'un paramètre ne décale aucun chemin déjà mémorisé par le contrôleur. Ils se lisent en parcourant l'arbre : ils dépendent de l'ordre dans lequel l'instance a découvert les paramètres |
| Booléens, entiers, textes | types Ember+ correspondants ; bornes min/max transmises |
| Listes (enum) | transportées par leur **rang**, dans l'ordre de la colonne « Valeurs » (premier = 0), comme le veut le service Ember+ |
| Lecture seule | les paramètres non inscriptibles (vitesse d'obturation lue, température en AWB A/B…) sont exposés en lecture seule |
| Valeur inconnue | un paramètre que la caméra n'a pas rendu **n'apparaît pas** : aucune valeur inventée. Il apparaît au tour où il est lu |
| Marche et format | restent à leur place historique (ids 10 et 11 sous la caméra) et ne sont pas répétés dans Parametres |

**Écriture** : une valeur envoyée par le contrôleur passe par `write_param`, le même chemin que l'interface. Le pilote contrôle bornes et codage. Une valeur refusée revient en erreur au contrôleur, un paramètre en lecture seule est refusé, et la clé écrite est relue aussitôt sur la caméra.

**Rafraîchissement — même règle que la couche IPG (CDE 1922, Newt)** :

- le service Ember+ redemande l'arbre au rythme de son réglage `emberplus_push_interval` (5 s par défaut, réglable depuis le contrôleur), **seulement s'il a des abonnés** ;
- l'arbre est servi **depuis le cache**, sans jamais attendre une caméra ;
- chaque demande relance **en fond** la lecture des caméras **joignables** dont le cache a plus de **3 s**. Sur l'AW-UE160, cette lecture tient en une requête camdata ;
- une lecture en échec n'est pas retentée avant **20 s** ; la caméra garde ses dernières valeurs connues ;
- le relevé autonome `EMBER_POLL` (toutes les 30 s, marche et format) est **retiré** : sans contrôleur abonné, aucune caméra n'est interrogée pour Ember+.

**Publication : seulement quand un paramètre change.** Le service Ember+ compare chaque arbre au précédent : il n'émet que les feuilles dont la valeur a bougé, et rien du tout si rien n'a bougé. En revanche, un chemin **ajouté ou retiré** lui fait renvoyer **l'arbre entier** à tous les abonnés. L'outil fige donc la structure :

| Situation | Ce qui est publié |
|---|---|
| Relecture, aucune valeur changée | **rien** |
| Une valeur change (sur la caméra, depuis l'interface ou depuis le contrôleur) | **cette feuille seule**, aussitôt : l'outil signale le changement au service (`POST /api/ember/notify`), qui relit l'outil et n'émet que la différence |
| Lecture ratée d'un paramètre | rien : la feuille garde sa dernière valeur |
| Valeur hors de la liste connue | rien : la feuille garde son dernier rang |
| Paramètre que le pilote ne déclare plus dans le mode courant (ex. selon le mode de balance) | la feuille reste, passe en **lecture seule** avec sa dernière valeur |
| Redémarrage de l'outil | rien : la dernière forme connue de chaque caméra est conservée (`ember_cache.json`) et l'arbre ressort identique |
| Caméra injoignable | seule la feuille « Joignable » change |
| Ajout/retrait d'une caméra, toute première apparition d'un paramètre | arbre complet (changement de structure réel) |

Le signalement immédiat demande le jeton du service Ember+ (réglage `emberplus_notify_token`), injecté dans le conteneur de l'outil : **le renseigner puis redéployer l'outil**. Sans jeton, le changement part au tour suivant du service (au plus `emberplus_push_interval` plus tard), toujours seul.

**Correction** : le « Format vidéo » (id 11) envoyait un libellé là où le service attend un rang. Il affichait donc toujours la première entrée, et une écriture transmettait un rang au pilote. Il passe désormais par le rang ; un libellé reste accepté en écriture.

## Corrections de commandes existantes

| Paramètre (clé inchangée) | Avant (v0.31.4) | Ce que c'était, selon la spec | Avec le lot 1 | Plage |
|---|---|---|---|---|
| Détail maître (`detail_level`) | `OSJ:15` | MASTER DETAIL du **down-converter**, actif seulement en format 4K | `OSA:30` | −31 … +31 (61h…80h…9Fh) |
| Black gamma maître (`gamma_black`) | `OSI:3D` | MASTER BLACK GAMMA du **HDR PAINT** (±32) | `OSA:07` | −48 … +48 (50h…80h…B0h) |
| Gains de balance R/B (`color_gain_r/_b`) + **V ajouté** (`color_gain_g`) | AWC A/B → `OSJ:4B/4C` ; VAR → `OSG:39/3A` | `OSG:39/3A` n'existe pas dans la spec | voir tableau suivant | ±400 ou ±1000 selon le mode |
| Mode de balance (lecture interne) | `OAW`, 2/3 lus comme AWC A/B | la spec donne 1 = AWC A, 2 = AWC B | `OSL:2B` + ATW `OSL:2A`, `OAW` en repli (table de la spec) | — |

Indice concordant relevé sur la caméra du site (camdata, balance en VAR) : les gains actifs sont `OSL:36 = +41` et `OSL:38 = +34`, alors que `OSJ:4B/4C` sont au neutre.

**Gains et température selon le mode de balance** (spec §8, COLOR TEMP SETTING / RGB GAIN) :

| Mode | Gains R / V / B | Plage | Température |
|---|---|---|---|
| ATW actif | non pilotables | — | — |
| AWB A | `OSJ:4B` / `OSJ:4D` / `OSJ:4C` | ±400 | `OSJ:4A`, résultat de l'AWB, lecture seule |
| AWB B | `OSL:32` / `OSL:34` / `OSL:33` | ±400 | `OSL:2F`, résultat de l'AWB, lecture seule |
| PRESET 3200K / 5600K | `OSL:36` / `OSL:37` / `OSL:38` | ±1000 | — |
| VAR | `OSL:36` / `OSL:37` / `OSL:38` | ±1000 | `OSI:20`, éditable 2000 … 15000 K |

Les écritures de détail, black gamma, gains et température gardent la **vérification par relecture** : si la caméra ignore l'ordre (fonction désactivée, mauvais mode), l'interface affiche une erreur au lieu d'un faux succès.

## Nouveaux paramètres

Colonne *Écriture* : commande envoyée, suivie de la donnée. Colonne *Lecture* : requête unitaire utilisée seulement si la valeur manque dans `camdata.html`. Hexa = valeur centrée indiquée dans la plage.

### Général

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Nom de la caméra | `camera_title` | `OSJ:5C` | `QSJ:5C` | 20 caractères ASCII | 20 caractères ASCII (spec §9, OTHERS > CAMERA TITLE). |
| Mode de prise de vue | `shooting_mode` | `OSI:30` | `QSI:30` | `0` NORMAL · `1` LOW LIGHT | 0 NORMAL, 1 LOW LIGHT (BASIC CONFIG > SHOOTING MODE). |

### Tally

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Tally actif | `tally_enable` | `#TAE` | `#TAE` | OFF / ON | 0 DISABLE, 1 ENABLE (TALLY > TALLY). |
| Tally rouge | `tally_red` | `TLR` | `QLR` | OFF / ON | R-Tally OFF/ON. Équivalent à #DA. |
| Tally vert | `tally_green` | `TLG` | `QLG` | OFF / ON | G-Tally OFF/ON. |
| Tally jaune | `tally_yellow` | `TLY` | `QLY` | OFF / ON | Y-Tally OFF/ON. |
| Luminosité du tally | `tally_brightness` | `OSA:D3` | `QSA:D3` | `0` LOW · `1` MID · `2` HIGH | 0 LOW, 1 MID, 2 HIGH (TALLY > TALLY BRIGHTNESS). |

### Mire

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Mire de barres | `color_bar` | `DCB` | `QBR` | OFF / ON | barres OFF/ON. |
| Type de mire | `bar_type` | `OSD:BA` | `QSD:BA` | `0` TYPE2 : FULL · `1` TYPE1 : SMPTE · `2` TYPE3 : ARIB (MULTI) | 0 FULL, 1 SMPTE, 2 ARIB (BAR > COLOR BAR TYPE). |
| Tonalité sur la mire | `bar_tone` | `OSJ:27` | `QSJ:27` | OFF / ON | tonalité audio avec la mire (BAR > TONE). |

### Audio

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Audio | `audio` | `OSA:D0` | `QSA:D0` | OFF / ON | 0 OFF, 1 ON (AUDIO > AUDIO). |
| Entrée 1 : sélection | `audio_in1_select` | `OSL:1C:0` | `QSL:1C:0` | `0` LINE · `1` MIC · `2` MIC+48V | INPUT1 SETTING > INPUT SELECT. MIC+48V = alimentation fantôme. Exclu du rappel groupé. |
| Entrée 1 : gain micro | `audio_in1_mic_gain` | `OSL:1D:0` | `QSL:1D:0` | `0` 60dB · `1` 40dB | INPUT1 SETTING > MIC GAIN. Sans effet en LINE. |
| Entrée 1 : niveau ligne | `audio_in1_line_level` | `OSA:D4:0` | `QSA:D4:0` | `0` +4dB · `1` 0dB | INPUT1 SETTING > LINE LEVEL. Sans effet en MIC / MIC+48V. |
| Entrée 2 : sélection | `audio_in2_select` | `OSL:1C:1` | `QSL:1C:1` | `0` LINE · `1` MIC · `2` MIC+48V | INPUT2 SETTING > INPUT SELECT. MIC+48V = alimentation fantôme. Exclu du rappel groupé. |
| Entrée 2 : gain micro | `audio_in2_mic_gain` | `OSL:1D:1` | `QSL:1D:1` | `0` 60dB · `1` 40dB | INPUT2 SETTING > MIC GAIN. Sans effet en LINE. |
| Entrée 2 : niveau ligne | `audio_in2_line_level` | `OSA:D4:1` | `QSA:D4:1` | `0` +4dB · `1` 0dB | INPUT2 SETTING > LINE LEVEL. Sans effet en MIC / MIC+48V. |
| Sortie : affectation des canaux | `audio_ch_select` | `OSL:1E` | `QSL:1E` | `0` INPUT1/INPUT2 · `1` INPUT1 · `2` INPUT2 | OUTPUT SETTING > CH SELECT. |
| Sortie : volume CH1 | `audio_ch1_level` | `OSA:D5:0` | `QSA:D5:0` | −40 … +20 dB, pas de 1 dB | 58h = −40 dB, 80h = 0 dB, 94h = +20 dB (OUTPUT SETTING > CH1 VOLUME LEVEL). |
| Sortie : volume CH2 | `audio_ch2_level` | `OSA:D5:1` | `QSA:D5:1` | −40 … +20 dB, pas de 1 dB | même codage (OUTPUT SETTING > CH2 VOLUME LEVEL). |
| Sortie : headroom | `audio_head_room` | `OSA:D6` | `QSA:D6` | `0` FS-12dB · `1` FS-18dB · `2` FS-20dB | OUTPUT SETTING > HEAD ROOM. |

Non couvert : **ST2110 AUDIO FORMAT** (CH1/CH2), que la spécification liste au menu sans commande associée.

### Exposition

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Iris (ouverture) | `iris` | `#AXI` | `#AXI` | 0 … 100 % | 555h (fermé) … FFFh (ouvert), affiché en % d'ouverture. Sans effet si l'iris auto est actif. |
| Iris auto | `auto_iris` | `ORS` | `QRS` | OFF / ON | iris auto OFF/ON. |
| Picture level | `picture_level` | `OSD:48` | `QSD:48` | -50 … 50 | 00h…32h…64h = −50…0…+50. Actif seulement avec iris, shutter ou AGC auto. |
| Peak ratio (mesure) | `peak_ratio` | `OSL:29` | `QSL:29` | 0 … 100 | 00h…64h = 0…100. |
| Limite de fermeture iris auto | `iris_close_limit` | `OSJ:C0` | `QSJ:C0` | `0` NORMAL · `1` F8 · `2` F7 · `3` F5.6 | 0 NORMAL, 1 F8, 2 F7, 3 F5.6. |
| AGC (gain auto) | `agc` | `OSL:26` | `QSL:26` | OFF / ON | AGC OFF/ON. |
| Gain max de l'AGC | `agc_max_gain` | `OSD:69` | `QSD:69` | `01` 6 dB · `02` 12 dB | 01 = 6 dB, 02 = 12 dB. |
| Obturateur | `shutter_sw` | `OSG:59` | `QSG:59` | OFF / ON | SHUTTER SW OFF/ON. |
| Mode d'obturation | `shutter_mode` | `OSJ:03` | `QSJ:03` | `0` OFF · `1` STEP · `2` SYNCHRO · `3` ELC | 0 OFF, 1 STEP, 2 SYNCHRO, 3 ELC. |
| Obturateur auto | `auto_shutter` | `OSL:2E` | `QSL:2E` | OFF / ON | inactif si l'obturateur est OFF. |
| Limite de l'obturateur auto | `auto_shutter_limit` | `OSD:BF` | `QSD:BF` | `2` 1/100 · `3` 1/120 · `4` 1/250 | 2 = 1/100, 3 = 1/120, 4 = 1/250. |
| Vitesse d'obturation | `shutter_speed` | — | `QSJ:06` | 1/1 … 1/2000 | 0001h…07D0h = 1/1…1/2000. LECTURE SEULE : la caméra n'accepte que ses crans, dont la table dépend du format. |

### Balance des blancs

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| ATW (balance auto continue) | `atw` | `OSL:2A` | `QSL:2A` | OFF / ON | ATW OFF/ON. |
| Mode de balance des blancs | `wb_mode` | `OSL:2B` | `QSL:2B` | `0` AWB A · `1` AWB B · `2` PRESET 3200K · `3` PRESET 5600K · `4` VAR | 0 AWB A, 1 AWB B, 2 3200K, 3 5600K, 4 VAR. Inactif quand l'ATW est ON. Écrit AVANT les gains et la température (ordre de restauration). |
| Vitesse ATW | `atw_speed` | `OSI:25` | `QSI:25` | `0` NORMAL · `1` SLOW · `2` FAST | 0 NORMAL, 1 SLOW, 2 FAST (actif si ATW ON). |
| Shockless WB | `shockless_wb` | `OSL:2C` | `QSL:2C` | OFF / ON | transition douce de la balance. |

### Gamma

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Gamma | `gamma_sw` | `OSA:0A` | `QSA:0A` | OFF / ON | inactif en V-LOG ou HDR. |
| Courbe de gamma | `gamma_mode` | `OSJ:D7` | `QSJ:D7` | `00` HD · `01` NORMAL · `02` CINEMA1 · `03` CINEMA2 | 00 HD, 01 NORMAL, 02 CINEMA1, 03 CINEMA2. |
| Gamma maître (×0,01) | `master_gamma` | `OSA:6A` | `QSA:6A` | 15 … 75 | 58h…94h = 0,15…0,75, affiché en centièmes (45 = 0,45). |
| Black gamma | `black_gamma_sw` | `OSA:0B` | `QSA:0B` | OFF / ON | black gamma OFF/ON. |
| Black gamma | `black_gamma_r` | `OSA:08` | `QSA:08` | -20 … 20 | R black gamma, 6Ch…80h…94h = −20…0…+20. |
| Black gamma | `black_gamma_b` | `OSA:09` | `QSA:09` | -20 … 20 | B black gamma, 6Ch…80h…94h = −20…0…+20. |

### Knee

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Knee | `knee_sw` | `OSL:45` | `QSL:45` | OFF / ON | knee OFF/ON (inactif en V-LOG ou HDR). |
| Mode knee | `knee_mode` | `OSL:46` | `QSL:46` | `0` MANUAL · `1` AUTO | 0 MANUAL, 1 AUTO. Point et pente ne s'appliquent qu'en MANUAL. |
| White clip | `white_clip_sw` | `OSA:2E` | `QSA:2E` | OFF / ON | white clip OFF/ON. |
| Niveau de white clip | `white_clip_level` | `OSA:2A` | `QSA:2A` | 80 … 109 % | 50h…6Dh = 80…109 %. |

### Détail

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Fréquence de crête du détail | `detail_peak_freq` | `OSG:30` | `QSG:30` | 1 … 8 | 01h…08h = 1…8 (actif si détail ON). |

### Image

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| DRS | `drs` | `OSA:0D` | `QSA:0D` | OFF / ON | Dynamic Range Stretcher OFF/ON. |
| Profondeur DRS | `drs_depth` | `OSL:4B` | `QSL:4B` | 1 … 5 | 1…5. |
| Réduction de bruit (DNR) | `dnr` | `OSD:3A` | `QSD:3A` | OFF / ON | 00 OFF, 01 ON. |
| Niveau DNR | `dnr_level` | `OSG:B5` | `QSG:B5` | 1 … 5 | 1…5. |
| Flare | `flare` | `OSA:11` | `QSA:11` | OFF / ON | flare OFF/ON. |

### Matrice/Chroma

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Chroma | `chroma_sw` | `OSG:93` | `QSG:93` | OFF / ON | interrupteur du niveau de chroma (le niveau lui-même reste OSD:B0). |
| Matrice linéaire | `matrix_sw` | `OSA:84` | `QSA:84` | OFF / ON | matrice OFF/ON. |
| Matrice préréglée | `preset_matrix` | `OSE:31` | `QSE:31` | `0` NORMAL · `1` CINEMA1 · `2` CINEMA2 · `3` USER · `4` HD | 0 NORMAL, 1 CINEMA1, 2 CINEMA2, 3 USER, 4 HD. |

### Optique

| Paramètre | Clé | Écriture | Lecture | Valeurs | Remarques (spec) |
|---|---|---|---|---|---|
| Filtre ND | `nd_filter_sel` | `OFT` | `QFT` | `0` THROUGH · `1` 1/4 · `2` 1/16 · `3` 1/64 | 0 THROUGH, 1 1/4, 2 1/16, 3 1/64. |
| Stabilisateur (O.I.S.) | `ois` | `OSL:8B` | `QSL:8B` | OFF / ON | O.I.S. OFF/ON. |
| Mode du stabilisateur | `ois_mode` | `OIS` | `QIS` | `0` OFF · `1` O.I.S (STABLE) · `2` O.I.S (PAN/TILT) · `3` HYBRID (STABLE) · `4` HYBRID (PAN/TILT) | 0 OFF, 1 O.I.S STABLE, 2 O.I.S PAN/TILT, 3 HYBRID STABLE, 4 HYBRID PAN/TILT. |

## Paramètres déjà pilotés en v0.31.4 (inchangés)

Marche/veille `#O` · autofocus `#D1` · vitesse de rappel des mémoires `#UPVS` · gain `OSL:25` (dB = code − 8) · pedestals `OSJ:0F`, `OSG:4C/4D/4E` · détail on/off `ODT` · knee point `OSA:20` et pente `OSA:24` · température en VAR `OSI:20` · chroma `OSD:B0` · fréquence `OSE:77` et format `OSA:87` · formats par sortie `OSJ:1E/21/23/25`, `OSL:AD/B4` · position zoom `#GZ` · obturateur brut `QSH` · noms de mémoires `OSJ:35`.

## Ce qui reste hors du plugin

Volontairement non exposé dans cette version, faute de besoin d'exploitation clair ou parce que l'écriture est risquée : sorties HDR/V-LOG par sortie, V-LOG / HDR / gamut (changent toute la chaîne colorimétrique), format audio ST 2110 (sans commande dans la spec), genlock et référence, BAR ID, matrice linéaire (12 coefficients) et correction couleur 12 axes, skin tone detail, détail du down-converter, recadrage UHD, accélérations et options de la tourelle, réglages des mémoires, scene files, OSD et menus. Les commandes `OSM:7B/7C/7D`, `OSM:85` et `CGI_TIME` vues dans camdata ne sont pas documentées par Panasonic : à ne pas piloter.

Les actions ponctuelles (lancer un AWB `OWS` ou un ABB `OAS`) sont des candidates naturelles pour une version suivante.

## Validation à faire sur une vraie caméra

1. Ouvrir la caméra dans l'onglet Paramètres : chaque nouveau paramètre doit afficher une valeur (pas « non lu »). La comparer au menu de la caméra.
2. Pour chaque paramètre à confirmer, faire un aller-retour : changer la valeur, vérifier l'effet à l'image ou dans le menu, remettre la valeur d'origine.
3. Points sensibles : **détail maître** (`OSA:30`, détail ON), **black gamma** (`OSA:07`, GAMMA et BLACK GAMMA ON), **gains de balance** dans chacun des modes AWB A, AWB B et VAR, **mode de balance** (l'ancienne version avait constaté qu'un changement de mode à distance via `OAW` « ne tenait pas » : vérifier que `OSL:2B` tient).
4. Un paramètre confirmé passe à `validated=True` dans le code ; le marqueur ⚠ disparaît (et « [non validé] » de sa description Ember+).
5. **Audio** (v0.32.1) : fait sur AW-UE160 (firmware V01.67), cf. « Ce que change le lot 3 ». Reste à vérifier côté Ember+ (point 6).
6. **Côté Ember+** : depuis le contrôleur, ouvrir `Caméras › <UE160> › Parametres`, vérifier que les valeurs suivent un changement fait depuis l'interface Bobi.Tools (au plus un ou deux tours du pousseur), puis écrire un paramètre sans risque (tally, mire) et vérifier l'effet. Vérifier aussi que « Format vidéo » affiche le format réel, et, avec le journal du service en mode debug, qu'aucune trame ne part tant que rien ne change.

## Fichiers de la version

| Fichier | Rôle |
|---|---|
| `drivers/panasonic_ue_spec.py` | **nouveau** — table déclarative des paramètres (commande, plage, codec) et codecs ; v0.32.1 : groupe Audio |
| `drivers/panasonic_aw.py` | branchement de la table, lecture groupée camdata, trois corrections |
| `tests/test_panasonic_ue160_spec.py` | **nouveau** — test hors ligne avec caméra simulée (aller-retour de chaque paramètre, bornes, lecture groupée, corrections) ; v0.32.1 : commandes audio à deux données, entrées et canaux distincts |
| `docs/AW-UE160_PARAMETRES.md` | ce document |
| `server.py` | lot 2 — arbre Ember+ complet (nœud Parametres), numéros stables, écriture par `write_param`, rafraîchissement règle IPG, publication sur changement seulement |
| `plugin.json` | lot 2 — injection du jeton `emberplus_notify_token` dans le conteneur ; v0.32.1 : version |
| `meta.json` | v0.32.1 — note de version |
| `help.md` | lot 2 — section « Contribution Ember+ » mise à jour |
| `tests/test_ember_params.py` | **nouveau** (lot 2) — test hors ligne de l'arbre : feuilles, rangs d'énumération, numéros stables, règle de rafraîchissement, publication sur changement seulement (structure figée, signalement, redémarrage), écritures, UE160 simulée |
