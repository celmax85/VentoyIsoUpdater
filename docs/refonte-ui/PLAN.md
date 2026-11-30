# Plan de la refonte V2 (PySide6 + QML)

Suit `SPEC.md` et les maquettes de `maquettes/`. Une étape = une livraison
testable : à la fin de chacune, l'appli est lancée, les tests passent, et
le résultat est montré (captures) avant de passer à la suivante.

Règles communes à toutes les étapes :

- `core/`, `sources/`, `data/` : uniquement des **ajouts** (nouvelles
  fonctions, nouveaux champs), jamais de changement de comportement de
  l'existant ; tests existants verts, tests ajoutés pour toute logique.
- Pas de travail long dans le thread UI : `QThreadPool` + `QRunnable`
  avec signaux de progression vers des `QObject` exposés à QML.
- Tous les textes en français dans le QML via `qsTr()`, traduction EN dans
  `gui_qt/i18n.py` ; un test vérifie qu'aucune chaîne n'est oubliée.
- Un test « fumée » charge `Main.qml` hors écran et échoue au moindre
  avertissement QML.
- L'ancienne interface (`gui/`) reste le défaut de `main.py` jusqu'à
  l'étape 9 ; la nouvelle se lance avec `python main.py --qt` ou
  `python -m gui_qt`.

## Architecture

```
gui_qt/
  app.py          démarrage : polices, style, traducteur, moteur QML, --demo/--screenshot
  paths.py        chemins des ressources (dev et PyInstaller)
  i18n.py         QTranslator adossé à un dict FR -> EN (changement de langue à chaud)
  icons.py        icônes trait fin des maquettes + fournisseur image://icon/<nom>/<couleur>
  settings.py     réglages exposés à QML, persistés via core/preferences.py
  shell.py        état de la coquille (clé, profils, téléchargement) ; remplacé par
                  de vrais modèles aux étapes 2, 3 et 7
  bridge/         (étapes 2+) QObject / QAbstractListModel branchés sur core/
  qml/
    Main.qml      fenêtre, raccourcis, navigation, fenêtres par-dessus
    components/   Theme (singleton de jetons), Sidebar, DriveCard, DownloadCard,
                  NavItem, AppButton, IconButton, Segmented, Toggle, …
    pages/        WelcomePage, CustomizePage, PlaceholderPage, puis un fichier par écran
assets/fonts/     Inter (400/500/600/700) et JetBrains Mono (400/500), licence OFL
assets/logo.svg   nouveau logo ; icon.png / icon_512.png / icon.ico régénérés
```

## Étapes

### 1. Squelette — **fait**
Fenêtre PySide6/QML, thème clair/sombre (suit le système, ou forcé),
jetons de couleur de la SPEC, polices Inter et JetBrains Mono embarquées,
nouveau logo (fenêtre, À propos, assets), barre latérale complète
(sélecteur de clé, Rechercher Ctrl K, trois espaces + badge, profils,
téléchargement en cours avec barre rayée animée, Raccourcis / Aide /
À propos), réduction en icônes (bouton, Ctrl B, automatique sous 960 px),
écran d'accueil `V2-Accueil`, onglet « L'application » de Personnaliser
(apparence, taille du texte, animations, langue — appliqués à chaud),
palette Ctrl K (cadre seulement), À propos, liste des raccourcis.
Données de démonstration avec `--demo`.

### 2. Ma clé (lecture seule) — **fait**
- `gui_qt/bridge/drives.py` (`DriveManager`) : clés détectées via
  `core/ventoy_scanner.py`, sondage léger des montages (2 s) + scan complet
  (30 s), identité = UUID du volume (`get_drive_hardware`, ajouté au core),
  nom automatique « Clé SanDisk 64 Go » ou nom personnalisé (prefs
  `drive_names`), dernière clé mémorisée (`last_drive_id`).
- `gui_qt/bridge/session.py` (`DriveSession`) : lecture des ISO
  (`scan_isos`), vérification en ligne (`check_all`) en tâche de fond,
  résultats ligne par ligne, tri « à mettre à jour d'abord », cache 15 min
  par clé, résumé (bandeau, tailles, place), intégrité SHA à la demande
  (`compute_checksum`, ajouté au core).
