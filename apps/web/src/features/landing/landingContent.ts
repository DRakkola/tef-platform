import { BookOpen, Headphones, Mic, PenLine } from "lucide-react";

export const modalities = [
  {
    id: "reading",
    icon: BookOpen,
    name: "Compréhension écrite",
    tint: "sky",
    title: "Lisez entre les lignes.",
    description:
      "Repérez l’essentiel, comprenez les implicites et travaillez votre rythme avec des exercices ciblés et des simulations chronométrées.",
    example: "Repérer une information",
    prompt:
      "« Les prêts seront automatiquement prolongés jusqu’à la réouverture. »",
    insight: "Le détail qui change tout : aucune démarche à effectuer.",
    tags: ["Informations clés", "Implicites", "Vocabulaire"],
  },
  {
    id: "listening",
    icon: Headphones,
    name: "Compréhension orale",
    tint: "peach",
    title: "Écoutez. Comprenez. Réagissez.",
    description:
      "Entraînez votre écoute pour reconnaître une situation, retrouver un détail et saisir le point de vue d’un interlocuteur.",
    example: "Comprendre une annonce",
    prompt:
      "Un changement de quai, un nouvel horaire. Quel détail devez-vous retenir ?",
    insight: "Une écoute active, avec un objectif précis.",
    tags: ["Écoute ciblée", "Détails clés", "Points de vue"],
  },
  {
    id: "writing",
    icon: PenLine,
    name: "Expression écrite",
    tint: "mint",
    title: "Donnez du poids à vos idées.",
    description:
      "Écrivez dans un espace dédié avec sauvegarde du brouillon, compteur de mots et entraînement en temps limité.",
    example: "Construire une argumentation",
    prompt:
      "Votre quartier envisage de limiter la circulation. Comment défendre votre point de vue ?",
    insight: "Prendre position. Développer. Illustrer. Conclure.",
    tags: ["Argumentation", "Cohérence", "Précision"],
  },
  {
    id: "speaking",
    icon: Mic,
    name: "Expression orale",
    tint: "rose",
    title: "Trouvez les mots. Prenez la parole.",
    description:
      "Travaillez les demandes de renseignements et l’argumentation dans des mises en situation, puis pratiquez l’échange oral.",
    example: "Convaincre un interlocuteur",
    prompt:
      "Vous aimeriez participer à un atelier avec un ami. Comment lui donner envie de vous accompagner ?",
    insight: "Poser des questions, reformuler et défendre une idée.",
    tags: ["Interaction", "Aisance", "Argumentation"],
  },
];

export const questions = [
  {
    question: "Dois-je créer un compte avant de commencer ?",
    answer:
      "Non. Vous pouvez passer le diagnostic de lecture sans compte. À la fin, créez un compte gratuit ou connectez-vous pour consulter vos résultats et les conserver.",
  },
  {
    question: "Que mesure ce premier diagnostic ?",
    answer:
      "Il donne un repère préliminaire en compréhension écrite, dans la plage A2–B2. Il ne mesure pas encore la compréhension orale, l’expression écrite ou l’expression orale. Votre profil s’affine ensuite avec la pratique.",
  },
  {
    question: "Comment ma préparation est-elle personnalisée ?",
    answer:
      "Votre objectif, le temps dont vous disposez et les compétences observées orientent votre plan quotidien. Les exercices et les révisions vous permettent de revenir sur vos points à renforcer, puis d’observer votre progression.",
  },
  {
    question: "Quelle place occupe l’intelligence artificielle ?",
    answer:
      "L’IA peut vous accompagner avec des retours sur vos textes et un interlocuteur pour les mises en situation orales. Ces fonctionnalités dépendent de leur disponibilité et de votre formule. Les retours restent pédagogiques : ils ne remplacent ni un examen officiel ni le jugement d’un enseignant.",
  },
  {
    question: "Est-ce un résultat officiel du TEF ?",
    answer:
      "Non. Le niveau affiché est une estimation indicative interne. Il ne constitue ni un score officiel du TEF ni une certification, et ne garantit pas un résultat à l’examen.",
  },
  {
    question: "Puis-je m’arrêter et reprendre plus tard ?",
    answer:
      "Oui. Vos réponses validées sont sauvegardées. Vous pouvez reprendre le diagnostic pendant 24 heures, depuis le même navigateur si vous n’avez pas encore de compte. Après un diagnostic complet, un nouveau test est possible après sept jours.",
  },
];
