# ASTRA — trajectoire Rust-first (décision d'architecture)
Date : 2026-12-13. Historical architecture proposal with subsequent issue references; not a parallel roadmap. Current scope, status and work selection are owned by the [ASTRA Project](https://github.com/users/volcoce/projects/2) and [GitHub Issues](https://github.com/volcoce/Astra/issues). Objectif long terme : maximiser le code métier Rust partagé, jusqu'à une application sans WebView si les preuves le permettent. Le moteur, le stockage et la logique métier sont prioritaires ; le choix de l'interface native n'est pas encore validé.

## Architecture invariants and historical reference baseline
- Historical baseline: R0 and R1 had been integrated; JavaScript remained the active engine. The architecture proposal did not activate Rust or change product behavior.
- Stable internal release ([#51](https://github.com/volcoce/Astra/issues/51)):  CI Android/Rust intégrées, audit historique B6 sans modification de seuils, recette physique Galaxy A15, APK de référence avec SHA, version, signature et rapport. Une build Preview n'est pas une release publique.
- Préserver les parcours, données astra-public-v1, exports, précision, heure inconnue, fuseaux IANA/DST, accessibilité et politique réseau. Aucune activation du nouveau moteur avant validation du socle ; les travaux de recherche et de développement Rust peuvent avancer avant la recette physique finale. Applicable quality and release checks remain governed by their current backlog issues and dependencies.
- Ne pas engager de migration générale TypeScript/Kotlin uniquement pour les supprimer ensuite ; corriger le code existant si nécessaire. Conserver les adaptateurs de plateforme requis, même s'ils ne sont pas Rust.

## Historical foundation and related backlog issues
| Lot | Périmètre | Critère de sortie |
| --- | --- | --- |
| Historical R0–R1 | Primitives, ABI expérimentale et contrats typés | Intégration et CI vertes ; voir rust-migration.md et rust-core-contract.md |
| Historical R2 | Maisons et aspects purs, orbes et conventions séparés | Tests différentiels JS/Rust, frontières, pôles, ordre stable, heure inconnue, tolérances justifiées |
| [#52](https://github.com/volcoce/Astra/issues/52) | Éphémérides, événements et précision | Choix documenté du fournisseur (licence, données offline, exactitude), oracle astronomique indépendant, fenêtres de transit et incertitudes |
| [#53](https://github.com/volcoce/Astra/issues/53) | Interface moteur versionnée | Contrats d'entrée/sortie, erreurs typées, unités, provenance, compatibilité, bornes temporelles sans troncature |
| [#54](https://github.com/volcoce/Astra/issues/54) | WASM dans WebView, hors production | Mesures sur Galaxy A15, démarrage, mémoire, taille, CSP, offline, annulation et erreurs |
| [#55](https://github.com/volcoce/Astra/issues/55) | Activation expérimentale | Drapeau explicite, parité fonctionnelle, sécurité, validation physique et rollback testé |
| [#56](https://github.com/volcoce/Astra/issues/56) | Retrait du moteur JS remplacé | Tous les calculs couverts, validation indépendante, stabilité et retour arrière documentés |
| [#57](https://github.com/volcoce/Astra/issues/57) | Stockage Rust | Import/export compatible, migrations atomiques et réversibles, journal intact, récupération après interruption, tests synthétiques |
| [#58](https://github.com/volcoce/Astra/issues/58) | Logique applicative Rust | État, navigation, commandes et événements indépendants du frontend, frontières I/O et plateforme, tests de parcours |
| [#74](https://github.com/volcoce/Astra/issues/74) | Prototype UI natif indépendant | Comparaison Slint en priorité avec alternatives si nécessaire ; voir protocole ci-dessous |
| [#75](https://github.com/volcoce/Astra/issues/75) | Migration écran par écran | Parité des fonctions, roue, gestes, accessibilité et thèmes ; aucun écran de production supprimé avant remplacement validé |
| [#75](https://github.com/volcoce/Astra/issues/75) | Retrait de la WebView | Recette complète, migration et rollback, aucune régression majeure, décision du propriétaire fondée sur mesures |
| [#76](https://github.com/volcoce/Astra/issues/76) | Portages additionnels | Adaptateurs et builds de chaque plateforme, tests et distribution séparés |

## Architecture logique candidate
- astra-core : calcul pur et contrats ; aucune dépendance UI, réseau, stockage ou plateforme.
- astra-storage : persistance, versionnage, import/export ; backend choisi après étude.
- astra-app : cas d'usage, état et orchestration, interfaces vers stockage et plateforme.
- astra-ui : frontend actuel jusqu'à décision #74 ; prototype natif séparé, jamais imposé par une réécriture globale.
- astra-platform : cycle de vie, fichiers, clavier, accessibilité, notifications et autres services OS. Adaptateurs Android/iOS/Desktop selon besoins et contraintes.
Ces noms sont indicatifs ; ne pas créer de crates vides prématurément. Les dépendances pointent vers le domaine, pas vers les détails de plateforme. Les calculs et tests métier doivent être utilisables indépendamment du frontend.

## Protocole de décision UI native (#74)
Slint est un candidat, pas une dépendance approuvée. Vérifier au moment du prototype licences, support Android/iOS, intégration et maintenance, accessibilité (TalkBack, focus, taille du texte), clavier/IME, insets, gestes, rendu de la roue et export. Comparer à la WebView actuelle sur les mêmes données synthétiques, matériel, scénario et conditions. Tester au moins démarrage froid/chaud, latences P50/P95, mémoire, taille APK, cadence/temps de frame, consommation et stabilité ; définir les budgets après mesure de référence, avant comparaison. Ne pas confondre rAF avec FPS GPU. Conserver rapports et limites, notamment les fonctionnalités manquantes. Si le candidat n'atteint pas les critères, conserver WebView avec métier Rust ou évaluer une autre UI. Pas de promesse de gain ni de support multiplateforme sans preuve.

## Qualité et intégration
Chaque lot fait l'objet de petites PR réversibles, avec cargo fmt/clippy/tests --locked, parité numérique, CI Android et validations applicables. B6 historique conserve ses références et zéro pixel de différence ; une nouvelle interface exige son propre protocole de régression et de parité UX, sans faire passer artificiellement B6. The applicable accessibility ([#48](https://github.com/volcoce/Astra/issues/48)), security ([#49](https://github.com/volcoce/Astra/issues/49)) and physical-device checks remain release gates. Aucune fusion avec CI requise non validée ; aucune activation automatique du nouveau moteur. Voir quality-baseline.md.

## Recorded sequencing decision (2026-12-15)
Historical baseline: R0–R2.3 had been integrated. The owner decided on 2026-12-15, after #81 integration, to prioritize the [ephemeris and event calculation evaluation (#52)](https://github.com/volcoce/Astra/issues/52); see [the ephemeris evaluation](jpl-ephemeris.md). Physical acceptance is deferred to final QA, and remains mandatory before stable release and controlled activation. Storage, application logic and platform work (#57, #58, #74–#76) remain subject to the dependencies and acceptance criteria in their issues. Consult the Project for current work selection.
