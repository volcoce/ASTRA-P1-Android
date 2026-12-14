# R1 — Contrat du moteur ASTRA Core

Statut : API Rust expérimentale, sans activation dans l'application. R0 conserve son ABI scalaire 1 et les mêmes règles numériques. R1 ajoute une couche de types validés, sans changer l'ABI, les données ni les exports JS actuels. Aucune dépendance Cargo nouvelle.

## Contrats de domaine

| Type | Contrat |
| --- | --- |
| Longitude | degrés finis normalisés sur [0,360), pas de radians implicites |
| UtcInstant | entier Unix ms UTC, 1900-01-01 à 2100-12-31 inclus, bornes du prototype |
| GeoPosition | latitude [-90,90], longitude [-180,180], nord/est positifs |
| Body | dix identifiants anglais exacts existants |
| Zodiac | tropical ou sidereal ; Lahiri reste approximatif |
| HouseSystem | placidus, equal, whole |
| BirthTime | instant connu ou midi local estimé, explicitement distincts |
| NatalRequest | instant/qualité, lieu, zodiaque, maisons |
| CoreError | erreurs typées avec codes stables non localisés |

Le host JS résout les heures civiles IANA, les folds et le midi local avant conversion UTC. Les bornes R1 sont UTC et plus restrictives que les années civiles aux extrémités ; le futur adaptateur devra traiter explicitement les décalages de fuseau et les marges d'échantillonnage, jamais les tronquer. Ne pas brancher ce contrat sur les dates de transit tant que ces limites n'ont pas été validées. Les coordonnées polaires sont acceptées comme coordonnées, pas comme garantie de Placidus. L'heure inconnue interdit les angles/maisons et les contacts natals lunaires ; le midi n'est pas une heure de naissance déduite. Les sorties de calcul et leur provenance seront contractualisées avec leurs implémentations R2/R3.

## Inventaire de l'API JavaScript actuelle

- astro/core.mjs : mod, signed, angularDistance, BODY_IDS, ASPECTS, TARGETS, lahiriApprox, zodiacLongitude, signNames, locationLabel, formatSign, wallFields, localToUtc, isoDay, validateProfile.
- astro/runtime.mjs : BODIES, BODY_FR, TRANSIT_ORB_POLICY, automaticTransitOrb, tropicalLongitude, longitude, natalChart, transitSnapshot, moonPhase, dailySky, sunSignIngress, moonSignChanges, upcomingMoonPhases, transitContactWindow, compositeMidpoints, secondaryProgressions, calculateMonth. Réexporte aussi les fonctions de présentation et de domaine listées ci-dessous.
- astro/natal.mjs : tropicalHouses, houseOf, natalAspects, HOUSE_SYSTEMS, selectHouseSystem.
- astro/chart-layout.mjs : MIN_LABEL_SPACING_DEGREES, layoutPlanetLabels, groupWheelPlanets.
- astro/natal-learning.mjs : NATAL_ASPECT_FILTERS, describeNatalPillar, natalDistribution, natalDignities, formatSignExact, formatOrbExact, filterNatalAspects, describeNatalPlanet, describeNatalHouse, describeNatalAspect.
- astro/places.mjs : GEOCODING_PROVIDER, GEOCODING_ENDPOINT, normalizePlace, searchCities.
- astro/interpretations.mjs : PLANET_THEMES, ASPECT_THEMES, DISCLAIMER, describeEvent.
- astro/aspect-readings.mjs : ASPECT_BODIES, ASPECT_NAMES, PLANET_ROLES, ASPECT_MODES, describeAspectPair.

The JavaScript core owns the frozen `BODY_IDS` order and the five major `ASPECTS`. The runtime keeps a separate mutable `BODIES` copy for compatibility. Contact angles use the undirected 0–180° range. Only exact event searches use the additional mirrored targets on the 360° circle. [Catalog tests](../tests/engine-catalog.test.mjs) pin the order, labels, glyphs and angles independently.

La frontière navigateur window.ASTRA_ENGINE est définie en fin de runtime.mjs. Elle reste intacte, notamment le stockage astra-public-v1 et les chaînes françaises. Aucun export JS n'est supprimé.

## Répartition cible

Rust : calculs numériques, maisons/aspects, éphémérides, événements et règles de précision validées. Host JS/TypeScript : réseau géocodage, IANA, UI, formatage localisé, interprétation éditoriale, stockage. Les fonctions de géométrie d'affichage restent côté UI, sans déplacement des marqueurs physiques. Les orbes et conventions astrologiques ne deviennent pas des constantes astronomiques.

## Validation

Tests Rust de bornes, valeurs non finies, identifiants, heure inconnue, parité avec R0. Conserver le workflow R0 et ses 76 685 comparaisons. Aucun changement de B6. R1 est une PR empilée sur R0, à retargeter vers main après fusion R0 et à revalider. La CI Rust accepte temporairement la branche R0 comme base de PR pour valider R1 avant cette fusion. Pas de certification de précision ni de performance.
