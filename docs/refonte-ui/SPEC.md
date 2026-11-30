# Refonte de l'interface VentoyIsoUpdater (V2)

Ce dossier décrit la nouvelle interface validée. Les maquettes sont dans `maquettes/` (HTML : le code des écrans fait foi pour les textes, les couleurs, les espacements et les états). Le nouveau logo est dans `logo/`.

Les maquettes `*.dc.html` utilisent un petit runtime de prototypage (`support.js`, `<x-dc>`, `{{ }}`, `<sc-for>`, `<sc-if>`). Elles ne s'ouvrent pas telles quelles dans un navigateur : il faut les lire comme une spécification. La logique de démo est dans le bloc `<script type="text/x-dc">` en bas de chaque fichier (données d'exemple, états).

## Objectif

Remplacer l'interface CustomTkinter (`gui/app.py`, `gui/dialogs.py`) par une interface PySide6 moderne, utilisable par un débutant comme par un technicien.

- Ne pas toucher à `core/`, `sources/` ni `data/` sauf pour exposer ce qui manque (signaux de progression, reprise de téléchargement, etc.).
- Garder les tests existants verts ; ajouter des tests pour toute nouvelle logique métier (profils, découpe 9 morceaux, conversion de police, etc.).
- Garder l'i18n FR/EN (`gui/i18n.py` ou équivalent Qt).
- Garder le packaging (PyInstaller, deb, rpm, AppImage, Inno Setup) fonctionnel : adapter `build.sh`, `build.bat`, `pyproject.toml`, `requirements*.txt`.

## Choix techniques recommandés

- **PySide6 + Qt Quick (QML)** pour l'interface (animations douces, thèmes, mise en page fluide), avec un pont Python (`QObject`, propriétés, signaux, modèles `QAbstractListModel`) vers `core/`.
- Travail long (scan, vérifications, téléchargements, installation Ventoy) dans des threads (`QThreadPool` / `QRunnable` ou `QThread`), jamais dans le thread UI.
- Nouveau paquet `gui_qt/` à côté de l'ancien `gui/` le temps de la migration, puis suppression de l'ancien.
- Si QML pose problème au packaging, Qt Widgets avec feuille de style est une alternative acceptable, mais le rendu doit suivre les maquettes.

## Public et principes

