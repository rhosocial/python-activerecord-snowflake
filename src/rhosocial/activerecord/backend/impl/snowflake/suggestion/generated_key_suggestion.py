# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/generated_key_suggestion.py
"""Snowflake's generated-key answer.

Snowflake's database-assigned integer key is a column property spelled
``{ AUTOINCREMENT | IDENTITY } [ ( <start_num> , <step_num> ) ]``. ``IDENTITY``
is the dialect's documented route, so ``ANY`` and an explicit ``IDENTITY``
preference both answer it -- but only when the identity probe allows it --
with each requested option reported through the probes that declare which
parameters the grammar accepts.

Snowflake has real sequence objects, but a column does not carry one: the
sequence is a separate object and the caller wires its next value into the
column default. A ``SEQUENCE`` preference therefore answers ``no-action`` with
that recipe, and only when both the sequence master switch and
``CREATE SEQUENCE`` are available. The other two preferences -- the bare
``AUTO_INCREMENT`` marker core's dedicated clause renders, and PostgreSQL's
``SERIAL`` type -- have no Snowflake spelling, so they are refused with the
mechanisms this dialect does offer rather than silently replaced.
"""

from typing import Optional

from rhosocial.activerecord.backend.suggestion.definitions import (
    GeneratedKeyAction,
    GeneratedKeyOption,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    accepted_option_values,
    option_reports,
    suggestion_property_reports,
)

from ....expression.statements import IdentityClause

__all__ = ["SnowflakeGeneratedKeySuggestionMixin"]


