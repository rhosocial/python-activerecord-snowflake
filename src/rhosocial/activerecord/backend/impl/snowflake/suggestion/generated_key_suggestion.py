# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/generated_key_suggestion.py
"""Snowflake's generated-key answer.

Snowflake's database-assigned integer key is a column property spelled
``{ AUTOINCREMENT | IDENTITY } [ ( <start_num> , <step_num> ) ]``. ``IDENTITY``
is the dialect's documented route, so ``ANY`` and an explicit ``IDENTITY``
preference both answer it, with each requested option reported through the
probes that declare which parameters the grammar accepts.

Snowflake has real sequence objects, but a column does not carry one: the
sequence is a separate object and the caller wires its next value into the
column default. A ``SEQUENCE`` preference therefore answers ``no-action`` with
that recipe, and only when both the sequence master switch and
``CREATE SEQUENCE`` are available. The other two preferences -- the bare
``AUTO_INCREMENT`` marker core's dedicated clause renders, and PostgreSQL's
``SERIAL`` type -- have no Snowflake spelling, so they are refused with the
mechanisms this dialect does offer rather than silently replaced.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    GeneratedKeyAction,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    accepted_option_values,
    option_reports,
)

from ....expression.statements import IdentityClause

__all__ = ["SnowflakeGeneratedKeySuggestionMixin"]


class SnowflakeGeneratedKeySuggestionMixin:
    """Snowflake's answer for a requested generated-key declaration."""

    def suggest_generated_key(
        self, request: GeneratedKeyRequest
    ) -> GeneratedKeySuggestion:
        """Answer with IDENTITY, a sequence recipe, or the alternatives."""
        preference = request.preference

        if preference in (GeneratedKeyPreference.ANY, GeneratedKeyPreference.IDENTITY):
            return self._identity_answer(request)

        if preference is GeneratedKeyPreference.SEQUENCE:
            if self._sequence_available():
                return self._sequence_answer(request)
            return self._unsupported_answer(
                request,
                alternatives=self._alternatives(),
                reason=(
                    "Snowflake cannot create the sequence this preference asks "
                    "for; declare an IDENTITY column instead."
                ),
            )

        return self._unsupported_answer(
            request,
            alternatives=self._alternatives(),
            reason=(
                f"Snowflake has no {preference.value} mechanism for a column; "
                "declare an IDENTITY column instead."
            ),
        )

    def _identity_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer the dialect's ``IDENTITY(seed, step)`` column property."""
        accepted = self._identity_accepted_options()
        return GeneratedKeySuggestion(
            mechanism=GeneratedMechanism.IDENTITY,
            origin=GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.GENERATE,
            storage_type=request.default_type,
            clause=IdentityClause(self, **accepted_option_values(request.options, accepted)),
            options=option_reports(request.options, accepted, "IDENTITY"),
        )

    def _identity_accepted_options(self) -> dict:
        """The IDENTITY parameters this dialect's probes accept."""
        return {
            "generation": self.supports_identity_generation_always(),
            "start": self.supports_identity_start(),
            "increment": self.supports_identity_increment(),
            "minvalue": self.supports_identity_minvalue(),
            "maxvalue": self.supports_identity_maxvalue(),
            "cycle": self.supports_identity_cycle(),
        }

    def _sequence_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer ``no-action`` with the sequence object the caller must create."""
        accepted = self._sequence_accepted_options()
        return GeneratedKeySuggestion(
            mechanism=GeneratedMechanism.SEQUENCE,
            origin=GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.NO_ACTION,
            storage_type=request.default_type,
            sequence=GeneratedKeySequencePlan(
                create=True,
                options=option_reports(request.options, accepted, "SEQUENCE"),
            ),
            options=option_reports(request.options, accepted, "SEQUENCE"),
            reason=(
                "create the sequence, then wire its next value into the column "
                "default; the column itself carries no clause"
            ),
        )

    def _sequence_accepted_options(self) -> dict:
        """The sequence options this dialect's probes accept."""
        return {
            "generation": False,
            "start": self.supports_sequence_start(),
            "increment": self.supports_sequence_increment(),
            "minvalue": self.supports_sequence_minvalue(),
            "maxvalue": self.supports_sequence_maxvalue(),
            "cycle": self.supports_sequence_cycle(),
        }

    def _sequence_available(self) -> bool:
        """Whether a sequence object can be created on this dialect."""
        return (
            hasattr(self, "supports_sequence")
            and self.supports_sequence()
            and getattr(self, "supports_create_sequence", lambda: False)()
        )

    def _alternatives(self) -> tuple:
        """The mechanisms this dialect does offer, in preference order."""
        alternatives = [GeneratedMechanism.IDENTITY]
        if self._sequence_available():
            alternatives.append(GeneratedMechanism.SEQUENCE)
        return tuple(alternatives)

    def _unsupported_answer(
        self,
        request: GeneratedKeyRequest,
        alternatives: tuple,
        reason: str,
    ) -> GeneratedKeySuggestion:
        """Report the preference as unsupported, never as a substitution."""
        return GeneratedKeySuggestion(
            mechanism=GeneratedMechanism.NONE,
            origin=GeneratedKeyOrigin.ABSENT,
            action=GeneratedKeyAction.UNSUPPORTED,
            options=option_reports(request.options, {}, request.preference.value),
            alternatives=alternatives,
            reason=reason,
        )
