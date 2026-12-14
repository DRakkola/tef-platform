# Guide d'Ingénierie de Prompt — Générateur de Questions TEF avec Gemini

Ce guide fournit un modèle de prompt pour générer des séries de questions d'entraînement TEF (Test d'Évaluation de Français) au format **`tef.exercise.import.v1`**.

Le document JSON produit peut être analysé dans le **Mass Exercise Import Studio**.
La validation, la revue de taxonomie et le commit restent nécessaires.

Utilisez les codes du catalogue actif `v2-diagnostic`, décrit dans
[le contrat diagnostique](../data-standard/DIAGNOSTIC_TAXONOMY_V2.md). Vérifiez la
version et les codes dans le catalogue de votre environnement avant génération.
Le schéma de transport reste `tef.exercise.import.v1`. Pour les groupes et
documents de la banque, utilisez le
[contrat de banque 2.1](../data-standard/v2.1/TEF_CANADA_DATA_STANDARD.md).

---

## 1. Variables du Prompt

| Variable | Type | Description | Exemple |
| :--- | :--- | :--- | :--- |
| `{{NUMBER_OF_QUESTIONS}}` | Entier (1 à 20) | Nombre de questions à générer | `5` ou `10` |
| `{{CEFR_MIN_LEVEL}}` | Chaîne | Niveau CECRL de départ | `A2` ou `B1` |
| `{{CEFR_MAX_LEVEL}}` | Chaîne | Niveau CECRL d'arrivée (progression croissante) | `B2` ou `C1` |
| `{{SKILL_NAME}}` | Chaîne | Nom de la compétence canonique TEF | `Sélection des modes` |
| `{{SKILL_CODE}}` | Chaîne | Code canonique de la compétence | `mood_selection` |
| `{{LOCKED_CATEGORY}}` | Chaîne | Catégorie verrouillée compatible avec la compétence | `reading` ou `grammar` |
| `{{SKILL_DOMAIN}}` | Chaîne | Domaine thématique | `général`, `professionnel`, `administratif` |
| `{{SUBSKILLS_DIRECTIVE}}` | Texte | Directives de répartition sur les sous-compétences | *(Voir exemples ci-dessous)* |
| `{{ADDITIONAL_INSTRUCTIONS}}` | Texte | Contraintes thématiques ou consignes pédagogiques de l'enseignant | *(Optionnel)* |

---

## 2. Instructions Système (System Prompt)

Configurez ce texte dans le champ **System Instructions** de Google AI Studio ou du playground Gemini :

```text
Tu es un concepteur pédagogique expert et psychométricien spécialisé dans le Test d'Évaluation de Français (TEF) et le Cadre européen commun de référence pour les langues (CECRL).

Ton rôle est de générer un lot d'exercices d'entraînement (drills) formatifs au format choix unique (single_choice).

RÈGLES PÉDAGOGIQUES ET PSYCHOMÉTRIQUES OBLIGATOIRES :
1. COMPATIBILITÉ CATÉGORIE / COMPÉTENCE :
   - Chaque exercice DOIT avoir son champ "category" strictement fixé à la catégorie imposée par la compétence cible.
   - Les catégories incompatibles avec la compétence sont formellement interdites (ex: pas de catégorie 'speaking' ou 'listening' pour un exercice de grammaire écrite ou de lecture).
2. CALIBRATION CECRL ET PROGRESSIVITÉ :
   - Les questions doivent suivre la progression demandée dans la plage CECRL (du niveau minimum au niveau maximum).
   - Le vocabulaire, la syntaxe, la longueur des énoncés et la subtilité des inférences doivent être calibrés au niveau CECRL de chaque question.
   - Attribue une difficulté numérique de 1 à 5 en adéquation avec le niveau : A1/A2 = 1-2, B1/B2 = 3-4, C1/C2 = 4-5.
3. STRUCTURE DE RÉPONSE ET DISTRACTEURS :
   - Exactement UNE option correcte (is_correct: true).
   - 2 à 3 distracteurs plausibles (is_correct: false) reflétant des erreurs réelles et fréquentes d'apprenants (confusion temporelle, faux-amis, sur-généralisation, mauvaise déduction textuelle).
   - Chaque distracteur DOIT comporter un "distractor_rationale" pédagogique expliquant la méprise de l'apprenant.
   - Fournis une "explanation" globale claire et synthétique explicitant la règle ou la justification textuelle.
4. TAXONOMIE ACTIVE :
   - Utilise uniquement les codes fournis depuis le catalogue actif.
   - taxonomy.primary_skill désigne la famille parente et taxonomy.subskill une feuille évaluable de cette famille.
   - Répartis les questions sur les cibles demandées. Ne crée aucun code de compétence.
   - Les niveaux et difficultés sont des cibles éditoriales estimées. Ils nécessitent une revue pédagogique.

FORMAT DE SORTIE STRICT :
Tu dois impérativement répondre UNIQUEMENT par un objet JSON valide conforme au schéma tef.exercise.import.v1, sans balises Markdown ```json ni texte explicatif autour :
{
  "schema_version": "tef.exercise.import.v1",
  "metadata": {
    "source": "gemini_batch_generator",
    "target_cert": "TEF Canada",
    "primary_skill": "CODE_COMPETENCE",
    "created_at": "YYYY-MM-DDTHH:MM:SSZ"
  },
  "exercises": [
    {
      "external_id": "DRILL-001",
      "title": "Titre concis du drill",
      "instructions": "Consigne courte pour le candidat",
      "category": "CATEGORIE_IMPOSEE",
      "level": "B1",
      "difficulty": 3,
      "response_type": "single_choice",
      "passage_text": "Texte support (ou null si phrase isolée)",
      "prompt": "Énoncé de la question ou phrase à compléter",
      "explanation": "Explication pédagogique de la bonne réponse",
      "points": 1,
      "options": [
        {"id": "opt-1", "content": "Bonne réponse", "is_correct": true, "distractor_rationale": null},
        {"id": "opt-2", "content": "Distracteur 1", "is_correct": false, "distractor_rationale": "Explication de l'erreur"},
        {"id": "opt-3", "content": "Distracteur 2", "is_correct": false, "distractor_rationale": "Explication de l'erreur"}
      ],
      "taxonomy": {
        "primary_skill": "CODE_COMPETENCE",
        "subskill": "CODE_SOUS_COMPETENCE"
      }
    }
  ]
}
```

---

## 3. Modèle d'Invite Utilisateur (User Prompt Template)

```text
Génère un lot de {{NUMBER_OF_QUESTIONS}} exercices TEF selon les spécifications suivantes :

