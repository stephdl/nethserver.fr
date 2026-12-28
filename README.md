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

Pour construire un aperçu, à ne pas faire référencer :

```bash
~/.local/bin/hugo --panicOnWarning --environment preview
```

Chaque page d'un aperçu a `noindex`. Une construction normale n'en ajoute jamais, sauf sur la page 404.

## Modifier une page

Quand vous changez le texte d'une page, mettez la date du jour dans `lastmod`, en haut de son fichier dans `content/`. Cette date va dans `sitemap.xml`. Hugo ne peut pas la trouver seul, car les textes sont dans `layouts/`.

## Vérifier le site

Il faut Hugo, installé comme ci-dessus, Python 3.11 ou plus et Node 22.13+ ou 24+.

Installez pa11y-ci et son navigateur une fois :

```bash
(cd checks && npm ci --ignore-scripts)
(cd checks && npx --no puppeteer browsers install chrome-headless-shell)
```

Puis lancez les contrôles et les tests du vérificateur :

```bash
python3 checks/check.py
python3 checks/test_check.py
```

`check.py` construit le site deux fois. La seconde construction est un aperçu. Il cherche :

- les liens internes cassés et les ancres absentes ;
- les images sans texte alternatif ;
- les ressources chargées depuis un autre domaine ;
- les adresses vides, par exemple `src=""` ;
- les éléments `<style>` et `<base>`, et les attributs `style=` ;
- les titres absents ou en double, les descriptions vides, et les pages sans un seul `h1` ;
- les adresses canoniques fausses ;
- les `noindex` en trop ou absents ;
- les erreurs dans `sitemap.xml` et `robots.txt` ;
- les erreurs d'accessibilité WCAG 2 AA, en mode clair et en mode sombre.

Les nouvelles pages sont vérifiées sans rien déclarer. Une page de redirection, par exemple un alias de Hugo, n'est pas testée pour l'accessibilité. Son nom est affiché et sa cible est vérifiée. Les liens vers d'autres sites sont testés à part, voir « Vérifier les liens externes ». GitHub lance la même commande sur chaque pull request.