- Profils (`core/profiles.py` + `bridge/profiles.py`) et file de
  téléchargements (`bridge/downloads.py`) : plus rien d'écrit en dur, la
  barre latérale lit les vrais modèles (vides tant qu'il n'y a rien).
- Écran `V2-MaCle` : bandeau (lecture, vérification, vide, mises à jour,
  hors ligne, tout à jour), jauge segmentée cliquable, liste, panneau de
  détail ; état « Branche une clé Ventoy » ; sélecteur de clé + renommage,
  Ctrl 1 à 9, Ctrl R, F5.
- Mode `--demo` construit avec les vrais objets (dossiers temporaires,
  vérification hors ligne) ; `--drive DOSSIER` pour tester sans clé.
- Tests : `test_profiles.py`, `test_core_additions.py`,
  `test_gui_qt_bridge.py`, chargement QML de chaque état.
- Reste pour l'étape 3 : boutons « Mettre à jour », « Supprimer »,
  « Choisir une autre version » (affichés mais désactivés).

### 3. Téléchargements — **fait**
- `core/downloader.py` (ajouts) : `download_resumable` (reprise HTTP
  Range du fichier `.part`, pause = arrêt en gardant le `.part`, erreurs
  typées `DownloadInterrupted` / `DownloadCancelled` / `NotEnoughSpace`),
  `RateLimiter` (limite de débit modifiable en cours de route).
  `download_file` existant inchangé.
