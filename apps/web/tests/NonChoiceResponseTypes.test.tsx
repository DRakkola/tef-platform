import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import React from "react";
import { MatchingEditor } from "@/features/admin/questions/MatchingEditor";
import { ShortTextEditor } from "@/features/admin/questions/ShortTextEditor";
import { WritingTaskEditor } from "@/features/admin/questions/WritingTaskEditor";
import { SpeakingTaskEditor } from "@/features/admin/questions/SpeakingTaskEditor";
import { QuestionResponseEditor } from "@/features/admin/questions/redesign/QuestionResponseEditor";
import { QuestionStudentSimulatorTab } from "@/features/admin/questions/redesign/QuestionStudentSimulatorTab";
import type { QuestionItem } from "@/features/admin/types";

describe("Non-Choice Response Types: Admin Editors & Student Simulators", () => {
  // =========================================================================
  // 1. MATCHING FORMAT
  // =========================================================================
  describe("Matching Format", () => {
    it("renders MatchingEditor with target pool and sources and supports additions", () => {
      const onChange = vi.fn();
      render(
        <MatchingEditor
          metadata={{
            target_pool: [
              { id: "T1", label: "A", text: "Correspondance A" },
              { id: "T2", label: "B", text: "Correspondance B" },
              { id: "T3", label: "C", text: "Distracteur C" },
            ],
            sources: [
              { id: "S1", label: "Élément 1", text: "Situation 1", target_id: "T1" },
              { id: "S2", label: "Élément 2", text: "Situation 2", target_id: "T2" },
            ],
          }}
          onChange={onChange}
        />
      );

      expect(screen.getByText(/1\. Réservoir de propositions cibles/i)).toBeInTheDocument();
      expect(screen.getByText(/2\. Éléments sources et correspondances attendues/i)).toBeInTheDocument();
      expect(screen.getByText("Distracteur")).toBeInTheDocument();

      // Add target choice
      fireEvent.click(screen.getByText("Ajouter une proposition"));
      expect(onChange).toHaveBeenCalled();
      const lastCallMeta = onChange.mock.calls[onChange.mock.calls.length - 1][0];
      expect(lastCallMeta.target_pool.length).toBe(4);
    });

    it("renders Matching Question in Student Simulator (candidate choice & correction mode)", () => {
      const mockMatchingQuestion: Partial<QuestionItem> = {
        id: "q-matching-1",
        response_type: "matching",
        question_type: "text_input",
        prompt: "Associez chaque situation à sa catégorie correspondante.",
        stimulus_text: "Quatre annonces immobilières publiées cette semaine.",
        scoring_payload: {
          target_pool: [
            { id: "T1", label: "A", text: "Studio étudiant" },
            { id: "T2", label: "B", text: "Colocation" },
            { id: "T3", label: "C", text: "Maison de campagne (Distracteur)" },
          ],
          sources: [
            { id: "S1", label: "Élément 1", text: "Chambre meublée 15m2", target_id: "T1", explanation: "Logement individuel adapté aux étudiants." },
            { id: "S2", label: "Élément 2", text: "Grand appartement 4 chambres", target_id: "T2", explanation: "Partage entre plusieurs résidents." },
          ],
        },
      };

      render(<QuestionStudentSimulatorTab question={mockMatchingQuestion} />);

      // Candidate mode elements
      expect(screen.getByText(/Réservoir de propositions disponibles/i)).toBeInTheDocument();
      expect(screen.getByText("Chambre meublée 15m2")).toBeInTheDocument();
      expect(screen.getByText("Grand appartement 4 chambres")).toBeInTheDocument();

      // Select dropdowns
      const selects = screen.getAllByRole("combobox");
      expect(selects.length).toBeGreaterThanOrEqual(2);
      fireEvent.change(selects[0], { target: { value: "T1" } });

      // Switch to Correction Mode
      fireEvent.click(screen.getByText(/Vue Correction \(Didactique\)/i));
      expect(screen.getByText(/Logement individuel adapté aux étudiants\./i)).toBeInTheDocument();
      expect(screen.getAllByText(/Studio étudiant/i).length).toBeGreaterThanOrEqual(2);
    });
  });

  // =========================================================================
  // 2. SHORT RESPONSE FORMAT
  // =========================================================================
  describe("Short Response Format", () => {
    it("renders ShortTextEditor with tolerance toggles and updates canonical answer", () => {
      const onChange = vi.fn();
      render(
        <ShortTextEditor
          metadata={{
            accepted_answers: ["soit", "ou soit"],
            ignore_case: true,
            ignore_accents: true,
            trim_whitespace: true,
          }}
          onChange={onChange}
        />
      );

      expect(screen.getByText(/Réponses courtes tolérées/i)).toBeInTheDocument();
      expect(screen.getByText("★ Principale")).toBeInTheDocument();
      expect(screen.getByDisplayValue("soit")).toBeInTheDocument();
      expect(screen.getByDisplayValue("ou soit")).toBeInTheDocument();

      // Add accepted variant
      fireEvent.click(screen.getByText("Ajouter une variante acceptée"));
      expect(onChange).toHaveBeenCalled();
      const lastCallMeta = onChange.mock.calls[onChange.mock.calls.length - 1][0];
      expect(lastCallMeta.accepted_answers.length).toBe(3);
    });

    it("renders Short Response Question in Student Simulator with instant evaluation", () => {
      const mockShortQuestion: Partial<QuestionItem> = {
        id: "q-short-1",
        response_type: "short_text",
        question_type: "text_input",
        prompt: "Quel est le moyen de transport recommandé dans l'article ?",
        stimulus_text: "La municipalité encourage l'usage du vélo en centre-ville.",
        scoring_payload: {
          accepted_answers: ["vélo", "le vélo", "bicyclette"],
          ignore_case: true,
          ignore_accents: true,
          trim_whitespace: true,
        },
      };

      render(<QuestionStudentSimulatorTab question={mockShortQuestion} />);

      // Typing candidate answer
      const input = screen.getByPlaceholderText(/Tapez votre réponse courte ici\.\.\./i);
      fireEvent.change(input, { target: { value: "VELO" } });

      // Switch to Correction Mode
      fireEvent.click(screen.getByText(/Vue Correction \(Didactique\)/i));
      // VELO should match "vélo" because ignore_case and ignore_accents are true
      expect(screen.getByText(/Réponse validée ! Votre saisie correspond aux variantes autorisées\./i)).toBeInTheDocument();
      expect(screen.getByText(/vélo • le vélo • bicyclette/i)).toBeInTheDocument();
    });
  });

  // =========================================================================
  // 3. WRITING TASK FORMAT
  // =========================================================================
  describe("Writing Task Format", () => {
    it("renders WritingTaskEditor and applies TEF official Section B preset", () => {
      const onChange = vi.fn();
      render(
        <WritingTaskEditor
          metadata={{
            min_words: 80,
            max_words: 120,
            time_limit_minutes: 20,
          }}
          onChange={onChange}
        />
      );

      expect(screen.getByText(/Modèles officiels TEF Expression Écrite/i)).toBeInTheDocument();
      expect(screen.getByText(/TEF Section A : Fait divers/i)).toBeInTheDocument();
      expect(screen.getByText(/TEF Section B : Lettre d'argumentation/i)).toBeInTheDocument();

      // Apply Section B preset (200-250 words, 40 min)
      fireEvent.click(screen.getByText(/TEF Section B : Lettre d'argumentation/i));
      expect(onChange).toHaveBeenCalled();
      const lastCallMeta = onChange.mock.calls[onChange.mock.calls.length - 1][0];
      expect(lastCallMeta.min_words).toBe(200);
      expect(lastCallMeta.max_words).toBe(250);
      expect(lastCallMeta.time_limit_minutes).toBe(40);
      expect(lastCallMeta.rubric.length).toBe(4);
    });

    it("renders Writing Task in Student Simulator with live word counter and rubric", () => {
      const mockWritingQuestion: Partial<QuestionItem> = {
        id: "q-writing-1",
        response_type: "long_text",
        question_type: "text_input",
        prompt: "Vous avez lu cet article sur le télétravail. Écrivez une lettre au journal pour donner votre avis.",
        stimulus_text: "Faut-il imposer le retour au bureau ? Le débat fait rage chez les salariés.",
        scoring_payload: {
          min_words: 50,
          max_words: 100,
          time_limit_minutes: 30,
          rubric: [
            { id: "c1", name: "Prise de position claire", max_points: 5, description: "Opinion explicite et argumentée." },
            { id: "c2", name: "Richesse lexicale", max_points: 5, description: "Vocabulaire formel étendu." },
          ],
          sample_response: "Monsieur le rédacteur en chef, je vous écris afin de vous faire part de mon expérience...",
        },
      };

      render(<QuestionStudentSimulatorTab question={mockWritingQuestion} />);

      expect(screen.getByText(/Longueur attendue : 50 à 100 mots/i)).toBeInTheDocument();
      expect(screen.getByText(/Temps conseillé : 30 min/i)).toBeInTheDocument();

      // Type some words
      const textarea = screen.getByPlaceholderText(/Rédigez ici votre production écrite/i);
      fireEvent.change(textarea, { target: { value: "Voici un premier jet pour tester le compteur de mots en simulation." } });

      // 12 words typed (less than min 50)
      expect(screen.getByText(/Encore 38 mot\(s\) pour atteindre le minimum requis/i)).toBeInTheDocument();

      // Switch to Correction Mode
      fireEvent.click(screen.getByText(/Vue Correction \(Didactique\)/i));
      expect(screen.getByText(/Grille officielle d'évaluation TEF de la production écrite/i)).toBeInTheDocument();
      expect(screen.getByText("Prise de position claire")).toBeInTheDocument();
      expect(screen.getByText("Richesse lexicale")).toBeInTheDocument();
      expect(screen.getByText(/Monsieur le rédacteur en chef/i)).toBeInTheDocument();
    });
  });

  // =========================================================================
  // 4. SPEAKING TASK FORMAT
  // =========================================================================
  describe("Speaking Task Format", () => {
    it("renders SpeakingTaskEditor and applies TEF Section A roleplay preset", () => {
      const onChange = vi.fn();
      render(
        <SpeakingTaskEditor
          metadata={{
            prep_time_seconds: 60,
            interview_time_seconds: 300,
          }}
          onChange={onChange}
        />
      );

      expect(screen.getByText(/Modèles officiels TEF Expression Orale/i)).toBeInTheDocument();
      expect(screen.getByText(/TEF Section A : Collecte d'informations/i)).toBeInTheDocument();
      expect(screen.getByText(/TEF Section B : Convaincre un proche/i)).toBeInTheDocument();

      // Apply Section A preset
      fireEvent.click(screen.getByText(/TEF Section A : Collecte d'informations/i));
      expect(onChange).toHaveBeenCalled();
      const lastCallMeta = onChange.mock.calls[onChange.mock.calls.length - 1][0];
      expect(lastCallMeta.prep_time_seconds).toBe(60);
      expect(lastCallMeta.interview_time_seconds).toBe(300);
      expect(lastCallMeta.examiner_role).toContain("Professionnel");
      expect(lastCallMeta.rubric.length).toBe(4);
    });

    it("renders Speaking Task in Student Simulator with roleplay briefing and oral grid", () => {
      const mockSpeakingQuestion: Partial<QuestionItem> = {
        id: "q-speaking-1",
        response_type: "spoken_response",
        question_type: "text_input",
        prompt: "Vous téléphonez pour poser au moins 10 questions sur cette annonce de voyage.",
        stimulus_text: "Séjour tout compris à Nice : 5 jours / 4 nuits à partir de 299€.",
        scoring_payload: {
          prep_time_seconds: 60,
          interview_time_seconds: 300,
          candidate_objective: "Posez 10 questions sur les transports, repas, horaires et assurances.",
          examiner_role: "Agent de voyages",
          examiner_instructions: "Répondez courtoisement mais attendez que le candidat pose chaque question.",
          rubric: [
            { id: "c1", name: "Capacité à poser des questions variées", max_points: 2.5, description: "Structures interrogatives diversifiées." },
            { id: "c2", name: "Aisance et fluidité", max_points: 2.5, description: "Débit naturel et réactivité." },
          ],
          sample_response: "Questions clés attendues : Est-ce que le vol est inclus ? Quels sont les horaires ?...",
        },
      };

      render(<QuestionStudentSimulatorTab question={mockSpeakingQuestion} />);

      // Roleplay scenario banner
      expect(screen.getByText(/Épreuve d'Expression Orale interactive en direct/i)).toBeInTheDocument();
      expect(screen.getByText(/Posez 10 questions sur les transports/i)).toBeInTheDocument();
      expect(screen.getByText("Agent de voyages")).toBeInTheDocument();
      expect(screen.getByText(/Compte à rebours de préparation officielle/i)).toBeInTheDocument();

      // Switch to Correction Mode
      fireEvent.click(screen.getByText(/Vue Correction \(Didactique\)/i));
      expect(screen.getByText(/Grille officielle TEF d'évaluation de la prestation orale/i)).toBeInTheDocument();
      expect(screen.getByText("Capacité à poser des questions variées")).toBeInTheDocument();
      expect(screen.getByText("Aisance et fluidité")).toBeInTheDocument();
      expect(screen.getByText(/Questions clés attendues : Est-ce que le vol est inclus \?/i)).toBeInTheDocument();
    });
  });

  // =========================================================================
  // 5. QUESTION RESPONSE EDITOR SWITCHING
  // =========================================================================
  describe("QuestionResponseEditor Integration", () => {
    it("dynamically delegates to MatchingEditor, ShortTextEditor, WritingTaskEditor, SpeakingTaskEditor", () => {
      const onScoringChange = vi.fn();
      const onOptionsChange = vi.fn();

      const { rerender } = render(
        <QuestionResponseEditor
          responseType="matching"
          options={[]}
          scoringPayload={{}}
          onOptionsChange={onOptionsChange}
          onScoringPayloadChange={onScoringChange}
        />
      );
      expect(screen.getByText(/1\. Réservoir de propositions cibles/i)).toBeInTheDocument();

      // Switch to short_text
      rerender(
        <QuestionResponseEditor
          responseType="short_text"
          options={[]}
          scoringPayload={{}}
          onOptionsChange={onOptionsChange}
          onScoringPayloadChange={onScoringChange}
        />
      );
      expect(screen.getByText(/Réponses courtes tolérées/i)).toBeInTheDocument();

      // Switch to long_text
      rerender(
        <QuestionResponseEditor
          responseType="long_text"
          options={[]}
          scoringPayload={{}}
          onOptionsChange={onOptionsChange}
          onScoringPayloadChange={onScoringChange}
        />
      );
      expect(screen.getByText(/Contraintes d'écriture et limites de mots/i)).toBeInTheDocument();

      // Switch to spoken_response
      rerender(
        <QuestionResponseEditor
          responseType="spoken_response"
          options={[]}
          scoringPayload={{}}
          onOptionsChange={onOptionsChange}
          onScoringPayloadChange={onScoringChange}
        />
      );
      expect(screen.getByText(/Scénario du jeu de rôle & Instructions de l'examinateur/i)).toBeInTheDocument();
    });
  });
});