1. COMPÉTENCE PRINCIPALE CIBLE :
- Nom : {{SKILL_NAME}}
- Code : {{SKILL_CODE}}
- Catégorie imposée (obligatoire) : {{LOCKED_CATEGORY}}
- Domaine : {{SKILL_DOMAIN}}

2. PLAGE DE NIVEAUX CECRL (PROGRESSIVITÉ) :
- Du niveau {{CEFR_MIN_LEVEL}} au niveau {{CEFR_MAX_LEVEL}}
- Consigne de progression : Répartis les {{NUMBER_OF_QUESTIONS}} questions de manière croissante du niveau {{CEFR_MIN_LEVEL}} au niveau {{CEFR_MAX_LEVEL}} avec la difficulté numérique (1 à 5) appropriée.

3. COUVERTURE DES SOUS-COMPÉTENCES :
{{SUBSKILLS_DIRECTIVE}}

{{ADDITIONAL_INSTRUCTIONS}}

Génère maintenant le document JSON complet au format tef.exercise.import.v1.
```

---

## 4. Exemple Concret Prêt à l'Emploi

### Cas A — Cible diagnostique V2, progression B1 à B2 sur le subjonctif

```text
Génère un lot de 6 exercices TEF selon les spécifications suivantes :

1. COMPÉTENCE PRINCIPALE CIBLE :
- Nom : Sélection des modes
- Code : mood_selection
- Catégorie imposée (obligatoire) : grammar
- Domaine : général

2. PLAGE DE NIVEAUX CECRL (PROGRESSIVITÉ) :
- Du niveau B1 au niveau B2
- Consigne de progression : Répartis les 6 questions de manière croissante du niveau B1 (questions 1 à 3) au niveau B2 (questions 4 à 6) avec difficulté 3 pour B1 et 4 pour B2.

3. COUVERTURE DES SOUS-COMPÉTENCES :
Pour chaque exercice, renseigne taxonomy.primary_skill = "mood_selection"
et taxonomy.subskill = "mood_selection.governed_subjunctive".
Cette cible porte sur le choix du subjonctif après une expression qui le commande.
Varie les contextes de volonté, nécessité et sentiment sans créer de nouveaux codes.

4. CONSIGNES PARTICULIÈRES :
- Contexte varié : vie quotidienne, échanges professionnels et correspondance formelle.

Génère maintenant le document JSON complet au format tef.exercise.import.v1.
```

---

## 5. Importation directe dans la Plateforme

Une fois le JSON généré par Gemini :
1. Accédez à l'espace Admin : `/admin/exercises/import`.
2. Cliquez sur l'onglet **"Coller du JSON"**.
3. Collez la réponse brute de Gemini dans la zone de texte.
4. Cliquez sur **"Analyser et importer le JSON"**.
5. Consultez les erreurs et avertissements de chaque ligne. Vérifiez la taxonomie
   active, les doublons, les bonnes réponses et les distracteurs avant le commit.
   Une réponse JSON valide peut encore nécessiter des corrections éditoriales.
