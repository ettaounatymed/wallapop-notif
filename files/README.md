# Bot Wallapop -> Supabase -> Telegram

## Installation
1. Installer Python 3.10+ et Google Chrome.
2. Dans ce dossier :
   python -m venv venv
   venv\Scripts\activate        (Windows)  |  source venv/bin/activate (Mac/Linux)
   pip install -r requirements.txt
3. Copier `.env.example` en `.env` et remplir les valeurs.
4. Test visible (voir Chrome travailler) : mettre HEADLESS=false puis `python scraper.py`
5. Quand ça marche : HEADLESS=true.

## Notes
- Au PREMIER lancement, les annonces existantes sont enregistrées sans notification
  (sinon tu reçois 40 messages d'un coup). Ensuite, seules les nouvelles notifient.
- La déduplication utilise UNIQUE (source, external_listing_id) de ta table.
- La clé service_role reste uniquement dans ce .env, jamais dans Next.js.

## Faire tourner 24h/24
- PC allumé : lancer le script tel quel.
- VPS Linux (~4 €/mois) : installer chrome + python, puis un service systemd
  qui lance `venv/bin/python scraper.py` avec Restart=always.
- Serveur avec déploiement automatique à chaque push sur `main` :
  voir [deploy/README.md](../deploy/README.md).