- `core/iso_manager.py` (ajout) : `suggest_space_to_free` (clé trop pleine :
  versions périmées, plus lourdes, plus anciennes ; rien n'est supprimé
  d'office).
- `gui_qt/bridge/downloads.py` : file globale, un téléchargement à la fois,
  reprise automatique après coupure (5 s, 10 s, 20 s, 30 s puis chaque
  minute), pause de toute la file depuis la carte, annuler / réessayer,
  après chaque téléchargement : `ventoy.json` (menu_class) et icône du
  thème, comme l'ancienne interface.
- `DriveSession` : « Mettre à jour », « Tout mettre à jour », « Supprimer
  de la clé » (confirmation), proposition de supprimer l'ancienne version,
  dialogue « clé trop pleine », statut « Ancienne version » quand la
  nouvelle est déjà sur la clé.
- Interface : carte de la barre latérale réelle + panneau des
  téléchargements (limite de débit), bandeau « Mise à jour en cours »,
  progression dans la liste et le panneau de détail, icône dans la barre
  système et notifications (`gui_qt/tray.py`).
- Tests : `test_downloader_resume.py` (vrai serveur HTTP local : Range,
  coupure, 404/503, place, débit), moteur de file et parcours complet de
  mise à jour dans `test_gui_qt_bridge.py`.
- Sons : étape 8.

### 4. Ajouter des ISO — **fait**
- `data/distros.json` (ajouts seulement) : phrase FR/EN et niveau pour les
  124 distributions, taille approximative et besoins pour les fiches
  proposées, listes `needs` (6 besoins) et `selections` (3 sélections).
- `core/version_checker.py` (ajouts) : `get_checker`, `fetch_latest`,
  `fetch_all_versions` pour une seule distribution ; Windows reste manuel
  (le bouton ouvre le site officiel).
- `gui_qt/bridge/addisos.py` : besoins, fiches (« Déjà sur la clé »,
  « Recherche… », « Dans la file »), sélections (n'ajoute que ce qui
  manque), profil depuis une sélection, recherche sans accents, catalogue
  par catégorie et architecture, navigateur de versions (stables ou non).
  L'ajout passe par la file globale de l'étape 3, dans le dossier choisi
  par `suggest_dest_folder`.
- « Choisir une autre version » (fiche ISO de Ma clé) ouvre le navigateur
  de versions ; la version choisie remplace l'ancienne (même proposition
  de nettoyage qu'une mise à jour).
- Sans clé : on parcourt, l'ajout est désactivé avec une explication.
- Le mode démo travaille sur une copie des préférences (il avait écrit sa
  clé fictive comme « dernière clé »).
- Tests : `test_catalog_data.py` (données, recherche de versions) et
  `TestAddIsos` dans `test_gui_qt_bridge.py`.

### 5. Créer une clé — **fait**
- `core/ventoy_installer.py` (ajouts) : `InstallOptions` et
  `install_option_args` (nom `-L`, GPT `-g`, Secure Boot `-s`/`-S`, espace
  réservé `-r` ; équivalents Windows `/GPT`, `/NOSB`, `/R:`), `clean_label`,
  `install_phase`, journal lu ligne par ligne pendant l'installation,
  `mount_first_partition_linux`, modèle de la clé. Corrigé : une clé sans
  table de partitions (FAT directement sur le disque) était vue comme non
  montée. Sans options, la commande est la même qu'avant.
- `gui_qt/bridge/creator.py` + `pages/CreateWizard.qml` : assistant plein
  écran en 4 étapes (clé, réglages, vérification avec case « J'ai compris »
  obligatoire, installation avec journal technique replié), puis « Ta clé
  est prête ! ». Ventoy est téléchargé et vérifié (SHA-256) dès l'ouverture,
  revérifié au moment d'installer. La nouvelle clé est sélectionnée et
  renommée ; « Remplir avec un profil » met ses ISO en file (Windows exclu :
  téléchargement manuel).
- Garde-fous : clés Ventoy exclues, alerte « Disque externe » au-delà de
  256 Go, la case se décoche dès qu'un réglage change, on ne peut ni annuler
  ni relancer pendant l'installation.
- Testé pour de vrai sur une clé USB de 16 Go : Ventoy 1.1.18 installé,
  clé détectée et sélectionnée (captures `real-*`).
### 6. Personnaliser — **fait**
- `core/grub_theme.py` (nouveau) : lecture/modification de `theme.txt`
  sans le réécrire (seule la valeur changée bouge : commentaires, ordre et
  espacements gardés), les 10 éléments du thème et leur état (complet /
  N manquants / facultatif), placement à l'écran, aperçu dessiné avec
  Pillow, découpe d'une image en 9 morceaux, ttf → pf2 (`grub-mkfont`),
  import zip (chemins dangereux refusés) et export zip, enregistrement
  avec `.bak` de chaque fichier remplacé, règle d'icône de Ventoy
  (`menu_class`).
- `gui_qt/bridge/theme_editor.py` + onglet « Menu de démarrage » : barre
  (dossier, nombre de modifications, Annuler, Importer, Exporter,
  Enregistrer sur la clé), aperçu 1920×1080 / 1366×768 / 1024×768 avec
  les vraies ISO de la clé et leurs icônes, test ↑↓, zones cliquables,
  cartes d'éléments, inspecteur (description, grille des 9 morceaux,
  « Découper une image en 9 », dépôt d'images renommées automatiquement,
  couleurs/valeurs, « Voir dans theme.txt »). Les changements restent en
  mémoire jusqu'à l'enregistrement. Clé sans thème : « Créer un thème de
  départ » (thème d'exemple de Ventoy) ou import.
- « L'application » : Sons (préférences, lecture à l'étape 8),
  Téléchargements (débit, reprise automatique : coupée, une coupure réseau
  devient une erreur ; notification ; icône de la barre système), Clavier.
- La démo a maintenant un thème sur la clé SanDisk (une icône manque
  exprès).

### 7. Profils — **fait**
- `core/profiles.py` (ajouts) : ordre naturel des versions, LTS
  (Ubuntu et dérivées : AA.04 avec AA pair ; Debian, Mint, Rocky… : toute
  version stable), version visée par chaque règle, état de chaque ISO du
  profil (conforme / périmée / absente, version sur la clé → version
  visée). Une version fixée que le vérificateur ne sait pas lire est
  cherchée dans le nom du fichier (« Win11_25H2_… »).
- `gui_qt/bridge/profiles.py` : profil sélectionné, une ligne par ISO,
  création / renommage / suppression, ajout et retrait d'ISO, changement de
  règle, mise en conformité par ligne ou « Tout mettre en conformité »
  (mise à jour, ajout, ou la version précise pour LTS / fixée ; Windows :
  page de téléchargement), import / export `.ventoyprofile`. La dernière
  LTS est cherchée une fois en arrière-plan.
