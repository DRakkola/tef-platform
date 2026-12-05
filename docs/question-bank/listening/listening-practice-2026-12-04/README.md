# Banque de compréhension orale

Ce lot de travail rassemble **78 transcriptions et 87 questions** issues du texte fourni. Chaque question conserve les choix et la clé de la source, avec une explication, un niveau CECRL cible, une difficulté et une compétence primaire du référentiel canonique utilisé par l’importateur.

Les brouillons enregistrés en base utilisent le [référentiel diagnostique V2 actif](active-taxonomy.json). Ce fichier relie chaque question source à sa compétence V2 et à la justification éditoriale. Les deux banques portables conservent le référentiel V1 de leur révision source. Les nouvelles affectations restent à vérifier avant diffusion.

| Section | Type de document | Transcriptions | Questions |
| --- | --- | ---: | ---: |
| 1 | Conversations courtes et choix illustrés | 10 | 10 |
| 2 | Annonces et messages publics | 20 | 20 |
| 3 | Messages téléphoniques | 8 | 8 |
| 4 | Micro-trottoirs et prises de position | 15 | 15 |
| 5 | Chroniques radiophoniques | 5 | 5 |
| 6 | Interviews approfondies | 5 | 10 |
| 7 | Reportages | 4 | 8 |
| 8 | Documents oraux analytiques | 11 | 11 |

[Transcriptions](transcriptions.md) contient les scripts classés par section et les identifiants des enregistrements à fournir. Les banques réservent les transcriptions et les descriptions des images à la révision éditoriale. Chaque interview approfondie et chaque reportage partage un enregistrement entre ses deux questions.

## Sections 2 à 8

[Banque des questions à choix textuels](text-choices.bank.json) est prête pour un import en brouillon avec les 68 enregistrements en attente. Depuis `apps/api`, la commande suivante effectue une validation hors connexion. Le paramètre de correspondance associe les micro-trottoirs à l’activité canonique `public_survey`.

```sh
uv run python -m app.cli.import_question_bank \
  ../../docs/question-bank/listening/listening-practice-2026-12-04/text-choices.bank.json \
  --allow-pending-audio --task-map CO_EVERYDAY_AUDIO=public_survey
```

## Section 1

[Banque des questions à choix illustrés](image-choices.bank.json) utilise le format `CO_AUDIO_IMAGE_MC4`. Chaque choix A à D pointe vers son image prévue et conserve le numéro du dessin fourni. [Prompts d’illustration](image-prompts.md) donne les 40 scènes et les noms de fichiers à utiliser.

Les 40 images photoréalistes ont été générées avec FLUX.1 Schnell sur Cloudflare Workers AI, puis contrôlées visuellement. Les PNG de 1 200 × 900 pixels se trouvent dans `assets/photos/`. Le [manifeste photoréaliste](section-01-photorealistic.assets.bank.json) contient leurs sommes SHA-256, leurs dimensions et les paramètres de génération.

Les images de révision 2 utilisent le bucket privé `tef-private` de Supabase et les mêmes identifiants de choix. Le [manifeste illustré de révision 1](section-01-images.assets.bank.json) documente les versions précédentes.

Les deux banques restent en préparation avant diffusion. Il reste à joindre les enregistrements manquants et à effectuer la révision éditoriale des questions avec leurs médias définitifs.
