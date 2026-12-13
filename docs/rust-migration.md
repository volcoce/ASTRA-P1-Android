# ASTRA Core — migration Rust progressive

## Décision
La trajectoire Rust-first à long terme (stockage, logique applicative et évaluation d'une UI native) est décrite dans [rust-first-roadmap.md](rust-first-roadmap.md). Les étapes ci-dessous restent les jalons immédiats du moteur ; aucun changement de frontend avant validation du socle.

Le moteur JavaScript Astronomy Engine 2.1.19 reste le seul moteur de production. L'interface HTML/CSS/JavaScript et le stockage ne changent pas. Le prototype Rust est indépendant, sans dépendance Cargo et sans données personnelles. Il n'est ni intégré au bundle ni chargé par la WebView. Le toolchain est épinglé à Rust 1.85.1 comme référence reproductible, pas comme affirmation de dernière version.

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

## Étapes suivantes, séparées
- R1 : contractualiser les types, erreurs, unités, incertitudes et bornes de validité. Inventorier tous les exports du moteur JS.
- R2 : migrer les fonctions pures de maisons/aspects et vérifier la parité, notamment les hautes latitudes, les signes et l'heure inconnue.
- R3 : évaluer un fournisseur d'éphémérides Rust (licence, maturité, portage et précision), valider indépendamment les positions géocentriques et les événements; ne pas adopter de bibliothèque par simple popularité.
- R4 : établir la frontière WASM, envisager wasm-bindgen/Serde seulement si la complexité de l'API le justifie; tests de contrats et gestion des erreurs.
- R5 : prototype hors production du chargement WASM offline, vérifier CSP/WebView, temps de démarrage, mémoire, taille du bundle, compatibilité et latence sur Galaxy A15.
- R6 : activer le moteur derrière un choix explicite de développement; vérifier toutes les données et CI, B6 et tests physiques; basculer seulement après revue de parité et validation indépendante.
- R7 : supprimer le code JS remplacé uniquement après stabilisation et plan de retour arrière. TypeScript UI est un chantier distinct.

Les dates civiles et IANA restent gérées par le moteur JS pour le moment. Les calculs astronomiques, maisons et transits ne sont pas encore portés. Aucune modification de la signature APK, du format de stockage, des permissions ou des références visuelles.
