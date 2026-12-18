# CloudOps NOC · Supervision Cloud avec Zabbix

**Deux sites simulés sur un PC Ubuntu, sept machines virtuelles et un tableau de bord centralisé.** Le laboratoire permet de suivre les services Nginx et MySQL, de réparer une panne web et de vérifier la continuité de la supervision lors d’une coupure réseau ou d’un changement de moteur actif.

[Architecture](#architecture) · [Installation](#installation) · [Scénarios](#scénarios) · [Guide PDF](docs/Scenarios-Zabbix.pdf) · [Dépannage](#dépannage)

![Architecture des deux sites, des agents, du cluster HA et du proxy](docs/images/architecture.png)

## Architecture

Les flèches vers le cluster représentent le sens des **mesures**. Pour un agent passif, le moteur actif ou le proxy ouvre la connexion et l’agent répond. Les deux sites sont des réseaux internes VirtualBox sur un même ordinateur.

| VM | Adresse interne | RAM | Responsabilité |
|---|---|---:|---|
| `portal` | 10.77.10.10 | 2,5 Gio | Nginx HTTPS, PHP-FPM, interface et API Zabbix, PostgreSQL 16 |
| `zbx1` | 10.77.10.11 | 1,5 Gio | Premier moteur Zabbix 7.0 LTS |
| `zbx2` | 10.77.10.12 | 1,5 Gio | Second moteur du même cluster |
| `web` | 10.77.10.20 | 1 Gio | Page Nginx, Agent 2, mesure CPU et relance autorisée |
| `mysql1` | 10.77.10.30 | 2 Gio | Service MySQL supervisé par Agent 2 |
| `relay` | 10.77.10.40 et 10.77.20.10 | 1 Gio | Proxy actif, stockage temporaire SQLite |
| `remote` | 10.77.20.20 | 1 Gio | Page Nginx du site B et Agent 2 |
| `extra` | 10.77.10.50 | 1 Gio | VM facultative pour tester l’auto-enregistrement |

### Comment circulent les données ?

- **Site A.** Le moteur actif interroge les agents de `web` et `mysql1`. Il vérifie aussi le service HTTP, évalue les déclencheurs et écrit les résultats dans PostgreSQL.
- **Site B.** Le proxy `relay` interroge `remote`, puis transmet les résultats au moteur actif. Si la liaison tombe, SQLite conserve les données pendant 24 heures au maximum, selon l’espace disponible. Les alertes centrales dépendant de ces mesures peuvent arriver en retard.
- **Portail.** Le frontend utilise la base partagée pour identifier le moteur actif. L’administrateur consulte les graphiques, les incidents et les actions depuis son navigateur.
- **Haute disponibilité.** Un moteur traite les mesures pendant que le second reste en attente. Les rôles peuvent s’inverser. La disponibilité du portail, de PostgreSQL et du PC hôte reste nécessaire au fonctionnement global.

| Flux | Port TCP | Usage |
|---|---|---|
| Navigateur → portail | 8443 → 443 | HTTPS avec certificat local autosigné |
| Navigateur → web | 8088 → 80 | Page de test HTTP |
| Moteur ou proxy → Agent 2 | 10050 | Contrôles passifs avec TLS/PSK |
| Proxy ou agent actif → moteur | 10051 | Envoi des mesures avec TLS/PSK |
| Moteurs → PostgreSQL | 5432 | Base partagée, TLS requis |
| PC → VM | Ports NAT → 22 | Administration SSH par Vagrant et Ansible |

## Installation

Sur **Ubuntu 24.04 x86-64**, prévoir la virtualisation matérielle activée, 10,5 Gio de RAM alloués aux VM principales, 1 Gio en option et environ 35 Go libres sur disque. Les VM démarrent sans fenêtre. La première installation demande Internet pour la box `bento/ubuntu-24.04` et les paquets.

### Premier déploiement

Depuis un terminal utilisateur, cloner le dépôt ou ouvrir le dossier déjà extrait.

```bash
git clone https://github.com/medaminesalhi/cloudops-zabbix.git
cd cloudops-zabbix
chmod +x lab scripts/prerequisites.sh
```

Si des dépendances manquent, lancer `./scripts/prerequisites.sh`. Ce script installe les outils hôte avec APT et ajoute le dépôt HashiCorp si Vagrant manque. Exécuter ensuite les commandes suivantes depuis la racine du projet.

```bash
./lab check
./lab up
```

Vagrant crée les VM et leurs réseaux. Le lanceur génère les secrets et la configuration SSH. Ansible installe les services et configure leurs échanges. Le client Python appelle ensuite l’API HTTPS pour créer les hôtes, les modèles associés, les déclencheurs, les actions, le dashboard et le SLA.

### Laboratoire déjà déployé

Après une réorganisation des fichiers dans le même dossier, vérifier directement les VM existantes.

```bash
vagrant status
./lab status
./lab verify
```

Le contrôle attend un moteur actif (3), un secours (0) et des valeurs récentes pour les trois hôtes. Une première collecte peut prendre plusieurs minutes.

| Accès | Où regarder |
|---|---|
| [Portail Zabbix](https://localhost:8443) | Dashboards → CloudOps NOC |
| [Page de démonstration](http://127.0.0.1:8088) | Disponibilité réelle de Nginx |
| Monitoring → Latest data | Dernière mesure, historique et graphiques |
| Monitoring → Problems → Recent problems | Incidents ouverts et récemment résolus |
| Reports → Action log | Tentatives de notification et de réparation |
| Services → SLA report | Disponibilité du service CloudOps Web |

Afficher le mot de passe généré avec `./lab access` hors enregistrement vidéo. Comparer l’empreinte du certificat avec celle du navigateur avant d’accepter l’exception locale.

```bash
openssl x509 -in .state/lab.crt -noout -fingerprint -sha256
```

## Organisation du dépôt

| Emplacement | Contenu |
|---|---|
| [Vagrantfile](Vagrantfile) et [machines.json](machines.json) | Définition des VM, interfaces, ports et ressources |
| [lab](lab) et [ansible.cfg](ansible.cfg) | Commandes du laboratoire et paramètres SSH |
| [ansible/](ansible/) | Inventaire, playbooks principal et facultatif, tâches par composant |
| [ansible/templates/](ansible/templates/) et [ansible/files/](ansible/files/) | Modèle de configuration Agent 2 et script de mesure CPU |
| [scripts/](scripts/) | Installation des dépendances et client API Python |
| [docs/](docs/) | Schémas, [guide de tests](docs/Scenarios-Zabbix.pdf) et [source LaTeX](docs/Scenarios-Zabbix.tex) |

Les dossiers locaux `.state/` et `.vagrant/` contiennent les identifiants, les clés et les références aux VM existantes. Les conserver sur le PC et les exclure de Git. Les trois agents passifs partagent une PSK dans ce laboratoire. Le proxy et l’enregistrement actif utilisent chacun une clé distincte.

## Scénarios

Lancer les commandes depuis la racine du projet sur le PC Ubuntu. Tester un incident à la fois. Avant le suivant, attendre la résolution et la reprise des mesures. Le [guide imprimable](docs/Scenarios-Zabbix.pdf) contient les commandes détaillées, les preuves à filmer et la grille de résultats.

### 1. Relance automatique de Nginx

![Arrêt, deux contrôles négatifs, tentative de relance et vérification HTTP](docs/images/nginx.png)

Dans un premier terminal, suivre la page toutes les secondes.

```bash
while true; do
  date +%T
  curl -s --max-time 2 -o /dev/null -w '%{http_code}\\n' http://127.0.0.1:8088/
  sleep 1
done
```

Dans un second terminal, arrêter Nginx. Laisser le moteur agir avant de consulter le journal.

```bash
vagrant ssh web -c 'sudo systemctl stop nginx'
```

Après deux contrôles HTTP négatifs, l’action appelle un script autorisé sur `web`. Ce script vérifie la configuration de Nginx avant le démarrage et limite les tentatives à une par minute.

```bash
vagrant ssh web -c 'sudo journalctl -t cloudops -n 15 --no-pager'
vagrant ssh web -c 'systemctl is-active nginx'
```

**Preuve attendue** — code 200, interruption, puis retour du 200 et journal de la réparation. Arrêter la boucle avec Ctrl+C. Si la relance échoue, relever les erreurs avec `sudo nginx -t` dans la VM puis effectuer la reprise manuelle avec `vagrant ssh web -c 'sudo systemctl start nginx'`.

### 2. Dépassement du seuil CPU

```bash
vagrant ssh web -c 'stress-ng --cpu 1 --timeout 65s'
```

Dans Latest data, ouvrir le graphique de `lab.cpu` sur `web`. Le déclencheur exige que le minimum des mesures sur 15 secondes dépasse 80 %. Comparer la courbe aux heures d’ouverture et de résolution de l’incident. La charge s’arrête au bout de 65 secondes.

### 3. Panne MySQL

```bash
vagrant ssh mysql1 -c 'sudo mysql -e "SELECT 1;"'
vagrant ssh mysql1 -c 'sudo systemctl stop mysql'
```

Attendre deux valeurs nulles de `lab.mysql`. Vérifier que `lab.clock` évolue encore sur le même hôte. La VM reste joignable pendant la panne du service. Relancer MySQL manuellement.

```bash
vagrant ssh mysql1 -c 'sudo systemctl start mysql'
vagrant ssh mysql1 -c 'sudo mysql -e "SELECT 1;"'
```

La mesure `lab.mysql` revient à 1. La requête SQL confirme que le serveur traite une requête locale.

### 4. Coupure entre les deux sites

```bash
vagrant ssh relay -c 'sudo /usr/local/sbin/lab-cut'
```

Le script de [proxy.yml](ansible/proxy.yml) programme la reprise après 120 secondes et bloque les sorties TCP 10051 vers le site A. Comparer les horodatages de `lab.clock` pour `remote` et `web`.

```mermaid
sequenceDiagram
    participant B as Agent distant
    participant P as Proxy relay
    participant Z as Moteur actif
    P->>B: Contrôle local
    B-->>P: Mesure horodatée
    P->>Z: Transmission
    Note over P,Z: Coupure de 120 secondes
    loop Pendant la coupure
        P->>B: Contrôle local
        B-->>P: Mesure horodatée
        P->>P: Stockage dans SQLite
    end
    P->>Z: Envoi des mesures accumulées
```

**Preuve attendue** — après reconnexion, l’historique de `remote` contient des mesures prises pendant la coupure. Pour lever la règle immédiatement, exécuter `vagrant ssh relay -c 'sudo /usr/local/sbin/lab-cut reset'`.

### 5. Basculement du moteur actif

```bash
vagrant ssh zbx1 -c 'sudo zabbix_server -R ha_status'
```

Lire la colonne Status. L’exemple suppose que **zbx1 est actif**. Inverser les deux noms si zbx2 est actif. Maintenir la VM portal en marche.

```bash
vagrant ssh zbx1 -c 'sudo systemctl stop zabbix-server'
vagrant ssh zbx2 -c 'sudo zabbix_server -R ha_status'
```

Répéter le contrôle jusqu’à voir le second moteur actif. Vérifier l’arrivée d’une mesure plus récente que le basculement, puis réintégrer le premier moteur.

```bash
vagrant ssh zbx1 -c 'sudo systemctl start zabbix-server'
./lab verify
```

### 6. Auto-enregistrement d’une VM

```bash
./lab extra
```

Vagrant crée `extra`. Ansible installe un agent actif dont les métadonnées contiennent `cloudops-enroll`. L’action Zabbix ajoute l’hôte au groupe CloudOps et lui associe le modèle Linux by Zabbix agent active. Dans Data collection → Hosts, vérifier le modèle puis rechercher une valeur récente de `agent.ping` égale à 1.

## Mesures et bilan

Pour chaque essai, noter les heures dans un même fuseau. Calculer le délai de détection entre la panne et l’alerte, puis le délai de rétablissement entre la panne et le premier contrôle réussi. Les moyennes demandent plusieurs essais comparables.

Le SLA mensuel vise **99,9 %** pour CloudOps Web. Le service suit les incidents portant le tag `endpoint=web`. Le rapport dépend des événements effectivement enregistrés et de la fenêtre observée.

## Exploitation

| Commande | Effet |
|---|---|
| `./lab status` | Affiche les VM et les rôles HA |
| `./lab verify` | Vérifie les deux rôles et les mesures récentes |
| `./lab verify extra` | Vérifie la collecte de l’agent supplémentaire et les rôles HA |
| `./lab nginx` et `./lab cpu` | Déclenchent les tests web et CPU |
| `./lab db` | Arrête MySQL avec redémarrage programmé après 90 secondes |
| `./lab cut` | Simule la coupure du proxy pendant 120 secondes |
| `./lab failover zbx1` | Arrête le moteur indiqué pendant 120 secondes après identification du nœud actif |
| `./lab restore` | Rétablit le lien du proxy, les moteurs, MySQL et Nginx |
| `./lab halt` | Arrête les VM en conservant leurs disques |

## Dépannage

**Erreur API pendant la création d’un hôte.** Le client attend jusqu’à 180 secondes par requête. Si PostgreSQL signale une contrainte d’unicité, relever l’erreur et vérifier les opérations en cours avant toute nouvelle tentative. Une fois la cause traitée, reprendre la configuration depuis le PC.

```bash
python3 scripts/api.py setup
./lab verify
```

**Mesures absentes.** Examiner les journaux du composant concerné. Remplacer `zbx1` par le moteur actif si nécessaire.

```bash
vagrant ssh portal -c 'sudo systemctl is-active postgresql@16-main php8.3-fpm nginx'
vagrant ssh zbx1 -c 'sudo tail -40 /var/log/zabbix/zabbix_server.log'
vagrant ssh relay -c 'sudo tail -40 /var/log/zabbix/zabbix_proxy.log'
vagrant ssh remote -c 'sudo tail -40 /var/log/zabbix/zabbix_agent2.log'
vagrant ssh zbx1 -c 'sudo journalctl -t cloudops-alert -n 15 --no-pager'
```

Les notifications du laboratoire sont locales. Le moteur actif les écrit dans le journal système sous le nom `cloudops-alert`.

**Validation des fichiers avant un déploiement**

```bash
vagrant validate
ansible-inventory --graph
ansible-playbook ansible/site.yml --syntax-check
ansible-playbook ansible/extra.yml --syntax-check
```
