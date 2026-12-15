# R2.2 — Maisons égales et signes entiers

Historical R2.2 implementation record; this describes the scope and evidence of that prototype, not the current roadmap. Prototype Rust hors production, sans dépendance nouvelle. Le calcul du véritable ascendant et du milieu du ciel reste hors périmètre (R2.3). Aucune modification du moteur JS, de l'interface, de B6 ou des données.

## Contrat
- Les angles de naissance fournis sont des Longitude R1 validées, dans le même zodiaque que les positions. Aucun calcul sidéral supplémentaire dans ce module.
- Maisons égales : douze cuspides à 30° d'intervalle, à partir de l'ascendant.
- Signes entiers : début du signe de l'ascendant, puis douze cuspides à 30° d'intervalle.
- ASC et MC réels préservés indépendamment des cuspides. Pas de calcul de latitude polaire ni de substitution Placidus dans ce lot.
- Heure inconnue : aucun résultat de maisons. Placidus demandé avec heure connue : erreur UnsupportedSystem.
- Attribution : règle historique du premier intervalle circulaire correspondant (début inclus, fin exclue). Pas de tolérance ajoutée aux frontières. La normalisation préalable de Longitude et les limites de précision flottante devront être prises en compte lors du futur adaptateur.
- Exports scalaires expérimentaux : astra_house_cusp(asc,mode,house) et astra_house_of(asc,mode,longitude), mode 0 égal / 1 entier. Ascendant canonique [0,360), maisons 1 à 12. Cuspide invalide = NaN ; attribution invalide/absente = 0. ABI R0 conservée ; these exports are not the versioned engine interface tracked in [#53](https://github.com/volcoce/Astra/issues/53).

## Validation
Tests natifs : conservation des angles, douze cuspides, passage 360°/0°, bornes invalides, heure inconnue et système non pris en charge. La CI Rust exécute également les tests différentiels existants et ajoute 306 ascendants × 2 systèmes × (12 cuspides + 39 positions) = 31 212 comparaisons prévues contre selectHouseSystem et houseOf de astro/natal.mjs, incluant les frontières de signes et de maisons à ±1e-8°. Comparaison exacte, sans assouplissement des tests antérieurs.

L'implémentation n'établit pas l'exactitude astronomique, la parité complète du futur adaptateur ni la validité des angles aux pôles. Production activation remains subject to [#55](https://github.com/volcoce/Astra/issues/55) and its validation requirements. R2.3 was separate from this historical implementation.