- Grand public débutant ET techniciens / dépanneurs.
- Une seule interface, simple par défaut ; les détails avancés sont repliés (« Plus d'options », « Options avancées », « Voir dans theme.txt »).
- Vocabulaire simple avec le terme technique entre parenthèses (« Fichier intact (SHA-256) ») + infobulles « ? ».
- Pas d'emoji dans l'interface : icônes en trait fin arrondi (voir les SVG inline des maquettes).

## Navigation

Barre latérale (réductible en icônes sur fenêtre étroite) :
1. Logo + nom, bouton « réduire la barre ».
2. Carte **sélecteur de clé** (nom de la clé, version Ventoy, jauge d'espace, « + Créer une clé »). Clic = liste des clés (voir `V2-Moments`), raccourcis Ctrl 1 à 9.
3. Bouton **Rechercher** (Ctrl K) : palette de recherche globale (ISO de la clé, distributions à ajouter, actions, réglages).
4. Trois espaces : **Ma clé** (badge du nombre de mises à jour), **Ajouter des ISO**, **Personnaliser**.
5. Section **Profils** (liste + « Gérer »).
6. En bas : **téléchargement en cours** toujours visible (logo, nom, progression, pause, « + N en attente », limite de débit), puis Raccourcis / Aide / À propos.

## Écrans (fichiers de `maquettes/`)

### `V2-Accueil` : premier lancement, aucune clé
Illustration, phrase d'accroche, deux grands choix : « J'ai déjà une clé Ventoy » (état « En attente d'une clé… » qui pulse, détection automatique au branchement) et « Créer une clé Ventoy » (ouvre l'assistant). Liens : « Parcourir les ISO sans clé », « C'est quoi Ventoy ? ».

### `V2-MaCle` : écran principal
- À l'ouverture avec une clé : **vérification automatique** puis bandeau résumé (« Ta clé est presque à jour, 3 nouvelles versions, 12,6 Go » + « Tout mettre à jour »), ou état « Tout est à jour ».
- **Jauge segmentée** : un segment par ISO, couleur de la distro, survol = nom + taille, espace libre à droite.
- Liste des ISO (logo, nom, version locale → nouvelle, taille, pastille de statut : Mise à jour / À jour / À vérifier / Non reconnue).
- Clic sur une ISO = **panneau de détail** : description en une phrase, encart de mise à jour (taille, mention qu'on proposera de supprimer l'ancienne), ou encart « vérification manuelle » avec lien vers le site, dates d'ajout et de vérification, intégrité SHA-256 avec explication, dossier, « Plus d'options » repliées (nom de fichier, choisir une autre version), « Ouvrir le dossier », « Supprimer de la clé ».

### `V2-Ajouter` : ajouter des ISO
- Recherche dans les 65 distributions.
- **Par besoin** : Réparer un PC, Essayer Linux, Installer Windows, Monter un serveur, Sécurité, Jouer. Chaque besoin affiche des **fiches simples** : logo, nom, une phrase, niveau (Débutant / Intermédiaire / Avancé), poids, « Déjà sur la clé » ou « + Ajouter » (→ file d'attente).
- **Sélections prêtes** (packs : Clé de dépanneur, Découverte Linux, Installateur) ; « Créer un profil à partir d'une sélection ».
- Lien « Voir tout le catalogue par catégorie » (vue catalogue classique, filtres de catégorie, stables uniquement, choix d'architecture x86_64 / ARM64, toutes les versions).
- Il faudra enrichir `data/distros.json` : besoins, description courte FR/EN, niveau.

### `V2-Profils` : profils de clé
- Un profil = liste d'ISO à maintenir (règle par ISO : dernière version, dernière LTS, version fixée).
- Comparaison avec la clé branchée : conformes / périmées / manquantes, action par ligne et « Tout mettre en conformité ».
- « Appliquer à une autre clé » (clé vierge : installe Ventoy puis télécharge et copie les ISO), « Exporter » / « Importer » (fichier `.ventoyprofile`, JSON).
- Stockage des profils à côté des préférences (`core/preferences.py`).

### `V2-Personnaliser`
Deux onglets.

**Menu de démarrage** : éditeur de thème GRUB2 de Ventoy.
- Barre : dossier du thème, nombre de modifications non enregistrées, Importer un thème (.zip), Exporter, Enregistrer sur la clé.
- **Aperçu** fidèle (rendu à partir de `theme.txt` et des images), résolution 1920×1080 / 1366×768 / 1024×768, test de navigation ↑ ↓, compte à rebours animé, **zones cliquables** pour sélectionner un élément.
- **Éléments du thème** avec état (complet, N manquants, facultatif) :
  - Fond d'écran : `desktop-image`, `desktop-color`, résolution `gfxmode` dans `ventoy.json`
  - Titre : `title-text`, `title-font`, `title-color`
  - Cadre du menu : `+ boot_menu`, `menu_pixmap_style = "menu_*.png"` (9 morceaux nw n ne w c e sw s se), position et taille
  - Élément sélectionné : `selected_item_pixmap_style = "select_*.png"`, `item_color`, `selected_item_color`, `item_height`, `item_spacing`, `item_font`
  - Icônes des systèmes : `icons/<grub_class>.png`, `icon_width`, `icon_height`, `item_icon_space` (+ dépôt de logos 700+ existant)
  - Barre de défilement : `scrollbar_frame = "slider_*.png"`, `scrollbar_thumb = "thumb_*.png"`, `scrollbar_width`
  - Compte à rebours : `+ progress_bar` id `__timeout__`, `bar_style`, `highlight_style`
  - Raccourcis Ventoy : `+ label` avec `@VTOY_HOTKEY_TIP@`
  - Polices : fichiers `.pf2` déclarés dans `ventoy.json` (`theme.fonts`) ; import d'un `.ttf` converti en `.pf2` (via `grub-mkfont` si présent)
  - Boîte du terminal : `terminal-box = "terminal_box_*.png"` (9 morceaux)
- **Inspecteur** de l'élément choisi : explication simple, grille des 9 morceaux (présent / manquant), « Découper une image en 9 automatiquement », zone de dépôt d'images (renommage et rangement automatiques), réglages (couleurs avec pastille), « Voir dans theme.txt » (extrait lié à l'élément).
- Sauvegarde `.bak` avant écriture (comme aujourd'hui).

**L'application** : Apparence (Système / Clair / Sombre), Taille du texte (Normal / Grand / Très grand), Animations (coupées si le système demande moins d'animations), Langue, Sons (fin de téléchargement, erreur), Téléchargements (limite de débit, reprise automatique, notification système, icône dans la barre système pendant les téléchargements), Clavier (liste des raccourcis).

### `V2-CreerCle` : assistant de création
Étapes : 1. La clé (clés USB détectées, contenu actuel, alerte « disque externe » si > 256 Go ; les clés déjà Ventoy sont exclues, la mise à jour de Ventoy se fait depuis Ma clé) → 2. Réglages (nom de la clé `-L`, après l'installation : rien / appliquer un profil / choisir des ISO ; version Ventoy prête et vérifiée ; options avancées repliées : MBR/GPT `-g`, Secure Boot `-s`, espace réservé `-r`) → 3. Vérification (récapitulatif, alerte d'effacement, case « J'ai compris » obligatoire, bouton rouge « Effacer et installer ») → 4. Installation (étapes, progression, journal technique replié) → écran « Ta clé est prête ».

### `V2-Moments` : fenêtres par-dessus
Sélecteur de clé, palette Ctrl K, proposition de supprimer l'ancienne version après une mise à jour, « clé trop pleine » (propose quoi libérer, rien supprimé d'office), coupure de téléchargement avec reprise, À propos.

### `V2-Logo`
Nouveau logo. Fichiers prêts dans `logo/` : `ventoyisoupdater-logo.svg`, `icon.ico`, `icon_256.png`, `icon_512.png`. Remplacer `assets/icon.ico` et `assets/icon.png`, mettre à jour `tools/generate_ico.py` si besoin.

## Design

- Police **Inter** (embarquée dans l'appli), **JetBrains Mono** pour les noms de fichiers et chemins.
- Accent **teal**. Thème clair/sombre qui suit le système.
- Rayons : 8 à 10 px (boutons), 12 à 18 px (cartes). Cibles cliquables ≥ 32 px, 44 px pour les actions principales.
- Animations douces (150 à 250 ms : fondu, léger déplacement, pulsation d'attente, barre de progression rayée) ; toutes désactivables.
- Sons : fin de téléchargement, erreur. Rien d'autre.

Jetons de couleur (copiés des maquettes) :

| Jeton | Clair | Sombre |
|---|---|---|
| bg | #f6f7f9 | #111317 |
| side | #eef0f3 | #16191e |
| surface | #ffffff | #1b1f25 |
| surface2 | #f2f4f7 | #222730 |
| border | #dde1e7 | #2a2f38 |
| text | #15181d | #e7e9ed |
| muted | #59626e | #9ba3ae |
| faint | #69727e | #8a929d |
| accent (texte, liens) | #0f766e | #2dd4bf |
| accentbg (boutons) | #0f766e | #14b8a6 |
| onaccent | #ffffff | #04201d |
| accentsoft | #e0f2ef | #12302d |
| ok / oksoft | #1a7f45 / #e4f4ea | #5fd08a / #16271c |
| warn / warnsoft | #9a5300 / #fdf0dc | #f0a24b / #2a2016 |
| danger / dangersoft | #b42318 / #fdeceb | #ff8a80 / #2a1616 |
| hover | #e9ecf0 | #232831 |

## Accessibilité

- Tout au clavier (ordre de tabulation logique, focus visible), raccourcis : Ctrl K recherche, Ctrl R vérifier, Ctrl N ajouter des ISO, Ctrl 1 à 9 changer de clé, ? liste des raccourcis.
- Libellés accessibles sur tous les boutons icônes (`Accessible.name` en QML).
- Contraste texte ≥ 4.5:1 dans les deux thèmes.
- Taille du texte réglable sans casser la mise en page.

## Fonctions nouvelles côté logique (à ajouter dans `core/`)

- File de téléchargement globale avec **reprise** (HTTP Range), **limite de débit**, pause.
- « Tout mettre à jour », puis proposition de supprimer l'ancienne ISO.
- Calcul « clé trop pleine » + suggestions (plus lourdes, périmées, moins récentes).
- Profils (modèle, comparaison avec une clé, import/export JSON).
- Plusieurs clés : noms personnalisés, mémorisation.
- Installation Ventoy avec options `-g`, `-s`, `-r`, `-L` ; mise à jour de Ventoy sur une clé existante (`-u`).
- Thème : découpe 9 morceaux, conversion ttf → pf2, import/export zip.
- Notifications système, icône de barre système pendant les téléchargements.

## Ordre de travail conseillé

1. Squelette PySide6/QML : fenêtre, barre latérale, navigation, thèmes clair/sombre, polices, logo.
2. Ma clé branchée sur `core/ventoy_scanner.py` et `core/version_checker.py` (lecture seule d'abord).
3. Téléchargements (file globale) branchés sur `core/downloader.py`, puis reprise et limite de débit.
4. Ajouter des ISO (besoins, fiches, catalogue complet).
5. Assistant de création branché sur `core/ventoy_installer.py`.
6. Personnaliser : réglages appli, puis éditeur de thème GRUB.
7. Profils.
8. Moments (palette Ctrl K, clé pleine, etc.), accessibilité, sons.
9. Packaging et suppression de l'ancien `gui/`.
