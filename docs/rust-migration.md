# ASTRA Core — historical Rust migration record

## Décision
This document records the original Rust prototype and its validation protocol. The R0–R2 labels identify historical engineering work, not current backlog priorities. Active scope, status and sequencing are owned by [GitHub Issues](https://github.com/volcoce/Astra/issues) and the [ASTRA Project](https://github.com/users/volcoce/projects/2); see also the [architecture decision](rust-first-roadmap.md).

At the time of this prototype, JavaScript Astronomy Engine 2.1.19 was the sole production engine. L'interface HTML/CSS/JavaScript et le stockage ne changent pas. Le prototype Rust est indépendant, sans dépendance Cargo et sans données personnelles. Il n'est ni intégré au bundle ni chargé par la WebView. Le toolchain est épinglé à Rust 1.85.1 comme référence reproductible, pas comme affirmation de dernière version.

## R0 : contrat de calcul et première parité
Le workspace `rust/` porte les primitives angulaires et l'approximation Lahiri existante. API expérimentale scalaire WASM (version 1) sans dépendance wasm-bindgen à ce stade. Le test Node compare le module WASM au vrai fichier `astro/core.mjs`, sur les limites angulaires et des dates synthétiques 1900–2100. Tolérance numérique 1e-10 degré, distincte de B6, qui n'est pas modifié. Une parité avec l'ancien calcul ne démontre pas son exactitude astronomique.

Depuis le dépôt :
```sh
cd rust
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo build --workspace --locked --release --target wasm32-unknown-unknown
cd ..
node --test tests/rust-parity.mjs
```

## Original migration sequence and current issue references
- Historical R1: contractualiser les types, erreurs, unités, incertitudes et bornes de validité. Inventorier tous les exports du moteur JS.
- Historical R2: migrer les fonctions pures de maisons/aspects et vérifier la parité, notamment les hautes latitudes, les signes et l'heure inconnue.
- [#52 — Ephemeris and event calculation evaluation](https://github.com/volcoce/Astra/issues/52): évaluer un fournisseur d'éphémérides Rust (licence, maturité, portage et précision), valider indépendamment les positions géocentriques et les événements; ne pas adopter de bibliothèque par simple popularité.
- [#53 — Versioned astronomy engine interface](https://github.com/volcoce/Astra/issues/53): établir la frontière WASM, envisager wasm-bindgen/Serde seulement si la complexité de l'API le justifie; tests de contrats et gestion des erreurs.
- [#54 — Experimental WASM integration](https://github.com/volcoce/Astra/issues/54): prototype hors production du chargement WASM offline, vérifier CSP/WebView, temps de démarrage, mémoire, taille du bundle, compatibilité et latence sur Galaxy A15.
- [#55 — Controlled experimental activation](https://github.com/volcoce/Astra/issues/55): activer le moteur derrière un choix explicite de développement; vérifier toutes les données et CI, B6 et tests physiques; basculer seulement après revue de parité et validation indépendante.
- [#56 — Retirement of replaced JavaScript calculations](https://github.com/volcoce/Astra/issues/56): supprimer le code JS remplacé uniquement après stabilisation et plan de retour arrière. TypeScript UI est un chantier distinct.

The original prototype left civil/IANA time handling and the production astronomical calculations in JavaScript. Its scope did not modify APK signing, storage format, permissions or visual references. These statements describe the prototype, not the current coverage of the Rust workspace. Consult the current issues and [engine architecture](../ARCHITECTURE.md) for present boundaries.
