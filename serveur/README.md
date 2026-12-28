# Installer le serveur

Ce guide met `www.nethserver.fr` sur un NethServer 8, avec le module [ns8-lemp](https://github.com/stephdl/ns8-lemp). Le serveur récupère la branche `production` toutes les 10 minutes.

Remplacez partout :

- `lemp1` par le nom de l'instance ;
- `<NOEUD>` par le numéro du nœud ;
- `<IP>` par l'adresse du nœud ;
- `<PORT>` par le port local de l'instance, et `traefik1` par le nom du Traefik du nœud, voir « Ouvrir au public » ;
- `<commit>` par un commit de la branche `production`.

Lancez les commandes en `root`. Chaque étape dit où :

- « leader » : le nœud principal du cluster ;
- « nœud » : le nœud de l'instance ;
- « poste » : votre machine.

## 1. Créer l'instance

Sur le leader :

```bash
add-module ghcr.io/stephdl/lemp:1.2.0 <NOEUD>
```

La réponse donne le nom de l'instance, par exemple `lemp1`.

Si le nom `www.nethserver.fr` a déjà une route sur ce nœud, la commande `configure-module` ci-dessous répond `domain_already_used_in_traefik`. Prenez un autre nœud, ou libérez d'abord le nom.

Si l'ancien site est sur ce nœud, mettez un nom provisoire à la place de `www.nethserver.fr` dans la commande `configure-module` de cette étape, puis suivez l'étape 5 après l'étape 4.

Toujours sur le leader. Les deux mots de passe de MariaDB sont tirés au hasard et ne sont jamais affichés. Le site n'utilise pas de base de données.

```bash
api-cli run module/lemp1/configure-module --data - <<FIN
{
  "host": "www.nethserver.fr",
  "lets_encrypt": false,
  "php_version": "8.4",
  "document_root": "public",
  "nginx_preset": "generic",
  "php_memory_limit": "512M",
  "php_upload_max_filesize": "100M",
  "php_max_execution_time": 600,
  "php_timezone": "UTC",
  "fpm_pm_max_children": 10,
  "phpmyadmin_enabled": false,
  "db_name": "app",
  "db_user": "app",
  "db_password": "Aa1-$(openssl rand -hex 24)",
  "admin_password": "Aa1-$(openssl rand -hex 24)",
  "user_domain": "",
  "mail_from": ""
}
FIN
```

La commande se termine sans erreur. Puis, sur le nœud :

```bash
runagent -m lemp1 podman ps --format '{{.Names}}'
```

La liste contient `mariadb-app`, `php-fpm-app`, `nginx-app` et `cron-app`.

## 2. Premier clonage

Sur le nœud. La commande efface d'abord `index.php` et `phpinfo.php`, les deux pages d'exemple du module.

```bash
runagent -m lemp1 podman exec --user www-data --workdir /app php-fpm-app sh -c 'rm -f index.php phpinfo.php && git clone -q --branch production --single-branch https://github.com/stephdl/nethserver.fr.git .'
runagent -m lemp1 podman exec --user www-data --workdir /app php-fpm-app cat public/version.txt
```

La seconde commande affiche un commit de `main`, celui qui est publié.

Si le clonage échoue et que le conteneur redémarre, les pages d'exemple reviennent. Relancez la même commande.

## 3. Fichier nginx

Sur le nœud :

```bash
runagent -m lemp1 curl -fsSL -o nginx/custom.d/50-nethserver-fr.conf https://raw.githubusercontent.com/stephdl/nethserver.fr/main/serveur/50-nethserver-fr.conf
runagent -m lemp1 podman exec nginx-app nginx -t
```

La réponse finit par `test is successful`. Sinon, effacez le fichier avec `runagent -m lemp1 rm nginx/custom.d/50-nethserver-fr.conf` et arrêtez-vous ici.

```bash
runagent -m lemp1 systemctl --user reload nginx-app.service
```

## 4. Mise à jour automatique

Sur le nœud. La première commande remplace le fichier `crontab` de l'instance. Celui du module ne contient que des commentaires.

```bash
runagent -m lemp1 curl -fsSL -o crontab https://raw.githubusercontent.com/stephdl/nethserver.fr/main/serveur/crontab
runagent -m lemp1 systemctl --user restart cron-app.service
runagent -m lemp1 podman exec cron-app cat /etc/cron.d/lemp
```

La dernière commande affiche la ligne qui commence par `*/10`.

## 5. Ancien site sur le même nœud

Cette étape sert seulement si un ancien site est sur le même nœud. Sinon, passez à l'étape 6.

Testez le nouveau site par son port local, sur le nœud. La réponse est un `200` :

```bash
runagent -m lemp1 sh -c 'curl -sI -H "Host: www.nethserver.fr" "http://127.0.0.1:$TCP_PORT/applications/"'
```

Avant l'échange des noms, les tests en https de l'étape 6 arrivent sur l'ancien site, car Traefik lui envoie toujours `www.nethserver.fr`.

Le DNS de `www.nethserver.fr` doit déjà pointer vers le nœud. Donnez un autre nom à l'ancien site. Puis donnez `www.nethserver.fr` à l'instance et activez Let's Encrypt, sur le leader :

```bash
api-cli run module/lemp1/get-configuration | jq '.host = "www.nethserver.fr" | .lets_encrypt = true' | api-cli run module/lemp1/configure-module --data -
```

## 6. Vérifier

### Pages et adresses

Sur votre poste. `-k` accepte le certificat auto-signé.

```bash
for p in / /applications/ /installer/ /communaute/ /mentions-legales/ /remplacer-google/ /souverainete-des-donnees/; do curl -k -s -o /dev/null --resolve www.nethserver.fr:443:<IP> -w "%{http_code} $p\n" "https://www.nethserver.fr$p"; done
```

Sept lignes, toutes en `200`.

```bash
for p in /absente /css/ /.git/config /index.php; do curl -k -s -o /dev/null --resolve www.nethserver.fr:443:<IP> -w "%{http_code} $p\n" "https://www.nethserver.fr$p"; done
curl -k -s --resolve www.nethserver.fr:443:<IP> https://www.nethserver.fr/.git/config | grep -c 'Page introuvable</h1>'
```

Quatre lignes, toutes en `404`. Puis `1` : c'est la page 404 du site, pas le contenu du dépôt.

```bash
curl -k -sI --resolve www.nethserver.fr:443:<IP> https://www.nethserver.fr/
```

La réponse contient `content-security-policy`, `x-content-type-options: nosniff`, `referrer-policy: same-origin` et `cache-control: no-cache`.

```bash
curl -k -s --resolve www.nethserver.fr:443:<IP> https://www.nethserver.fr/version.txt
curl -fsSL https://raw.githubusercontent.com/stephdl/nethserver.fr/production/public/version.txt
```

Les deux commits sont les mêmes.

### Autres noms

Sur le nœud. Traefik n'a de route que pour `www.nethserver.fr`, donc le test passe par le port local de l'instance.

```bash
runagent -m lemp1 sh -c 'curl -sI -H "Host: exemple.test" "http://127.0.0.1:$TCP_PORT/applications/?a=1"'
```

La réponse est un `301`, avec `Location: https://www.nethserver.fr/applications/?a=1`.

### Cron et redémarrage

Sur le nœud. Attendez 10 minutes après l'étape 4.

```bash
runagent -m lemp1 podman exec --user www-data --workdir /app cron-app sh -c 'date -u -r .git/FETCH_HEAD && git rev-parse HEAD FETCH_HEAD'
```

La commande affiche la date, en UTC, du dernier essai de récupération, puis deux commits. La mise à jour marche si la date a moins de 10 minutes et si les deux commits sont les mêmes. Une récupération ratée change aussi la date : la commande finit alors par une erreur. Puis redémarrez l'instance :

```bash
runagent -m lemp1 systemctl --user restart lemp.service mariadb-app.service php-fpm-app.service phpmyadmin-app.service nginx-app.service cron-app.service
```

Le site répond toujours. 10 minutes plus tard, relancez la commande avec `date` ci-dessus. La date a avancé et les deux commits sont les mêmes.

### Sauvegarde

Ajoutez l'instance à une sauvegarde planifiée dans l'interface, et lancez-la une fois. Puis, sur le nœud :

```bash
runagent -m lemp1 restic-wrapper snapshots
runagent -m lemp1 restic-wrapper ls latest | grep -E '^/(state/crontab|state/nginx/custom\.d/50-nethserver-fr\.conf|volumes/app/\.git/HEAD|volumes/app/public/version\.txt)$'
```

La seconde commande affiche quatre lignes : la crontab, le fichier nginx, et deux fichiers de `/app`.

## 7. Ouvrir au public

### Let's Encrypt

Après l'échange de l'étape 5, cette commande n'est pas nécessaire.

Quand le DNS de `www.nethserver.fr` pointe vers le nœud, sur le leader :

```bash
api-cli run module/lemp1/get-configuration | jq '.lets_encrypt = true' | api-cli run module/lemp1/configure-module --data -
```

Les mots de passe actuels sont gardés. Les services redémarrent. Si le certificat est refusé, l'action échoue : la route ne change pas. Corrigez le DNS et relancez la commande.

### Autres noms

Le module ne prend qu'un nom. `nethserver.fr`, `nethserver.eu` et `www.nethserver.eu` ont chacun une route Traefik vers le port local de l'instance, et nginx fait le `301`. Le DNS de chaque nom doit d'abord pointer vers le nœud.

Sur le nœud, pour avoir le port :

```bash
runagent -m lemp1 sh -c 'echo $TCP_PORT'
```

Sur le leader, pour avoir le nom du Traefik du nœud, par exemple `traefik1` :

```bash
redis-cli get node/<NOEUD>/default_instance/traefik
```

Toujours sur le leader :

```bash
for nom in nethserver.fr nethserver.eu www.nethserver.eu; do
api-cli run module/traefik1/set-route --data - <<FIN
{"instance": "$nom", "host": "$nom", "url": "http://127.0.0.1:<PORT>", "lets_encrypt": true, "lets_encrypt_check": true, "http2https": true, "user_created": true}
FIN
done
```

Sur votre poste, sans `-k`, pour vérifier aussi le certificat :

```bash
for nom in nethserver.fr nethserver.eu www.nethserver.eu; do curl -s -o /dev/null -w "%{http_code} %{redirect_url}\n" "https://$nom/applications/?a=1"; done
```

Trois lignes `301 https://www.nethserver.fr/applications/?a=1`.

## 8. Retour en arrière d'urgence

Le retour normal est le « Revert » d'une pull request, voir le [README](../README.md#publier-le-site). Utilisez cette étape seulement s'il faut agir tout de suite. Tout se passe sur le nœud.

### Arrêter les mises à jour

```bash
runagent -m lemp1 sed -i 's/^\*/#*/' crontab
runagent -m lemp1 systemctl --user restart cron-app.service
runagent -m lemp1 podman exec cron-app cat /etc/cron.d/lemp
```

La ligne du cron commence maintenant par `#*/10`. Elle reste ainsi après un redémarrage.

### Mettre un ancien commit en ligne

```bash
runagent -m lemp1 podman exec --user www-data --workdir /app php-fpm-app git log --oneline -n 10
```

Choisissez un commit. La commande suivante remplace les fichiers de `/app` par ceux de ce commit. Toute modification faite à la main dans ces fichiers est perdue.

```bash
runagent -m lemp1 podman exec --user www-data --workdir /app php-fpm-app git reset --hard <commit>
runagent -m lemp1 podman exec --user www-data --workdir /app php-fpm-app cat public/version.txt
```

La dernière commande affiche le commit de `main` de l'ancienne version.

### Revenir à la normale

D'abord, fusionnez la correction. Attendez que `production` ait le nouveau commit. Puis :

```bash
runagent -m lemp1 sed -i 's/^#\*/*/' crontab
runagent -m lemp1 systemctl --user restart cron-app.service
runagent -m lemp1 podman exec cron-app cat /etc/cron.d/lemp
```

La ligne commence de nouveau par `*/10`. 10 minutes plus tard, cette commande affiche le nouveau commit :

```bash
runagent -m lemp1 podman exec --user www-data --workdir /app php-fpm-app cat public/version.txt
```

## 9. Ensuite

Après une mise à jour du module, il n'y a rien à faire.

Après une restauration, l'instance peut avoir un nouveau nom. Utilisez-le dans les commandes. Le cron remet la version actuelle en 10 minutes. Si la sauvegarde date d'un retour en arrière, la ligne du cron est encore commentée. Avec Let's Encrypt activé, la restauration échoue si le DNS ne pointe pas vers le nœud.

Après une nouvelle installation ou une restauration, le port de l'instance peut changer. Les routes des autres noms visent alors l'ancien port. Relancez les commandes « Autres noms » de l'étape 7 avec le nouveau port.

Le fichier de vérification Google n'existe que sur le serveur, dans `/app/public`, pas dans le dépôt. Les mises à jour ne l'effacent pas, car git laisse les fichiers qu'il ne connaît pas. Après une nouvelle installation, remettez-le.

Si le site ne se met plus à jour, lisez les derniers messages du cron, sur le nœud :

```bash
journalctl _UID=$(id -u lemp1) CONTAINER_NAME=cron-app -n 20 --no-pager
```

- `index.lock` : une mise à jour a été coupée. Cette commande efface seulement le verrou de git : `runagent -m lemp1 podman exec --user www-data php-fpm-app rm /app/.git/index.lock`
- `dubious ownership` ou `Permission denied` : les fichiers ont changé de propriétaire. Sur le leader : `api-cli run module/lemp1/reset-permissions --data '{}'`