class SnowflakeGeneratedKeySuggestionMixin:
    """Snowflake's answer for a requested generated-key declaration."""

    def suggest_generated_key(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer with IDENTITY, a sequence recipe, or the alternatives."""
        preference = request.preference

        if preference in (GeneratedKeyPreference.ANY, GeneratedKeyPreference.IDENTITY):
            if self.supports_identity_column():
                return self._identity_answer(request)
            if preference is GeneratedKeyPreference.IDENTITY:
                return self._refusal(
                    request,
                    "Snowflake cannot declare an IDENTITY column on this server",
                )
            # ANY: the dialect's documented default is unavailable, so fall
            # through to the other mechanism it does have.
            if self._sequence_available():
                return self._sequence_answer(request)
            if request.declared:
                return self._refusal(
                    request,
                    "this column is declared generated but no mechanism is available",
                )
            return GeneratedKeySuggestion.no_action(
                property_reports=self._reports(
                    request,
                    (GeneratedKeyProperty.PREFERENCE,),
                    {
                        GeneratedKeyProperty.OPTIONS: "no mechanism consumes the options",
                        GeneratedKeyProperty.SEQUENCE: "no sequence plan is needed",
                        GeneratedKeyProperty.STORAGE_TYPE: "no generated-key type is chosen",
                    },
                )
            )

        if preference is GeneratedKeyPreference.SEQUENCE:
            if self._sequence_available():
                return self._sequence_answer(request)
            return self._refusal(
                request,
                "Snowflake cannot create the sequence this preference asks "
                "for; declare an IDENTITY column instead",
            )

        return self._refusal(
            request,
            f"Snowflake has no {preference.value} mechanism for a column; "
            "declare an IDENTITY column instead",
        )

    def _identity_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer the dialect's ``IDENTITY(seed, step)`` column property."""
        accepted = self._identity_accepted_options()
        options = option_reports(request.options, accepted, "IDENTITY")
        reasons = {
            GeneratedKeyProperty.SEQUENCE: "an IDENTITY column needs no sequence",
        }
        if not all(report.honoured for report in options):
            reasons[GeneratedKeyProperty.OPTIONS] = "IDENTITY cannot express every requested option"
        honoured = [GeneratedKeyProperty.PREFERENCE]
        if all(report.honoured for report in options):
            honoured.append(GeneratedKeyProperty.OPTIONS)
        honoured.append(GeneratedKeyProperty.STORAGE_TYPE)
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.IDENTITY,
            GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.GENERATE,
            storage_type=request.default_type,
            clause=IdentityClause(self, **accepted_option_values(request.options, accepted)),
            options=options,
            property_reports=self._reports(request, tuple(honoured), reasons),
        )

    def _identity_accepted_options(self) -> dict:
        """The IDENTITY parameters this dialect's probes accept."""
        return {
            GeneratedKeyOption.GENERATION: self.supports_identity_generation_always(),
            GeneratedKeyOption.START: self.supports_identity_start(),
            GeneratedKeyOption.INCREMENT: self.supports_identity_increment(),
            GeneratedKeyOption.MINVALUE: self.supports_identity_minvalue(),
            GeneratedKeyOption.MAXVALUE: self.supports_identity_maxvalue(),
            GeneratedKeyOption.CYCLE: self.supports_identity_cycle(),
        }

    def _sequence_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer ``no-action`` with the sequence object the caller must create."""
        accepted = self._sequence_accepted_options()
        options = option_reports(request.options, accepted, "SEQUENCE")
        plan = GeneratedKeySequencePlan(
            create=True,
            schema=request.namespace,
            # Only a dialect that renders OWNED BY may plan it.
            owned_by=request.owner if self.supports_sequence_owned_by() else None,
            options=options,
        )
        reasons = {}
        if not all(report.honoured for report in options):
            reasons[GeneratedKeyProperty.OPTIONS] = (
                "the sequence cannot express every requested option"
            )
        honoured = [
            GeneratedKeyProperty.PREFERENCE,
            GeneratedKeyProperty.SEQUENCE,
            GeneratedKeyProperty.STORAGE_TYPE,
        ]
        if all(report.honoured for report in options):
            honoured.append(GeneratedKeyProperty.OPTIONS)
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.SEQUENCE,
            GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.NO_ACTION,
            storage_type=request.default_type,
            sequence=plan,
            options=options,
            reason=(
                "create the sequence, then wire its next value into the column "
                "default; the column itself carries no clause"
            ),
            property_reports=self._reports(request, tuple(honoured), reasons),
        )

    def _sequence_accepted_options(self) -> dict:
        """The sequence options this dialect's probes accept."""
        return {
            GeneratedKeyOption.GENERATION: False,
            GeneratedKeyOption.START: self.supports_sequence_start(),
            GeneratedKeyOption.INCREMENT: self.supports_sequence_increment(),
            GeneratedKeyOption.MINVALUE: self.supports_sequence_minvalue(),
            GeneratedKeyOption.MAXVALUE: self.supports_sequence_maxvalue(),
            GeneratedKeyOption.CYCLE: self.supports_sequence_cycle(),
        }

    def _sequence_available(self) -> bool:
        """Whether a sequence object can be created on this dialect."""
        return self.supports_sequence() and self.supports_create_sequence()

    def _alternatives(self) -> tuple:
        """The mechanisms this dialect does offer, in preference order."""
        alternatives = []
        if self.supports_identity_column():
            alternatives.append(GeneratedMechanism.IDENTITY)
        if self._sequence_available():
            alternatives.append(GeneratedMechanism.SEQUENCE)
        return tuple(alternatives)

    def _reports(
        self,
        request: GeneratedKeyRequest,
        honoured: tuple,
        reasons: Optional[dict] = None,
    ) -> tuple:
        """One report per requested property, with a reason when unhonoured."""
        honoured_names = [item.value for item in honoured]
        reason_map = {
            (key.value if isinstance(key, GeneratedKeyProperty) else str(key)): text
            for key, text in (reasons or {}).items()
        }
        return suggestion_property_reports(
            [item.value for item in request.requested],
            honoured_names,
            reason_map,
        )

    def _refusal(self, request: GeneratedKeyRequest, reason: str) -> GeneratedKeySuggestion:
        """Report the preference as unsupported, never as a substitution."""
        alternatives = self._alternatives()
        if not alternatives:
            # A refusal without an alternative is a dead end the value class
            # forbids; say what stands instead.
            return GeneratedKeySuggestion.no_action(
                reason=reason,
                property_reports=self._reports(
                    request,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        return GeneratedKeySuggestion.refused(
            alternatives=alternatives,
            reason=reason,
            options=option_reports(request.options, {}, request.preference.value),
            property_reports=self._reports(
                request,
                (),
                {item: reason for item in request.requested},
            ),
        )
