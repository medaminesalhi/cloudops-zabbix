# CloudOps NOC · Supervision centralisée avec Zabbix 7.0 LTS

Laboratoire Ubuntu pour un projet universitaire. Vagrant crée des machines VirtualBox et Ansible déploie les paquets natifs, les services et la configuration Zabbix par API. Les deux sites sont simulés sur un seul PC. Aucune clé de fournisseur cloud ni aucun compte SMTP requis.

## Démarrage

Ubuntu 24.04 x86-64, virtualisation AMD-V ou VT-x activée, VirtualBox et Vagrant 2.4 compatibles entre eux, Ansible Core 2.16 ou ultérieur, accès Internet. Prévoir environ 11 Gio pour les VM, 1 Gio supplémentaire pour la démo et au moins 35 Go de disque libre par précaution. Fermer les autres laboratoires si nécessaire. Utiliser un répertoire Linux personnel, sans espace. Ne pas exécuter Vagrant en root.

Depuis le répertoire du ZIP extrait, dans CloudOps-Zabbix, lancer les commandes suivantes.

    chmod +x lab prerequisites.sh
    ./prerequisites.sh
    ./lab check
    ./lab up

Si les dépendances sont déjà installées, passer directement à la vérification. Le script facultatif prerequisites.sh utilise sudo pour APT et ajoute le dépôt HashiCorp si Vagrant manque. Si le pilote VirtualBox manque après installation, redémarrer et vérifier la signature DKMS avec Secure Boot. Ne pas désactiver les protections de la machine pour ce laboratoire.

Le premier lancement télécharge la box bento/ubuntu-24.04 et les paquets Ubuntu et Zabbix. Le lancement suivant réutilise les machines. Le script peut redémarrer les services à la reconfiguration, utiliser ./lab verify pour un contrôle sans redéploiement.

