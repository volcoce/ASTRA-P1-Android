# R2.1 — Aspects natals Rust

Historical R2.1 implementation record; this describes the scope and evidence of that prototype, not the current roadmap. Statut : prototype hors production. R2.1 porte la sélection d'aspect et l'orbe de `astro/natal.mjs`, sans modifier le code JavaScript, l'UI, les données, les dépendances ni B6. R0 ABI 1 et ses exports sont conservés.

## Contrat
- Cinq aspects dans l'ordre historique : conjonction 0°, sextile 60°, carré 90°, trigone 120°, opposition 180°. Le premier gagne en cas d'égalité.
- Séparation angulaire minimale ; comparaison de l'orbe non arrondi à la limite inclusive ; arrondi de l'orbe affiché au centième de degré.
- API Rust typée : Longitude, Body, BirthTime et OrbLimit fini non négatif. Les positions absentes ne sont pas fournies ; les doublons sont rejetés. Une heure inconnue exclut les contacts lunaires. Les résultats restent dans l'ordre d'entrée à orbe affiché égal.
- Le calcul sur Longitude validée normalise les entrées avant soustraction ; le test scalaire sur angles bruts préserve l'ordre arithmétique JavaScript. Des divergences aux seuils liées à la normalisation doivent être caractérisées avant activation. Aucune promesse de parité complète du futur adaptateur.
- Export scalaire expérimental `astra_natal_aspect(a,b,max_orb)` : -2 entrée invalide, -1 pas d'aspect, sinon indice historique * 10000 + orbe en centièmes. This is not the versioned engine interface tracked in [#53](https://github.com/volcoce/Astra/issues/53). Les noms/glyphes restent côté présentation.
- Les politiques d'orbes automatiques des transits restent hors périmètre.

## Validation
Le workflow Rust existant exécute formatage, lint, tests natifs, compilation WASM et tests différentiels Node. R2.1 ajoute une matrice de 148 angles x 148 angles x 4 limites, et 45 cas près des seuils, soit 87 661 comparaisons scalaires prévues contre la vraie fonction JS. Les tests natifs vérifient également le tri stable, les doublons, les entrées invalides et la règle de l'heure inconnue. La parité du calcul de liste complet et l'intégration navigateur restent à vérifier avant activation.

Aucun changement des tests ou seuils B6. Pas d'activation, de gain de performance affirmé ni de validation astronomique indépendante dans ce lot. R2.2 (equal and whole-sign houses) was separate from this historical implementation.
