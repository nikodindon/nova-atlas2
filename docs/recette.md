# Recette de la version candidate

## Vérifié le 13 décembre 2026

Python 3.12, base temporaire, serveur Waitress accessible sur le port local de test. Les treize tests couvrent les flux RSS et Atom, les doublons et ETag, gzip, les erreurs, le filtrage des réseaux privés, la collecte d'images et la lecture privée du WebP, les sessions et CSRF, la cadence, le refus numérique, les éditions et favoris, les échanges HTTP simulés des trois moteurs, la signature RSA de test avec PKCE et renouvellement, ainsi que la conversion audio FFmpeg.

```bash
python -m unittest discover -s tests -v
node --check static/app.js
python -m pip install playwright
PYTHONPATH=. CHROME=/usr/bin/chromium python tests/browser.py
```

Le test visuel crée un journal isolé à partir de huit dépêches fictives. Il ouvre la session, lit la Une, ouvre une fiche, sauvegarde un favori, consulte les éditions, enregistre le profil Petit GPU, crée un flux et visite les différents panneaux. Les captures sont produites dans /tmp. Vérification effectuée sous Chromium, en 1360 × 1000 et 375 × 812. Pas de compte externe ni de consommation de quota.

## Qualification sur l'installation cible

|Essai|Signe attendu|
|---|---|
|Compose et persistance|Service healthy, mot de passe modifié et favoris conservés après recréation|
|Collecte réelle|Plusieurs heures de visites décalées, dates et erreurs distinctes, pas de rafale commune aux minutes 00 et 30|
|Images|Un flash dont l'éditeur fournit une photo correcte affiche un WebP local sans clic de validation|
|llama.cpp et LiteLLM|Test manuel puis synthèse avec l'alias choisi. Couper le moteur et vérifier que le direct progresse|
|ChatGPT|Connexion sur boucle locale, consentement, modèle du compte, réponse complète et renouvellement ultérieur|
|Endurance|Comparer les appels par heure, la latence et le retard sur une journée avant d'activer les 116 adresses|
|Audio|Écoute vocale sur le poste, voix du serveur, transmission Icecast, transitions musique/journal et reconnexion après interruption|
|Sauvegarde|Tester une restauration sur volume vide, ancienne instance arrêtée|

Ces essais externes restent ouverts. Le moteur Docker, un Icecast de test, la voix eSpeak NG et les identifiants réels étaient indisponibles dans l'environnement de validation. Les mocks réseau ne mesurent ni la pertinence éditoriale ni la disponibilité des éditeurs.