Sur Ubuntu, Chrome peut afficher « No usable sandbox ». La [page de Chromium](https://chromium.googlesource.com/chromium/src/+/main/docs/security/apparmor-userns-restrictions.md) explique quoi faire.

## Vérifier les liens externes

Chaque lundi, le workflow `links` ouvre tous les liens du site vers d'autres sites. Il ne bloque jamais une pull request ni une publication. Pour le lancer à la main, ouvrez l'onglet Actions, choisissez `links`, puis « Run workflow ».

Le résumé de l'exécution classe les liens en trois listes :

- `Dead` : page absente (404 ou 410), site introuvable ou injoignable, certificat ou adresse invalide. L'exécution est rouge.
- `Tolerated` : le site répond, mais refuse les robots, ou il a une panne passagère. L'exécution reste verte. Ouvrez ces liens dans un navigateur de temps en temps. Celui de Weblate y est toujours.
- `Good` : le lien fonctionne.

Si l'exécution est rouge :

1. Lisez le lien et la page dans le résumé.
2. Ouvrez le lien dans un navigateur.
3. S'il fonctionne, relancez le workflow.
4. S'il est mort, corrigez-le ou retirez-le dans `layouts/`, par une pull request.

L'exécution est aussi rouge si aucun lien ne répond. Le réseau de GitHub est alors sans doute en panne : relancez plus tard.

GitHub arrête ce contrôle après 60 jours sans activité dans le dépôt. Pour le remettre en marche, ouvrez l'onglet Actions, choisissez `links`, puis « Enable workflow ».

Pour lancer le contrôle sur votre machine :

```bash
~/.local/bin/hugo --panicOnWarning --destination /tmp/nethserver-liens
python3 checks/links.py /tmp/nethserver-liens
```

## Voir l'aperçu d'une pull request

Chaque pull request a un aperçu à l'adresse `https://stephdl.github.io/nethserver.fr/pr-N/`. `N` est le numéro de la pull request.

L'adresse est aussi dans le résumé du workflow `checks`, dans l'onglet Actions. L'aperçu est en ligne après quelques minutes. Chaque nouveau commit le met à jour. Si un contrôle échoue, l'aperçu ne change pas.

L'aperçu disparaît quand la pull request est fermée ou fusionnée.

Il n'y a pas d'aperçu pour une pull request ouverte depuis un fork ou par Dependabot. Les contrôles sont lancés quand même.

Un aperçu peut rester en ligne si la pull request avait un conflit à sa fermeture. La prochaine fermeture d'une pull request du dépôt le retire. Pour le retirer tout de suite, relancez une exécution récente du workflow `preview-cleanup`.

## Voir l'aperçu de `main`

L'aperçu de la branche `main` est toujours en ligne : <https://stephdl.github.io/nethserver.fr/main/>. Chaque page a `noindex`.

Il est mis à jour après chaque fusion dans `main`, en quelques minutes. Si deux fusions sont très proches, seule la plus récente est publiée. Elle contient aussi les changements de l'autre.

Si un contrôle ou la publication de l'aperçu échoue, l'ancien aperçu reste en ligne. Un échec de l'aperçu ne bloque pas la publication du site.

Pour réessayer, ouvrez l'exécution du workflow `checks` de la dernière fusion, dans l'onglet Actions. Puis cliquez sur « Re-run all jobs ». C'est possible pendant 30 jours. Relancer une exécution plus ancienne ne change pas l'aperçu. La prochaine fusion réussie le met aussi à jour.

## Publier le site

Fusionnez une pull request dans `main`. GitHub construit le site, puis lance les contrôles. S'ils passent, il ajoute le site à la branche `production`, dans le dossier `public/`. Si un contrôle échoue, `production` ne change pas.

Ne modifiez jamais la branche `production` à la main.

Le fichier `public/version.txt` contient le commit de `main` qui est publié. Si deux fusions sont très proches, la plus récente peut être publiée seule. Elle contient aussi les changements de l'autre.

Pour revenir en arrière, cliquez sur « Revert » dans la pull request fusionnée. Puis fusionnez la nouvelle pull request. Relancer une ancienne exécution ne revient pas en arrière.

Si la publication échoue, ouvrez l'exécution du workflow `checks` dans l'onglet Actions. Puis cliquez sur « Re-run failed jobs ». C'est possible pendant 30 jours.

Si l'erreur est « None of the provided artifact IDs were found », les fichiers du site ont été supprimés ou remplacés. Ne relancez pas. Regardez d'abord les paquets npm.

## Installer le serveur

Le guide pour mettre le site sur un NethServer 8 est dans [`serveur/`](serveur/).

## Modifier un texte

Le texte de chaque page est dans un fichier de `layouts/`. Son titre et sa description sont dans un fichier de `content/`.

Chaque titre doit être unique. Le titre et la description servent aussi aux balises Open Graph, lues lors d'un partage. L'image de partage est la même pour toutes les pages.

| Page | Texte | Titre et description |
|---|---|---|
| Accueil | `layouts/home.html` | `content/_index.md` |
| Applications | `layouts/applications.html` | `content/applications.md` |
| Installer | `layouts/installer.html` | `content/installer.md` |
| Communauté | `layouts/communaute.html` | `content/communaute.md` |
| Remplacer Google | `layouts/remplacer-google.html` | `content/remplacer-google.md` |
| Souveraineté des données | `layouts/souverainete-des-donnees.html` | `content/souverainete-des-donnees.md` |
| Mentions légales | `layouts/mentions-legales.html` | `content/mentions-legales.md` |
| Page introuvable (404) | `layouts/404.html` | `layouts/404.html` |

- L'en-tête est dans `layouts/_partials/header.html`.
- Le pied de page est dans `layouts/_partials/footer.html`.

## Modifier une carte

Les cartes sont dans `data/applications.yaml`. Une carte a quatre champs :

- `usage` : le besoin, par exemple « Vos fichiers ».
- `applications` : les applications. La page ajoute « avec » devant.
- `remplace` : le service remplacé. La page ajoute « Remplace » devant et le point final.
- `origine` : comment obtenir l'application. Reprenez les mots de la section « D'où viennent les applications » de la page Applications.

Chaque carte s'affiche sur la page Applications. Elle s'affiche aussi sur l'accueil si elle a un bloc `accueil`. Ce bloc donne un texte plus court. Il remplace seulement les champs qu'il contient. L'ordre du fichier est l'ordre d'affichage.

Un bloc `accueil:` vide ne montre pas la carte sur l'accueil. Écrivez `accueil: {}` pour la montrer avec ses textes longs.

Un texte qui contient ` : ` doit être entre guillemets doubles. Pour une espace insécable, écrivez `\u00a0` dans un texte entre guillemets doubles.

## Refaire l'image de partage

Les réseaux sociaux affichent `assets/share.png` quand on partage une page. Sa source est `assets/share.svg`. Elle contient une copie du dessin de `layouts/_partials/drawings/house.html` : si la maison change, changez les deux.

Il faut les polices Noto Serif et Noto Sans, et le navigateur installé dans « Vérifier le site ». Modifiez `assets/share.svg`, puis lancez :

```bash
CHROME=$(ls -d ~/.cache/puppeteer/chrome-headless-shell/*/*/chrome-headless-shell | tail -1)
"$CHROME" --screenshot=assets/share.png --window-size=1200,630 assets/share.svg
```

Regardez l'image avant de l'ajouter. Son adresse change avec son contenu : les réseaux sociaux prennent donc la nouvelle. Si le texte de l'image change, changez aussi `og:image:alt` dans `layouts/baseof.html`.

## Changer la version de Hugo

Dependabot ne suit pas Hugo. Changez sa version à la main :

1. Ouvrez les [publications de Hugo](https://github.com/gohugoio/hugo/releases). Choisissez la plus récente, sauf « Pre-release ». Lisez ses notes.
2. Dans `hugo.version`, écrivez la version sans le `v` dans `HUGO_VERSION`.
3. Écrivez la somme dans `HUGO_SHA256`. Elle est dans le fichier `hugo_<version>_checksums.txt` de la publication. Prenez celle de l'archive `linux-amd64.tar.gz`, sans `extended`.
4. Installez cette version, voir « Obtenir Hugo ».
5. Lancez `python3 checks/check.py`, voir « Vérifier le site ». Puis regardez les pages avec `~/.local/bin/hugo server`.
6. Ouvrez une pull request. Si `checks` est vert, regardez l'aperçu, puis fusionnez.

## Licences

- Le code est sous licence GPL-3.0-or-later, voir `LICENSE`.
- Les textes et les dessins sont sous licence CC BY-SA 4.0, voir `LICENSE-CC-BY-SA-4.0.txt`.

Certains fichiers contiennent les deux. La licence dépend alors de la nature du contenu.
