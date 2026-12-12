# ASTRA — Socle technique stable (0.9 / 1.0)

Statut : plan de travail, non certification. Objectif : préserver le produit actuel et rendre les évolutions sûres. Aucun ajout fonctionnel ni changement de framework avant la validation du socle. Le comportement, les données locales `astra-public-v1`, la géométrie des roues et les références historiques B6 restent protégés.

## Ordre de livraison

| Lot | Priorité | Travail | Preuve de validation |
| --- | --- | --- | --- |
| Q0 | Bloquant | Terminer P4 (#6), Android CI et B6, tester le Galaxy A15, identifier l'APK de référence | SHA, rapports, APK, rapport physique PASS/FAIL/non testé |
| Q1 | Haute | Inventorier modules, dépendances, code mort, responsabilités moteur/UI/stockage/Android; proposer des extractions petites et réversibles | carte des modules, tests de caractérisation, PR indépendantes |
| Q2 | Haute | Conventions JS/CSS/Java/Python; ESLint et formatage progressifs après mesure de l'existant; Stylelint existant; design tokens et catalogue | zéro nouvelle violation, lint et tests CI; pas de reformattage massif mêlé à une correction |
| Q3 | Haute | Contrats de données, validation d'import JSON, compatibilité et migrations, dates/fuseaux, références astronomiques indépendantes | fixtures synthétiques, tests de migration et de précision; tolérances justifiées |
| Q4 | Haute | WCAG 2.2 AA applicable, HTML sémantique, focus, clavier, TalkBack, zoom, contraste, 320px, gestes et thèmes | matrice critère/écran/preuve, tests axe et manuels |
| Q5 | Haute | MASVS/MASTG : modèle de menace, WebView, pont JS, URL, stockage, imports, réseau, permissions, dépendances, signature et confidentialité | inventaire de contrôles, résultats et corrections; aucune donnée réelle dans les fixtures |
| Q6 | Haute | Mesures démarrage, mémoire, fluidité et calculs; fixer budgets après mesure de référence | protocole reproductible, appareils et versions, P50/P95, comparaison avant/après |
| Q7 | Haute | Builds reproductibles, verrouillage des dépendances, versions des outils, provenance des artefacts, revue CI, protection main, rollback | build propre, rapport de contrôles, procédure de récupération testée |
| Q8 | Bloquant pour publication | Documenter contrats, architecture, décisions et guide contribution; versionner, signer avec clé de production distincte, vérifier migration et distribution | checklist release et rapport signé par le responsable du projet |

## État initial vérifié
- npm lockfile présent, dépendances directes épinglées, Stylelint et tests Node intégrés à Android CI; Gradle et versions Playwright fixés. Le fallback npm install sans lockfile dans CI doit être supprimé après P4.
- Android utilise un package Preview distinct et une signature de test connue; jamais les distribuer comme version de production.
- Manifest actuel : permission INTERNET seule, cleartext et backup désactivés. Ce ne sont pas des preuves d'un audit de sécurité complet.
- B6 historique reste strict, sans tolérance, masque ni réécriture des références. P4 ajoute une matrice de 154 états/configurations à la matrice responsive de 638.
- Le test de contrat ajouté dans ce lot protège la cohérence de version, le lockfile, les dépendances directes exactes et les limites manifest actuelles. Toute évolution légitime de ces contrats nécessite une mise à jour explicite et une revue.

## Référentiels
- [WCAG 2.2](https://www.w3.org/TR/WCAG22/), niveau AA applicable.
- [Android Core App Quality](https://developer.android.com/docs/quality-guidelines/core-app-quality) : qualité native, compatibilité, stabilité.
- [OWASP MASVS](https://mas.owasp.org/MASVS/) et MASTG : vérifier les contrôles applicables avec preuves automatisées et manuelles.
- [HTML Living Standard](https://html.spec.whatwg.org/), [ECMAScript](https://tc39.es/ecma262/), [BCP 47](https://www.rfc-editor.org/rfc/rfc5646), ISO 8601 pour formats temporels d'échange, [SemVer](https://semver.org/) pour versions applicatives, [Conventional Commits](https://www.conventionalcommits.org/) pour les nouveaux commits lorsque pertinent.
- Évaluer les obligations RGPD et les règles de distribution selon le périmètre réel; pas de déclaration de conformité juridique sans revue.

## Definition of done
Une PR doit avoir un périmètre réduit, préserver les fonctions et données, documenter son effet et ses limites, fournir les tests pertinents et obtenir des CI vertes avant fusion. Les audits distinguent PASS / FAIL / NON TESTÉ / NON APPLICABLE (avec justification), avec référence, SHA, environnement et preuve. Une CI verte ne vaut ni validation physique ni certification.
Cibles : zéro échec des tests obligatoires, zéro nouvelle violation de lint, zéro vulnérabilité critique non résolue, zéro perte de données et zéro crash/ANR observé pendant les parcours de recette. Couverture métier 90 % et cadence 60 Hz sont des objectifs à instrumenter et calibrer, pas des résultats acquis. La conformité WCAG AA ne se déduit pas d'axe seul. Aucun assouplissement B6.
Le socle interne stable et la publication publique sont deux jalons distincts. Aucune signature de production, publication publique, ou réécriture historique automatique dans ce lot.
