"""Editorial proposals for the supplied 214-item bank; no guessed automatic approval.

Short names below refer to the release's canonical families. Every item is explicit;
these are review candidates, not keyword matching rules or calibrated skill estimates.
"""

ALIASES = {
    "detail": "identify_specific_detail",
    "locate": "locate_information",
    "main": "identify_main_idea",
    "context": "understand_context",
    "seq": "understand_sequence",
    "cause": "understand_cause_consequence",
    "compare": "compare_information",
    "infer": "infer_implicit_information",
    "stance": "identify_stance_and_perspective",
    "intent": "identify_communicative_intention",
    "claim": "identify_claim",
    "support": "identify_supporting_reason",
    "counter": "handle_counterargument",
    "data": "correlate_data_and_text",
    "trend": "interpret_data_trends",
    "vocab": "vocabulary_in_context",
    "para": "paraphrase_and_synonym_recognition",
    "coll": "collocations",
    "word": "word_formation",
    "register": "register_and_formality",
    "agree": "grammatical_agreement",
    "article": "articles_and_determiners",
    "pronoun": "pronoun_usage",
    "prep": "preposition_usage",
    "neg": "negation_structures",
    "verb": "verb_conjugation",
    "tense": "tense_selection",
    "mood": "mood_selection",
    "relative": "relative_clauses",
    "subord": "subordination_and_coordination",
    "conditional": "conditional_structures",
    "connector": "discourse_connectors",
    "reference": "reference_resolution",
    "syntax": "sentence_structure",
}
# Each row corresponds to the source question number within the named source series.
# '+' separates a primary from a supporting target. Default editorial split: 80/20.
SERIES = {
    "A:INITIAL": """
 detail.deadline_duration+para.sentence_equivalence
 compare.match_multiple_criteria
 detail.obligation_prohibition
 detail.condition_exception
 infer.conditional_inference+locate.dates_times
 locate.prices_quantities
 detail.condition_exception+vocab.administration_contracts
 detail.obligation_prohibition+para.sentence_equivalence
 """,
    "A:THEMATIQUES": """
 context.offer_object
 context.offer_object+vocab.employment_workplace
 context.offer_object+vocab.food_drink
 context.offer_object
 context.offer_object+para.lexical_equivalence
 context.offer_object
 context.offer_object+vocab.clothing_weather
 detail.inclusion_exclusion
 detail.inclusion_exclusion+vocab.transport_travel
 context.offer_object+vocab.housing_household
 """,
    "A:DESCRIPTIFS": """
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 main.document_topic
 """,
    "A:SERIE1": """
 detail.deadline_duration+para.sentence_equivalence
 detail.deadline_duration+locate.dates_times
 detail.procedure_action
 locate.dates_times
 detail.deadline_duration+para.sentence_equivalence
 detail.condition_exception
 detail.deadline_duration
 locate.dates_times
 detail.procedure_action+vocab.digital_communication
 detail.inclusion_exclusion+para.lexical_equivalence
 """,
    "A:SERIE2": """
 detail.procedure_action
 detail.procedure_action+vocab.digital_communication
 detail.procedure_action
 detail.procedure_action
 detail.procedure_action
 detail.procedure_action
 detail.procedure_action+vocab.digital_communication
 detail.procedure_action
 detail.procedure_action+para.lexical_equivalence
 detail.procedure_action
 """,
    "A:SERIE3": """
 main.document_topic
 main.document_topic
 cause.purpose+para.sentence_equivalence
 main.document_topic
 cause.purpose+para.sentence_equivalence
 main.document_topic
 detail.inclusion_exclusion+para.sentence_equivalence
 locate.dates_times
 detail.inclusion_exclusion
 cause.purpose+para.sentence_equivalence
 """,
    "A:SERIE4": """
 main.main_proposition+para.sentence_equivalence
 detail.inclusion_exclusion
 intent.main_purpose
 main.main_proposition
 detail.procedure_action
 main.main_proposition
 detail.inclusion_exclusion
 detail.condition_exception
 detail.procedure_action
 infer.supported_conclusion+para.sentence_equivalence
 """,
    "B": """
 pronoun.coordinated_person
 verb.present_form+agree.subject_verb
 vocab.local_meaning
 coll.verb_noun
 verb.pronominal_verb+agree.subject_verb
 article.noun_number_gender
 tense.temporal_anchor+verb.compound_auxiliary
 agree.past_participle_etre+verb.compound_auxiliary
 agree.noun_adjective
 tense.temporal_anchor+verb.future_form
 pronoun.direct_object
 pronoun.indirect_object
 vocab.comparison_degree
 article.superlative_article
 tense.habitual_past
 tense.background_event
 tense.past_anteriority
 conditional.unreal_present+verb.conditional_form
 mood.governed_subjunctive+verb.subjunctive_form
 verb.gerund_form
 tense.temporal_anchor+verb.passive_construction
 tense.future_in_past
 relative.dont_government
 prep.verb_government
 prep.verb_government
 prep.verb_government
 agree.past_participle_avoir
 verb.compound_auxiliary+agree.subject_verb
 subord.completive_que
 vocab.quantified_expression
 prep.geographical
 prep.geographical
 tense.past_anteriority
 conditional.unreal_past
 vocab.family_relations
 vocab.body_senses
 vocab.food_drink
 vocab.housing_household
 vocab.clothing_weather
 vocab.transport_travel
 vocab.clothing_weather
 vocab.clothing_weather
 vocab.health_care
 vocab.animals_behaviour
 vocab.health_care
 vocab.employment_workplace
 vocab.emotion_attitude
 vocab.environment_ecology
 vocab.health_care
 vocab.arts_media
 vocab.administration_contracts
 vocab.education_training
 vocab.digital_communication
 vocab.transport_travel
 vocab.food_drink
 vocab.local_meaning
 vocab.administration_contracts
 verb.past_participle_form
 word.word_family_category+vocab.arts_media
 vocab.environment_ecology
 word.word_family_category+coll.fixed_expression
 vocab.digital_communication
 word.word_family_category+vocab.finance_economy
 word.word_family_category+vocab.finance_economy
 """,
    "C": """
 subord.concessive_clause+mood.governed_subjunctive
 vocab.data_surveys
 prep.temporal+seq.chronological_order
 connector.consequence
 vocab.employment_workplace+detail.condition_exception
 subord.causal_clause
 vocab.housing_household
 subord.concessive_clause+mood.governed_subjunctive
 vocab.obligation_permission
 subord.conditional_si
 vocab.transport_travel
 connector.chronology
 vocab.education_training
 subord.conditional_si
 coll.verb_noun
 subord.conditional_si
 prep.means_location
 subord.purpose_clause+mood.governed_subjunctive
 vocab.administration_contracts
 connector.chronology
 """,
    "D": """
 compare.match_multiple_criteria+para.sentence_equivalence
 compare.match_multiple_criteria+detail.inclusion_exclusion
 compare.match_multiple_criteria+para.sentence_equivalence
 compare.match_multiple_criteria+para.sentence_equivalence
 compare.match_multiple_criteria+para.sentence_equivalence
 compare.match_multiple_criteria+locate.dates_times
 compare.eliminate_excluded_option+para.sentence_equivalence
 compare.match_multiple_criteria+para.sentence_equivalence
 compare.match_multiple_criteria+compare.eliminate_excluded_option
 compare.match_multiple_criteria+para.sentence_equivalence
 """,
    "E": """
 data.proportions+data.ranking
 data.proportions+vocab.quantified_expression
 data.curve_description+trend.fluctuation_reversal
 data.proportions+data.ranking
 data.proportions+vocab.quantified_expression
 data.proportions+vocab.quantified_expression
 data.ranking+data.proportions
 data.proportions+vocab.quantified_expression
 data.curve_description+trend.monotonic_trend
 data.proportions+vocab.quantified_expression
 data.ranking+data.proportions
 data.curve_description+trend.fluctuation_reversal
 """,
    "F": """
 intent.main_purpose+main.main_proposition
 detail.condition_exception
 intent.main_purpose+para.sentence_equivalence
 detail.procedure_action+subord.conditional_si
 detail.scope_restriction+vocab.administration_contracts
 neg.total_negation+detail.scope_restriction
 cause.purpose+para.sentence_equivalence
 register.modality_hedging+infer.uncertainty_limits
 intent.main_purpose+register.formal_politeness
 infer.uncertainty_limits+register.modality_hedging
 intent.main_purpose+main.main_proposition
 detail.condition_exception+detail.deadline_duration
 intent.inform_request+compare.compare_alternatives
 stance.qualified_position+neg.complex_negation
 intent.persuade_warn
 detail.obligation_prohibition+detail.procedure_action
 detail.scope_restriction+vocab.administration_contracts
 detail.scope_restriction+vocab.administration_contracts
 infer.uncertainty_limits+intent.main_purpose
 detail.procedure_action
 """,
    "G": """
 claim.central_claim+para.sentence_equivalence
 infer.uncertainty_limits+compare.compare_alternatives
 claim.argumentative_contrast+cause.consequence
 stance.qualified_position+infer.uncertainty_limits
 support.evidence_limits
 stance.proposed_solution+para.sentence_equivalence
 claim.central_claim+cause.consequence
 stance.proposed_solution+para.sentence_equivalence
 counter.concession_restriction+connector.opposition_concession
 detail.condition_exception+claim.central_claim
 claim.central_claim+para.sentence_equivalence
 claim.central_claim+counter.concession_restriction
 stance.qualified_position+infer.uncertainty_limits
 para.sentence_equivalence+vocab.abstract_concept
 main.main_proposition+vocab.abstract_concept
 claim.argumentative_contrast+para.sentence_equivalence
 claim.argumentative_contrast+support.evidence_limits
 stance.proposed_solution+para.sentence_equivalence
 claim.central_claim+detail.condition_exception
 cause.consequence+support.reason_example
 """,
}
# Source numbering for these series starts after earlier series in Section A.
OFFSETS = {"A:SERIE2": 10, "A:SERIE3": 20, "A:SERIE4": 30}
QUALITY_FLAGS = {
    "B:010": ["ANSWER_AMBIGUITY_REVIEW: 'Demain, je vais' can also express future movement."],
    "B:022": [
        "DEICTIC_REFERENCE_REVIEW: verify whether the future in reported speech is uniquely required by the intended time reference."
    ],
    "B:034": ["SOURCE_EDITORIAL_SUFFIX_EXCLUDED: preserve the curated presentation."],
    "B:037": ["UNRESOLVED_SOURCE_ANSWER: no diagnostic delivery until the key is reviewed."],
    "B:042": ["ANSWER_AMBIGUITY_REVIEW: the sky can be blue or dark without further context."],
    "B:062": [
        "LEXICAL_NATURALNESS_REVIEW: verify the intended use of 'invitation' to confirm presence."
    ],
}


def proposed_targets() -> dict[str, list[tuple[str, float]]]:
    result = {}
    for series, text in SERIES.items():
        for number, row in enumerate(text.split(), 1):
            suffix = f"{series}:{number + OFFSETS.get(series, 0):03d}"
            targets = []
            tokens = row.split("+")
            for index, token in enumerate(tokens):
                family, leaf = token.split(".", 1)
                weight = 1.0 if len(tokens) == 1 else 0.8 if index == 0 else 0.2
                targets.append((ALIASES[family] + "." + leaf, weight))
            result["USR:CE:001:Q:" + suffix] = targets
    return result