- Portail [https://localhost:8443](https://localhost:8443) avec certificat autosigné. Vérifier son empreinte avec la commande ci-dessous avant d'accepter l'exception locale.
- Page web [http://127.0.0.1:8088](http://127.0.0.1:8088).
- Identifiant Admin. Afficher le mot de passe généré avec ./lab access. Cacher la sortie lors de la vidéo.
- Dans Dashboards, ouvrir CloudOps NOC. Puis consulter Monitoring → Latest data, Problems et Services → SLA report.
- Les intitulés changent selon la langue de l'interface. La réception initiale prend parfois quelques minutes.

    openssl x509 -in .state/lab.crt -noout -fingerprint -sha256

## Topologie

| VM | IP interne | Fonction |
|---|---|---|
| portal | 10.77.10.10 | PostgreSQL 16, Nginx HTTPS et PHP-FPM |
| zbx1 | 10.77.10.11 | Nœud HA |
| zbx2 | 10.77.10.12 | Nœud HA |
| web | 10.77.10.20 | Nginx, agent passif, remédiation |
| mysql1 | 10.77.10.30 | MySQL, agent passif |
| relay | 10.77.10.40 et 10.77.20.10 | Proxy actif SQLite, rétention hors ligne 24 h |
| remote | 10.77.20.20 | Nginx distant, agent passif |
| extra | 10.77.10.50 | Agent actif optionnel pour auto-enregistrement |

Les réseaux internes VirtualBox sont séparés. Les VM disposent aussi d'un adaptateur NAT pour les téléchargements et SSH Vagrant. Les ports publiés pour le navigateur sont limités à la boucle locale. Les moteurs lisent la même base via TLS. Ils interrogent web et mysql1 sur TCP 10050 avec PSK. Le proxy interroge remote et envoie les données au moteur actif sur TCP 10051 avec sa propre PSK. Le frontend identifie le nœud actif via PostgreSQL. La VM extra utilise une PSK d'enregistrement distincte.

La haute disponibilité concerne uniquement le moteur Zabbix. Le portail, PostgreSQL, le proxy et le PC hôte restent des points uniques de défaillance. Ce laboratoire n'est pas une architecture de production. Les hôtes de base partagent une clé agent pour simplifier la démonstration. En production, prévoir des clés individuelles, une PKI, des sauvegardes et une base redondée.

## Démonstration de 8 à 10 minutes

Commencer après ./lab verify. Montrer le tableau de bord, la page web et la topologie. Espacer les incidents pour voir chaque retour à la normale. Les temps sont à mesurer sur votre PC.

| Commande depuis le PC | Ce qu'il faut filmer |
|---|---|
| ./lab cpu | Sur web, stress-ng occupe un seul vCPU 65 s. Observer lab.cpu et le seuil de 80 % pendant 15 s. |
| ./lab nginx | Rafraîchir la page 8088, afficher Problems puis Action log. Deux contrôles HTTP négatifs déclenchent une tentative. Relance uniquement si Nginx est arrêté, au plus une fois par minute. |
| ./lab db | MySQL s'arrête puis redémarre après 90 s. Le contrôle local vérifie si le serveur répond, sans lire de données métier. |
| ./lab cut | Le proxy bloque sa liaison TCP 10051 vers les moteurs pendant 120 s. Sur remote, suivre lab.clock puis regarder les horodatages récupérés après reconnexion. |
| ./lab status | Identifier le nœud actif avec ha_status. |
| ./lab failover zbx1 | Remplacer zbx1 par zbx2 si nécessaire. Arrêt contrôlé du service actif, nouveau contrôle ./lab status, retour de l'ancien nœud après 120 s. |
| ./lab extra | Créer la huitième VM. Filmer son apparition via les métadonnées et le template Linux actif. Prévoir une coupe au montage pendant le téléchargement. |
| ./lab restore | Annuler la coupure et remettre les services en marche. Attendre la stabilisation puis refaire ./lab verify. |
| ./lab halt | Arrêter les VM sans supprimer les données. |

Les actions automatiques sont limitées au service Nginx de web. Une panne de configuration ou une erreur HTTP avec Nginx encore actif demande une intervention. Le script de réparation ne modifie jamais les fichiers du site. Pour filmer les notifications ou la réparation, utiliser ces commandes.

    vagrant ssh zbx1 -c 'sudo journalctl -t cloudops-alert -n 15 --no-pager'
    vagrant ssh zbx2 -c 'sudo journalctl -t cloudops-alert -n 15 --no-pager'
    vagrant ssh web -c 'sudo journalctl -t cloudops -n 15 --no-pager'

Les notifications sont inscrites dans le journal du moteur actif, sans envoi externe. La coupure simule une perte de communication applicative. Les données arrivent en retard côté serveur. La conservation est limitée par le disque et le délai configuré. Les dépendances évitent certains incidents de service quand l'absence de données est déjà connue.

Le SLA mensuel de 99,9 % repose sur le service CloudOps Web et le tag endpoint=web. Il reflète les incidents HTTP détectés. Une courte vidéo ne permet pas de prouver une disponibilité mensuelle. Pour chaque test relever t0 (arrêt), t1 (alerte), t2 (retour HTTP). Temps de détection = t1 − t0. Temps de rétablissement depuis la panne = t2 − t0. Calculer les moyennes après plusieurs essais.

## Exploitation et dépannage

- Les fichiers .state et .vagrant contiennent des secrets et clés. Les garder privés, ne jamais les versionner ni les envoyer. Conserver le répertoire après déploiement.
- La première configuration remplace le mot de passe Admin initial. Les objets de l'API sont créés s'ils manquent. Le script ne réécrit pas systématiquement un objet existant modifié manuellement.
- Si le téléchargement ou APT échoue, vérifier DNS et Internet puis relancer ./lab up. Le dépôt est vérifié par SHA-256 dans common.yml. En cas de nouvelle version du paquet de dépôt, vérifier l'origine avant toute modification de l'empreinte.
- Si un port est occupé, identifier le service avec ss -ltnp. Libérer 8443 et 8088 avant de relancer. Les réseaux internes ne nécessitent pas de route manuelle sur le PC.
- Si la recette expire, attendre une minute puis relancer ./lab verify, ou ./lab verify extra pour la VM ajoutée. Contrôler la synchronisation horaire, les journaux, l'adresse du nœud actif et les statuts dans Administration → Proxies.
- L'installation de la box peut être adaptée avec LAB_BOX uniquement pour une autre box Ubuntu Server 24.04 amd64 compatible VirtualBox, avec l'utilisateur vagrant et les interfaces configurables.
- Pour réinitialiser intégralement le laboratoire, vérifier le dossier et la liste dans vagrant status. La commande vagrant destroy est destructive et demande confirmation. Elle supprime les données des VM. Ne l'utiliser qu'après sauvegarde.
- Un déploiement standard passe par ./lab up. Un simple vagrant up crée les VM sans configurer les applications.

Commandes utiles en cas d'erreur.

    vagrant status
    vagrant ssh portal -c 'sudo nginx -t && sudo systemctl status postgresql@16-main php8.3-fpm --no-pager'
    vagrant ssh zbx1 -c 'sudo tail -50 /var/log/zabbix/zabbix_server.log'
    vagrant ssh zbx2 -c 'sudo tail -50 /var/log/zabbix/zabbix_server.log'
    vagrant ssh relay -c 'sudo tail -50 /var/log/zabbix/zabbix_proxy.log'
    vagrant ssh remote -c 'sudo tail -50 /var/log/zabbix/zabbix_agent2.log'
    vagrant ssh web -c 'sudo systemctl status nginx zabbix-agent2 --no-pager'
    vagrant ssh mysql1 -c 'sudo systemctl status mysql zabbix-agent2 --no-pager'

## Contrôles effectués avant livraison

Les playbooks passent le contrôle syntaxique. Vagrant a validé la structure sans fournisseur. Les binaires officiels Zabbix 7.0.32 ont validé les configurations rendues pour le moteur, le proxy et les agents. Le script de configuration a été exécuté deux fois contre l'API PHP Zabbix 7.0.32 et PostgreSQL 17 temporaires sur boucle locale avec les paramètres de connexion adaptés au test. Création des objets et réexécution sans doublons contrôlées. L'environnement de préparation ne permettait ni l'exécution VirtualBox ni les sockets Unix des démons. Les scénarios réels et le déploiement Ubuntu complet restent à valider sur l'hôte. Le contrôle ./lab verify exige deux rôles HA récents et des mesures fraîches des trois hôtes.
# cloudops-zabbix