- `pages/ProfilesPage.qml` (V2-Profils) : liste, bandeau de comparaison,
  menu de règle par ISO, fenêtre « Ajouter une ISO au profil », nouveau
  profil, renommer / supprimer, « Appliquer à une autre clé » (ouvre
  l'assistant avec le profil choisi pour l'après-installation). Un clic sur
  un profil de la barre latérale l'ouvre.
- Nouveaux composants `AppMenu` / `AppMenuItem` (menus aux couleurs du
  thème, clair et sombre).

### 8. Moments, accessibilité, sons — **fait**
- Palette Ctrl K complète, « clé trop pleine », sons, passe
  accessibilité (ordre de tabulation, contrastes, tailles de texte).

Fait (captures : `captures/etape-8/`) :
- `gui_qt/bridge/search.py` + `components/SearchPalette.qml` (V2-Moments
  « Recherche partout ») : ISO de la clé, systèmes à ajouter, profils, clés,
  actions et réglages, groupés par section ; sans texte, les ISO à mettre à
  jour et les actions principales. Accents ignorés ; un mot de moins de 3
  lettres doit commencer un mot. ↑ ↓ Entrée Échap ; une action exécute
  directement (thème, langue, sons, ajouter une ISO, vérifier…) ou ouvre la
  page / la fenêtre voulue (y compris l'onglet « L'application »).
- Sons (`gui_qt/sounds.py`, `assets/sounds/done.wav` / `error.wav`
  générés par `tools/make_sounds.py`, sans licence tierce) : fin de
  téléchargement, échec de téléchargement, échec de création de clé,
  message d'erreur ; chacun désactivable, aperçu en l'activant, un seul son
  par seconde.
- « Clé trop pleine », « Supprimer l'ancienne version », choix de clé,
  attente de téléchargement et « À propos » étaient déjà conformes.
- Accessibilité : contrastes WCAG AA (4,5:1) vérifiés par test dans les
  deux thèmes (`faint` et `ok` foncés en clair) ; nom accessible sur chaque
  bouton icône et chaque case à cocher ; focus visible sur les boutons
  dessinés à la main (zones de l'éditeur, liste des clés) ; ordre de
  tabulation parcouru sur les 4 pages. En texte « Très grand », les grilles
  (Ajouter, Personnaliser) passent à moins de colonnes et la page Profils
  empile liste / détail et replie en-tête, bandeau et lignes.
- Tests : `tests/test_accessibility.py`, `TestSearch`, `TestSounds`.

### 9. Packaging et nettoyage — **fait**
- PyInstaller (`--collect-data` QML/plugins Qt, polices), deb, rpm,
  AppImage, Inno Setup ; `main.py` lance la nouvelle interface ;
  suppression de `gui/` et de customtkinter.

Fait :
- `main.py` lance l'interface Qt (`--qt` toujours accepté, ignoré).
  `gui/` supprimé ; les 6 messages de l'installateur qu'il traduisait
  passent dans `core/i18n.py`, dont la langue suit le réglage de l'appli.
- Dépendances : customtkinter et darkdetect retirés (`requirements.txt`,
  `requirements-lock.txt`, `pyproject.toml`).
- Sons joués par le système (winsound, afplay, pw-play / paplay / aplay) :
  QtMultimedia vient de PySide6-Addons, absent de PySide6-Essentials, et
  aurait embarqué FFmpeg pour deux sons.
- `tools/build.py` : options PyInstaller communes à `build.sh` et
  `build.bat` (un seul fichier, QML, assets, catalogue, vérificateurs de
  `sources/`, modules Qt inutiles exclus). Binaire Linux : 93 Mo, démarre
  en ~5 s. `.deb` et AppImage construits et lancés ; rpm et Windows non
  testables ici (rpmbuild, Windows), scripts inchangés.
- CI : bibliothèques système de Qt installées pour les tests (offscreen) et
  `libxcb-cursor0` sur la machine de build (embarquée dans le binaire).
- `install.sh` cherchait le binaire dans `dist/` au lieu de `dist/linux/`.
- Wayland : `setDesktopFileName` pour l'icône du dock.
- README (fr/en), CHANGELOG (fr/en) ; `PlaceholderPage.qml` retiré.
- Tests : `tests/test_build.py` (options PyInstaller, plus de trace de
  l'ancienne interface).
