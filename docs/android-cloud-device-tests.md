# ASTRA — tests Android distants, coût strictement nul

**PR #109 en brouillon.** Aucun chiffrement activé dans Preview ou release,
aucune facturation Google Cloud autorisée, aucune session payante lancée.

## Ce qui fonctionne déjà gratuitement

La CI GitHub Actions exécute la batterie de tests sur émulateur Android 35 :
reprise après interruption, migration, WebView, altération, perte de clé,
sauvegarde locale de test, signatures et exclusions empaquetées.

La CI compile également une **seconde APK de test instrumentée JUnit**,
destinée à un service de laboratoire Android distant. Seules les variantes
de test explicitement isolées activent le transport chiffré. L'artefact
`ASTRA-cloud-junit-isolated` d'une CI verte contient :

- `app-debug.apk` : application de test
  `org.astra.publicapp.preview.storagetest` (sans données utilisateur) ;
- `app-debug-androidTest.apk` : tests JUnit pour ce paquet isolé ;
- `SHA256SUMS`, rapports de signatures, `head-commit.txt`.

Le code prépare ces APK, mais **ne prouve pas une exécution physique**.

## Option Firebase Test Lab Spark : gratuite seulement si accessible sans Blaze

Les informations officielles Google consultées le 18 décembre 2026 se
**contredisent** :

- La [page des quotas Firebase Test Lab](https://firebase.google.com/docs/test-lab/usage-quotas-pricing)
  attribue encore au forfait gratuit **Spark** cinq exécutions quotidiennes
  sur appareils physiques et dix sur appareils virtuels.
- La [procédure récente de la console Test Lab](https://firebase.google.com/docs/test-lab/android/firebase-console)
  exige toutefois **Blaze**, donc un compte de facturation.
- Le successeur [Developer Device Platform](https://firebase.google.com/docs/test-lab/migrate-faq)
  exige lui aussi une facturation active. Firebase Test Lab disparaît
  le 30 septembre 2027.

**Règle stricte ASTRA : ne jamais passer à Blaze, ne pas fournir de moyen de
paiement ni créer de compte Cloud Billing pour ce chantier.** Si l'interface
demande Blaze/billing, interrompre immédiatement : ce chemin n'est alors pas
utilisable dans la contrainte 0 €. Ne pas contourner les règles de Google.

Si la console Test Lab propose encore le test instrumenté sous Spark, sur
un appareil physique, sans facturation :

1. Ouvrir https://console.firebase.google.com/ et créer un projet Spark.
2. Ouvrir **Test Lab**, puis **test d'instrumentation**.
3. Télécharger l'artefact `ASTRA-cloud-junit-isolated` du
   [workflow Android Preview](https://github.com/volcoce/Astra/actions/workflows/android.yml)
   réussi pour le commit HEAD exact de la PR #109.
4. Vérifier `head-commit.txt`, puis charger les deux APK depuis l'archive
   extraite : d'abord `app-debug.apk`, puis
   `app-debug-androidTest.apk` en tant qu'APK de test.
5. Sélectionner **un** appareil Android physique pris en charge,
   et éviter Orchestrator et les relances automatiques.
6. Si le test se termine, archiver le rapport de l'interface Google,
   l'identifiant de l'appareil, la version Android, le résultat de chaque test,
   ainsi que le SHA exact du paquet testé.

Un PASS exige le rapport réel Google ; un quota, un test non exécuté, un
appareil virtuel ou une erreur d'accès sont NON TESTÉ ou ÉCHEC, jamais PASS.
Un Galaxy A15 hébergé n'est pas garanti dans le catalogue historique
Firebase Test Lab : ne pas confondre avec le catalogue du successeur DDP.

## Périmètre du scénario JUnit

- Nouveau coffre natif synthétique sans clé préexistante.
- Écriture/lecture AES-GCM, absence de texte sensible factice dans le fichier.
- Clé Android Keystore non exportable via les API normales.
- Activity réelle + état WebView publié à l'origine de confiance.
- Refus des écritures périmées, altération et disparition de clé.
- Aucun profil, carnet, lieu, compte ou donnée réelle.

## Ce qui reste NON TESTÉ

Le test distant ne remplace ni le redémarrage utilisateur depuis les
paramètres Android, ni les scénarios complets de migration legacy après mort
du processus, ni le firmware exact du Galaxy A15 personnel, ni une sauvegarde
cloud ou le transfert Samsung Smart Switch à deux appareils. L'audit
OWASP MASVS/MASTG complet et la signature release restent des portes de sortie.

**La PR #109 reste brouillon.** Les tests gratuits de GitHub Actions sont
maintenus et ne dépendent d'aucune authentification Google, API facturable ou
abonnement. Aucun déclencheur payant n'est conservé dans le dépôt.
