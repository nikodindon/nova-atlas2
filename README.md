<div align="center">

# Nova Atlas 2

**Le journal privé qui suit l’actualité à ton rythme.**

[Installation](#installation) · [Moteurs IA](#moteurs-ia) · [Administration](#administration) · [Radio](#radio) · [Feuille de route](#feuille-de-route) · [Audit historique](docs/audit.md)

![Python](https://img.shields.io/badge/Python-3.12-183642) ![SQLite](https://img.shields.io/badge/SQLite-WAL-183642) ![Déploiement](https://img.shields.io/badge/Usage-personnel-c24420)

</div>

![La Une de Nova Atlas avec des titres de démonstration](docs/atlas.webp)

*Capture Chromium avec dépêches fictives. Le motif Atlas occupe la place de la photo pendant son chargement ou si l’éditeur ne fournit aucun visuel exploitable.* [Vue mobile](docs/atlas-mobile.webp)

Nova Atlas rassemble des flux RSS et Atom dans un journal francophone auto-hébergé. La dépêche est lisible dès son arrivée. Les synthèses, photos et bulletins avancent séparément. Chaque article conserve son titre d'origine, son extrait, sa source et son lien.

**Version 2.0 candidate** · Le serveur Python et les parcours principaux ont été testés hors ligne. Les intégrations sur le réseau du propriétaire restent à qualifier. [État précis de la recette](docs/recette.md)

## Installation

### Docker Compose

Depuis le serveur Linux équipé de Docker et du module Compose, dans un nouveau répertoire de travail.

```bash
git clone https://github.com/nikodindon/nova-atlas2.git
cd nova-atlas2
docker compose up -d --build
docker compose logs journal
```

Ouvre [le journal privé](http://127.0.0.1:8787). Le mot de passe aléatoire figure dans les logs au **premier démarrage**. Change-le dans **Réglages → Accès**. Pour éviter son affichage, fournis plutôt `ATLAS_PASSWORD` avant la première initialisation, avec 12 caractères minimum. Une modification ultérieure de cette variable ne réinitialise pas le compte.

Sur un serveur distant, ouvre un tunnel sur le PC de lecture puis utilise la même adresse locale dans ton navigateur.

```bash
ssh -N -L 8787:127.0.0.1:8787 niko@ADRESSE_DU_SERVEUR
```

### Python 3.12 en direct

```bash
git clone https://github.com/nikodindon/nova-atlas2.git
cd nova-atlas2
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Le processus doit rester actif pour la relève. Lancer une seule instance par base. Ne pas utiliser le rechargement Flask. Pour un fonctionnement permanent, le service Compose redémarre automatiquement.

## Les premières minutes

1. **Réglages → Sources** propose 116 adresses issues de Nova-Atlas. Douze sont activées progressivement au premier démarrage. Recherche une rubrique ou un domaine, modifie le nom, ajoute ton propre flux ou suspends les éditeurs inutiles. Les URL historiques peuvent avoir changé.
2. **En direct** classe les publications par date. **À la une** privilégie les événements importants des douze dernières heures. La recherche, les rubriques cumulables et les favoris fonctionnent aussi sans modèle. Le haut du fil se rafraîchit toutes les 20 secondes sauf pendant la lecture d'une fiche.
3. **Réglages → Intelligence artificielle** permet de choisir puis d'enregistrer un seul moteur. Teste ensuite le moteur enregistré. Sans intervention, les dépêches restent dans leur langue d’origine.
4. **Réglages → Publication** règle le rythme, les alertes, les photos, le fuseau, les heures des éditions et la radio. Les changements s'appliquent aux traitements suivants.

## Moteurs IA

|Choix|Configuration|Usage|
|---|---|---|
|Sans IA|Valeur initiale|Lecture immédiate des flux, mots prioritaires, images, éditions|
|Serveur local|llama-server sur `http://127.0.0.1:8080/v1` ou Ollama sur `http://127.0.0.1:11434/v1`|Saisir le nom ou l'alias réellement servi|
|LiteLLM|Par exemple `http://192.168.1.50:4000/v1`|Alias du proxy et clé éventuelle, selon ta configuration|
|OpenAI|Sélectionner un modèle disponible sur ton forfait et se connecter avec ChatGPT|OAuth avec PKCE et flux Responses, sans saisir de clé OpenAI|

Dans Docker, `127.0.0.1` pointe sur le conteneur. Utilise `http://host.docker.internal:8080/v1` si le modèle écoute sur une interface accessible depuis le pont Docker, ou l'adresse privée du serveur. Le service compatible OpenAI doit exposer `/chat/completions` sous la base saisie. Préférer un réseau de confiance ou HTTPS.

### Connexion ChatGPT

Ouvre le site via **http://127.0.0.1:8787**, y compris via tunnel SSH. Enregistre le modèle et le fournisseur, puis ouvre la section OpenAI et clique sur **Se connecter avec ChatGPT**. Autorise l'utilisation du forfait dans le navigateur. Au retour, vérifie le témoin de connexion et teste le moteur. Le modèle proposé est modifiable. Sa disponibilité dépend du compte.

Le journal utilise [l'enregistrement OAuth public](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) et [l'API Responses](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference). Les jetons restent côté serveur. Déconnecter supprime les jetons actifs locaux et conserve l'identifiant de l'installation et du compte pour la reconnexion. La connexion initiale exige le retour HTTP en boucle locale. Il n'y a aucune bascule automatique vers un autre fournisseur.

### Ajuster la charge

|Profil|Appels automatiques / h|Occupation cible|Délai réseau|
|---|---:|---:|---:|
|Petit GPU, point de départ pour GTX 1050 ou 1650 Super|8|50 %|300 s|
|Par défaut après activation|12|65 %|180 s|
|Serveur rapide|90|85 %|90 s|

Ces valeurs sont des réglages de départ, pas des benchmarks. Le bouton de test déclenche une requête manuelle hors budget. Le rédacteur ne traite qu'un article à la fois. Il espace ses départs selon le plus grand de deux délais, 3 600 secondes divisées par le quota horaire, ou la durée du dernier appel divisée par le taux d'occupation. À 50 %, une génération de 90 secondes impose au moins 90 secondes de repos. Les échecs comptent aussi dans le plafond glissant.

Chaque flux possède sa propre échéance, avec cinq minutes par défaut. La relève est séquentielle, avec deux secondes de repos entre deux sources et des requêtes conditionnelles. L'adaptation facultative estime la capacité sur les dix derniers appels du modèle. Si la file dépasse une heure de travail, les visites s'espacent progressivement jusqu'à trois fois l'intervalle de base. Un flux en erreur attend jusqu'à deux heures. Le délai réel dépend aussi du nombre de sources et du réseau. Les articles de plus de 24 h quittent la file IA, tout en restant consultables.

## Administration

![Panneau d’administration sur données de test](docs/admin.webp)

|Écran|Commandes disponibles|
|---|---|
|Vue générale|Volume, photos, flux en erreur, file, taux de réussite, latence, journal des actions, relève et édition à la demande|
|Sources|Recherche, ajout, modification, suppression, suspension, prochaine visite, cumul et erreur de chaque flux|
|Intelligence artificielle|Fournisseur, alias, clés, OAuth, profils de charge et test de connexion|
|Publication|Pause RSS, cadence adaptative, conservation, mots prioritaires, seuil flash, images, horaires et radio|
|Articles|Sur les 100 dernières entrées, mettre en avant, déclasser, relancer ou masquer|
|Accès|Rotation du mot de passe et invalidation des sessions|

**Illustrations.** Les flashs sont prioritaires. Nova Atlas essaie le média fourni par le flux, puis les métadonnées Open Graph, Twitter et la première image de l'article. Il contrôle la taille, décode le fichier et conserve une copie WebP locale. Aucune validation manuelle. Une photo absente, bloquée ou trop petite laisse le texte disponible. Les éditeurs peuvent fournir un visuel générique. La désactivation arrête les futures recherches.

**Éditions.** À 6 h, 12 h, 19 h et 23 h par défaut, le journal fige jusqu'à dix sujets avec priorité à la diversité des sources. Le dernier créneau couvre 24 h. Les autres couvrent 12 h. Après redémarrage, seul le dernier créneau atteint de la journée est rattrapé. Une édition déjà figée conserve son contenu, même si un article est masqué ensuite.

**Traçabilité.** Les synthèses portent le nom du moteur. Le modèle reçoit le titre et l'extrait du flux. Les réponses mal formées et les nouveaux chiffres sont refusés avec trois essais automatiques maximum. Ce contrôle ne garantit pas l'exactitude. Les titres rapprochés sur une fiche partagent des mots et ne constituent pas une confirmation indépendante.

## Radio

- **Lecture personnelle** — le lecteur suit la navigation et lit cinq titres et leurs textes, un article ou une édition. La disponibilité des voix et leur caractère local dépendent du navigateur.
- **Écoute Icecast** — renseigne l'adresse de lecture du flux dans Publication. Elle doit être accessible au navigateur et ne doit contenir aucun secret.
- **Antenne autonome facultative** — utilise un serveur Icecast existant. FFmpeg et eSpeak NG sont inclus dans le Dockerfile. En installation native, installe `ffmpeg` et `espeak-ng`. Place les morceaux dans `music/` ou indique leur dossier avec `MUSIC_DIR` sous Compose. Fournis `ATLAS_ICECAST` au service sous la forme `icecast://source:MOT_DE_PASSE_ENCODE@HOTE:8000/atlas.mp3` dans un fichier `.env` privé (mode 600). En mode natif, exporte les variables et utilise `ATLAS_MUSIC` pour le répertoire. Recrée le service après modification, puis active l'antenne dans Publication.

L'encodeur conserve une connexion MP3 à 128 kbit/s. Le journal en français utilise jusqu'à cinq sources par défaut, avec un intervalle minimum de vingt minutes après la dernière lecture. Il attend la fin de la piste en cours, plafonnée à quinze minutes. Sans musique, l'antenne envoie du silence entre deux bulletins. La voix eSpeak est synthétique. Le secret de diffusion est visible aux utilisateurs autorisés à inspecter la commande FFmpeg et les variables du conteneur.

## Exploitation et confidentialité

Le service écoute en boucle locale sur l'hôte. Conserver cette configuration pour un usage privé. Les flux publics ne peuvent pas pointer vers le LAN. Seules les adresses de modèles choisies par le propriétaire peuvent cibler son réseau interne pour la rédaction. Les articles, clés et jetons sont stockés sur disque dans SQLite, sans chiffrement applicatif. Protéger le volume, les journaux et les sauvegardes. Les fichiers d'état historiques ne sont jamais importés.

La rétention par défaut est de 30 jours hors favoris et de 7 jours pour les journaux techniques. Sur installation native, arrêter le processus et copier le répertoire `state/` entier. Sous Compose, utiliser une archive privée du volume arrêté.

```bash
umask 077
docker compose stop journal
docker compose run --rm -T --no-deps journal tar -C /data -czf - . > atlas-backup.tar.gz
docker compose start journal
```

Pour restaurer, utiliser un volume **neuf** sous un autre nom de projet et arrêter au préalable l'ancienne instance. Ne jamais faire tourner deux copies avec les mêmes jetons.

```bash
docker compose -p atlas-restaure build
docker compose -p atlas-restaure run --rm -T --no-deps journal tar -C /data -xzf - < atlas-backup.tar.gz
docker compose -p atlas-restaure up -d
```

## Feuille de route

|Lot|État|Critère|
|---|---|---|
|01 · Patrimoine|Réalisé|[Audit](docs/audit.md), [30 branches](docs/branches.md), catalogue dédoublonné|
|02 · Collecte|Réalisé|RSS et Atom, échéances indépendantes, reprises, SQLite WAL, images automatiques|
|03 · Rédaction|Intégré et simulé|Local, LiteLLM, ChatGPT, contrôle des sorties, limitation adaptative|
|04 · Lecture|Réalisé|Une, direct, recherche, favoris, éditions, thèmes, lecture vocale et lecteur Icecast|
|05 · Administration|Réalisé|Six panneaux privés et commandes à chaud|
|06 · Distribution|Candidate|Tests locaux, navigateur, guide, conteneur et antenne optionnelle|
|07 · Qualification réelle|Ouvert|Construction Docker, sources publiques, forfait personnel, réseau privé et endurance radio sur 24 h|
|08 · Évolutions|Proposé|Regroupement multilingue des événements, voix neuronales locales, comparaison de prompts, synthèse narrative quotidienne et import contrôlé des archives V1|

Le studio de comparaison TTS, la production de posts sociaux, la découverte automatique de flux et le catalogue musical par genre de certaines branches historiques ne sont pas repris dans cette version. Les éditions actuelles sont des sélections archivées. L'ancien dépôt et ses données restent indépendants.
