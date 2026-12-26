# nethserver.fr

Site de la communauté francophone de NethServer 8. Il est construit avec Hugo.

## Obtenir Hugo

La version de Hugo est fixée dans le fichier `hugo.version`, avec sa somme SHA-256. Ces commandes fonctionnent sur Linux amd64 seulement. Lancez-les à la racine du dépôt. Hugo est installé dans `~/.local/bin`, hors du dépôt.

```bash
. ./hugo.version
F=hugo_${HUGO_VERSION}_linux-amd64.tar.gz
D=$(mktemp -d)
curl -fsSL -o "$D/$F" "https://github.com/gohugoio/hugo/releases/download/v$HUGO_VERSION/$F"
echo "$HUGO_SHA256  $D/$F" | sha256sum -c - && mkdir -p ~/.local/bin && tar -xzf "$D/$F" -C ~/.local/bin hugo
~/.local/bin/hugo version
```

Si la somme est fausse, rien n'est installé.

## Lancer le site

```bash
~/.local/bin/hugo server
```

Ouvrez l'adresse affichée par la commande.

Pour construire le site dans le dossier `public/` :

```bash
~/.local/bin/hugo --panicOnWarning
```

## Modifier un texte

- Le texte de la page d'accueil est dans `layouts/home.html`.
- L'en-tête est dans `layouts/_partials/header.html`.
- Le pied de page est dans `layouts/_partials/footer.html`.
- Le titre et la description de la page sont dans `content/_index.md`.

## Modifier une carte

Les cartes sont dans `data/applications.yaml`. Une carte a quatre champs :

- `usage` : le besoin, par exemple « Vos fichiers ».
- `applications` : les applications. La page ajoute « avec » devant.
- `remplace` : le service remplacé. La page ajoute « Remplace » devant et le point final.
- `origine` : le dépôt d'où vient l'application.

Une carte s'affiche sur l'accueil si elle a un bloc `accueil`. Ce bloc donne un texte plus court. Il remplace seulement les champs qu'il contient. L'ordre du fichier est l'ordre d'affichage.

Pour une espace insécable, écrivez `\u00a0` dans un texte entre guillemets doubles.

## Changer la version de Hugo

Modifiez les deux lignes de `hugo.version`. La somme est dans le fichier `checksums.txt` de la [publication Hugo](https://github.com/gohugoio/hugo/releases). Prenez celle de l'archive `linux-amd64.tar.gz`, sans `extended`.

## Licences

- Le code est sous licence GPL-3.0-or-later, voir `LICENSE`.
- Les textes et les dessins sont sous licence CC BY-SA 4.0, voir `LICENSE-CC-BY-SA-4.0.txt`.

Certains fichiers contiennent les deux. La licence dépend alors de la nature du contenu.
