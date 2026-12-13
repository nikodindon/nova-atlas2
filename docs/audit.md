# Nova-Atlas • audit de reprise du 13 décembre 2026

[Les 30 pointes et leurs modules](branches.md) · [Dépôt historique](https://github.com/nikodindon/Nova-Atlas)

## Méthode et divergence

260 commits accessibles. Comparaison des arbres, de leur ascendance, des changements par rapport aux bases communes, lecture des chemins critiques, des documents et des tests associés. Inventaire AST de 200 versions distinctes de fichiers Python de modules et de main.py. Audit statique ciblé, sans exécuter les anciens services, les essais de terrain ou leurs configurations privées. Les compteurs de fichiers ne préjugent pas du passage des tests.

**main** (59ef8db) rassemble collecte, site Flask, éditions 6/12/19 h, bilan à 23 h, brouillons sociaux, radio Edge TTS, FFmpeg et Icecast. Le site décrit comme statique dépend aussi de routes web. Dans main.py, lignes 248–253, le test modulo 30 et la fenêtre de deux minutes créent une rafale commune. Le dernier créneau est en mémoire. Les threads daemon ne garantissent pas la fin des écritures.

**dev** (9538f04, 218 commits) a absorbé les PR 2 à 26. 382 fichiers diffèrent de main. Son README distingue déjà la pile réelle des prototypes. PostgreSQL, SvelteKit, bancs de qualification et migration ne doivent pas être présumés en service. Les 25 branches intégrées ne représentent donc pas 25 versions concurrentes.

## Revue des chantiers intégrés

Chaque ligne désigne la branche feature/v2- correspondante, sauf la dernière.

|Chantier|Acquis et décision de reprise|
|---|---|
|foundation|Audit P0 et tests de caractérisation. Une reproduction de défaut ne prouve pas sa correction. Repartir avec des tests de comportement.|
|admin-security|Initialisation privée, sessions et CSRF. Étendre le contrôle d'accès à la lecture et aux photos.|
|ssrf-protection|Politique HTTP centralisée. Séparer les flux publics des adresses LAN explicitement configurées.|
|scheduler-fix|Créneaux civils et arrêt contrôlé. Remplacer le créneau de collecte par une échéance persistante par flux.|
|llm-lock|Exclusion entre processus. Un seul consommateur de rédaction par instance personnelle suffit.|
|article-integrity|Séparation dates, reprises et admission. Conserver titre et texte éditeur même en cas de JSON invalide.|
|radio-integrity|Contrôles de fichiers et transport. Découpler la lecture du fil de la génération.|
|xss-csp|Rendus durcis après le constat sur eval. Garder les contenus distants en texte et les scripts externes au HTML.|
|docker-foundation|Quatre services et état partagé. Simplifier en un service privé avec volume persistant.|
|litellm-gateway|Alias par tâche, délais et identité du cache dans llm_gateway.py. Préserver le choix explicite sans bascule payante.|
|postgresql-foundation|Schémas, migrations, import et export. SQLite WAL réduit l'exploitation pour une seule machine. Ne pas monter les données V1.|
|rss-atom-ingestion|FeedIngestor distingue téléchargement et état, temporise par hôte. Garder les validateurs HTTP et éviter les rafales.|
|source-manager|Édition des flux à chaud. Rendre visibles erreurs, activité et prochaine visite.|
|source-discovery|Suggestions séparées de l'activation. Reprendre le catalogue sans abonner automatiquement à tout.|
|editorial-events|Comparaison de couverture, entités, Jaccard et exceptions. Afficher les rapprochements comme indices, conserver les originaux.|
|news-images|Candidats, capture, droits et export séparés. Priorité au visuel publié par la source. Éviter la recherche générique qui peut illustrer le mauvais événement.|
|tts-lab|Corpus, profils et écoutes comparatives. Garder le réglage de voix, isoler les dépendances audio lourdes.|
|radio-studio|Archives et passerelle TTS. Conserver une écoute persistante pendant la navigation.|
|sveltekit-frontend|Client typé et tests navigateur mais deux surfaces web. Unifier lecture et commandes dans une interface responsive.|
|release-candidate|Qualification et procédures de livraison. Distinguer vérifications locales et résultats réels sur le réseau du propriétaire.|
|field-qualification|Mesures sur corpus et procédures opérateur. Mesurer aussi la latence et la profondeur de file.|
|llm-reliability|Budgets, cache et reprises. Borner le débit et les tentatives, rendre les refus visibles.|
|editorial-qualification|Jeux de modèles et exemples synthétiques. Ne pas assimiler conformité JSON et exactitude.|
|editorial-integrity|Préservation du texte et refus numériques avant cache. Conserver les preuves d'origine et identifier le modèle.|
|fix/chromium-image-readiness|La PR 26 corrige une course de test. Vérifier le décodage de l'image, pas seulement la présence de la balise.|

## Les trois branches hors dev et main

- **feature/openrouter-integration** (378c7f7). Six fichiers, fournisseur et scénarios de repli. Le README de dev signale une ancienne exposition de clé OpenRouter. Vérifier sa révocation côté fournisseur si elle est encore active. Aucun secret repris. Préférer un alias LiteLLM explicite.
- **feature/editorial-v21-correlation** (5ca8d59). Six commits, seize fichiers, prompts 2.1/2.2, corrélation des reçus et essais partagés sous contrôle. Point fort pour isoler un changement de prompt sur le même corpus. Une catégorie trompeuse ne doit pas devenir une information de l'article.
- **fix/editorial-gemma-preparation** (b762740). 34 commits, 72 chemins. C'est aussi une branche produit. Extraction ciblée, anglais facultatif, sélection radio, Commons avec approbation automatique conditionnelle, vignettes natives, rotation des titres, alternance d'éditeurs, filtres cumulés, musique par genre et lecteur persistant. Dans modules/core/scheduler.py, lignes 60–66, les passages à +5/10/15/20 vident une file avec collecte désactivée. Ils ne remplacent pas les visites RSS. Ne pas confondre arrivée d'une nouvelle source et fin de rédaction.

## Priorités opérationnelles

1. Préserver les données et le contrôle de sortie réseau. Installation séparée, aucune reprise de jetons ou de fichiers d'état anciens.
2. Afficher immédiatement la dépêche. Une panne de LLM doit laisser fonctionner lecture, collecte et images. Limiter le retard et éviter de consacrer la journée au stock de la veille.
3. Vérifier séparément fraîcheur, fidélité des chiffres, origine des images et écoute. Le catalogue de dev comporte 120 associations dans 22 rubriques pour 116 URL distinctes. Les doublons concernent France 24 économie, Futura, Figaro international et Courrier société. Une seule rubrique est retenue par URL, modifiable. La disponibilité actuelle de chaque éditeur reste à mesurer.
4. Garder l'ancien service radio disponible si la diffusion permanente est indispensable. Comparer les deux installations en parallèle avant remplacement.
