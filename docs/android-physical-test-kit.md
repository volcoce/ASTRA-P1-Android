# ASTRA — kit de test Galaxy A15, sauvegarde et transfert

**Brouillon #109. Aucune activation dans ASTRA Preview ou release.** Le kit CI ne contient que les APK de test publics signés du paquet `org.astra.publicapp.preview.storagetest` et de son instrumentation. Leur clé n'est pas une clé de production. Ne saisissez aucun profil réel, lieu réel, journal personnel, identifiant ou donnée de compte.

## Prérequis et limites

- Télécharger uniquement l'artefact `ASTRA-Galaxy-A15-synthetic-test-kit` issu du run CI du commit PR consigné dans `head-commit.txt` et du checkout effectivement construit dans `commit.txt`. Vérifier le SHA-256 de l'archive GitHub et les sommes des deux APK. Ne pas remplacer un APK de test par Preview ou release.
- Ordinateur avec Python 3, SDK Android (platform-tools, cmdline-tools, build-tools), un Galaxy A15 en USB et autorisation ADB explicite. Le kit refuse tout paquet de test déjà installé, toute autre identité et tout modèle autre que les familles SM-A155 / SM-A156. Il n'interroge pas les données d'ASTRA Preview.
- Aucun effacement global, aucun changement de compte, aucun changement de transport de sauvegarde sur un téléphone personnel, aucune réinitialisation de téléphone. Les tests de destruction de clé/tamper ne ciblent que la fixture de l'application de test fraîchement installée. Les rapports contiennent des classifications, pas de données de profil.
- Si l'équipement n'est pas disponible, résultat **NON TESTÉ**, jamais un succès.

## Redémarrage utilisateur et tests isolés

Sur macOS ou Linux, depuis le dossier extrait (adapter le chemin SDK et le numéro ADB de l'appareil choisi) :

```sh
adb devices
python3 physical-storage-kit.py --sdk "$ANDROID_HOME" --serial SERIAL_A15 \\
  --synthetic-only --output ./galaxy-a15-evidence
```

Le script vérifie les empreintes des APK, l'identité, les signatures, le modèle et une installation fraîche. Il installe uniquement les deux paquets isolés et amorce une fixture synthétique. Dans les 90 secondes, appuyer sur **Ouvrir les paramètres Android**, puis **Forcer l’arrêt**, confirmer, puis attendre l'instruction de relance dans le terminal. Ne jamais appuyer sur **Effacer les données**. Rouvrir **ASTRA Storage Test** depuis son icône. Si le dialogue revient, refaire le parcours. Après l'observation du nouvel écran et du nouveau PID, le script arrête techniquement le seul paquet de test (sans effacement) pour vérifier le mode natif READY dans un processus d'instrumentation indépendant, avant le test de routine, qui vérifie la migration exacte, sauvegarde UI, conservation journal/brouillons/événements, authentification, refus des écritures obsolètes, altération et perte de clé. Le test final laisse volontairement une fixture endommagée, sans toucher à Preview. Conserver les rapports locaux, y compris les échecs. Ne pas prétendre avoir exécuté les 9 groupes de crash sur Galaxy si seul ce script a été exécuté.

## Sauvegarde Android : environnement de test dédié

Le contrôle statique décode les fichiers XML réellement empaquetés dans les trois APK et vérifie les exclusions des neuf domaines pour les formats historique, cloud et D2D. Il ne démontre pas à lui seul un comportement OEM.

Le test de transport local CI utilise uniquement un AVD jetable dédié, sélectionne un transport local figurant dans une liste stricte et exige d'abord la restauration d'une sentinelle d'un paquet témoin synthétique autorisant la sauvegarde. Il teste ensuite la restauration de l'application de test confirmée, après désinstallation/réinstallation de ce seul paquet, et exige l'absence de l'ancien JSON, du marqueur, du coffre, de sa clé et d'un fichier sentinelle. Un transport indisponible ou témoin non restauré produit NON TESTÉ ; aucune opération cloud ou compte personnel. Ce résultat, même réussi, ne valide ni le cloud réel ni un transfert inter-appareils.

Pour un test cloud réel, utiliser exclusivement un appareil de laboratoire et un compte de test dédié, sans aucune donnée personnelle : suivre [la procédure Android officielle](https://developer.android.com/identity/data/testingbackup), prouver d'abord la restauration d'une sentinelle de contrôle et vérifier ensuite l'absence des sentinelles ASTRA après restauration. Ne jamais activer/changer la sauvegarde générale sur le Galaxy personnel pour ce test. Conserver le type de transport et la preuve de contrôle, pas des données ou un jeton de compte.

## Transfert réel Samsung / Android

**Bloqué tant qu'un second appareil dédié n'est pas disponible.** Ne pas réinitialiser ni transférer tout le téléphone personnel. Sur deux appareils de laboratoire, installer l'application isolée, amorcer une fixture synthétique confirmée, puis utiliser le vrai parcours OEM (par exemple Smart Switch) vers la destination vierge dédiée. Vérifier la réussite du transfert grâce à une autre sentinelle synthétique de contrôle connue (pas seulement l'installation de l'APK). Avant la première ouverture ASTRA, exécuter `backup-empty` sur la destination équipée de l'instrumentation correspondante ; l'ancien JSON, marqueur, coffre, clé et fichier sentinelle doivent tous être absents. Si le paquet n'est pas transféré ou si le témoin n'est pas transféré, consigner le résultat exact et ne pas conclure automatiquement à l'exclusion des données.

Une simulation de transport sur un seul appareil n'est pas un transfert OEM réel. Android 12+ peut appliquer des politiques différentes selon le fabricant ; [règles Android](https://developer.android.com/identity/data/autobackup). Aucune autorisation d'activation, de fusion ou d'utilisation de données personnelles ne découle du kit ou d'une CI verte.
