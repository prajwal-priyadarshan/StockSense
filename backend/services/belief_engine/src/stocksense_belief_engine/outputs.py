"""Where the engine's beliefs go: the ledger, the projection, the Redis hot copy and the bus."""

from __future__ import annotations

import hashlib
from datetime import date, datetime

from stocksense_agents.skeptic import Challenge
from stocksense_data_access.belief_hot_copy import BeliefHotCopy
from stocksense_data_access.belief_repo import BeliefRepository, BeliefRow, EvidenceRow
from stocksense_domain import Scenario
from stocksense_events import EventProducer
from stocksense_quant.forecaster import forecast_id_for
from stocksense_schemas import BeliefUpdatedPayload

from stocksense_belief_engine.service import challenge_id_for  # noqa: F401 - re-exported
from stocksense_belief_engine.state import LiveBelief, LiveEvidence

BELIEF_MODEL = "belief_v1"


def _challenge_dict(c: Challenge) -> dict[str, object]:
    return {
        "check": c.check,
        "action": c.action,
        "target_keys": list(c.target_keys),
        "factor": c.factor,
    }


class LedgerOutputs:
    def __init__(
        self,
        repo: BeliefRepository,
        hot_copy: BeliefHotCopy,
        producer: EventProducer,
    ) -> None:
        self._repo = repo
        self._hot = hot_copy
        self._producer = producer

    async def write(self, belief: LiveBelief, computed_at: datetime) -> None:
        result = belief.result
        top_keys = [[key, weight] for key, weight in result.top_keys()]
        challenges = [_challenge_dict(c) for c in belief.challenges]
        row = BeliefRow(
            belief_id=hashlib.sha256(f"live|{belief.version}".encode()).hexdigest()[:32],
            forecast_id=forecast_id_for(belief.symbol, belief.as_of, belief.horizon, BELIEF_MODEL),
            symbol=belief.symbol,
            horizon=belief.horizon,
            issue_date=belief.as_of,
            tau=result.tau,
            lr_table_version=belief.lr_table_version,
            prior={s.value: result.prior[s] for s in Scenario},
            raw={s.value: result.raw[s] for s in Scenario},
            raw_by_source={
                src: {s.value: parts[s] for s in Scenario}
                for src, parts in result.raw_by_source.items()
            },
            probabilities=belief.probabilities,
            total_weight=result.total_weight,
            top_keys=top_keys,
            no_edge=belief.no_edge,
            no_edge_reasons=list(belief.no_edge_reasons),
            known_time=computed_at,
            challenges=challenges,
            live=True,
            version=belief.version,
        )
        await self._repo.insert_belief(row)
        await self._repo.upsert_belief_state(
            {
                "symbol": belief.symbol,
                "horizon": belief.horizon,
                "as_of": belief.as_of,
                "probabilities": belief.probabilities,
                "total_weight": result.total_weight,
                "top_keys": top_keys,
                "no_edge": belief.no_edge,
                "no_edge_reasons": list(belief.no_edge_reasons),
                "lr_table_version": belief.lr_table_version,
                "tau": result.tau,
                "version": belief.version,
                "computed_at": computed_at,
            }
        )
        await self._hot.set_belief(
            belief.symbol,
            belief.horizon,
            {
                "symbol": belief.symbol,
                "horizon": belief.horizon,
                "issue_date": belief.as_of,
                "probabilities": belief.probabilities,
                "total_weight": result.total_weight,
                "top_keys": top_keys,
                "no_edge": belief.no_edge,
                "no_edge_reasons": list(belief.no_edge_reasons),
                "challenges": challenges,
            },
        )

    async def announce(self, belief: LiveBelief, computed_at: datetime) -> None:
        result = belief.result
        await self._producer.publish(
            "belief.updated",
            BeliefUpdatedPayload(
                symbol=belief.symbol,
                horizon=belief.horizon,
                as_of=belief.as_of,
                probabilities=belief.probabilities,
                total_weight=result.total_weight,
                top_keys=[[key, weight] for key, weight in result.top_keys()],
                no_edge=belief.no_edge,
                no_edge_reasons=list(belief.no_edge_reasons),
                lr_table_version=belief.lr_table_version,
                tau=result.tau,
                version=belief.version,
                computed_at=computed_at,
                challenge_checks=sorted({c.check for c in belief.challenges}),
            ),
            symbol=belief.symbol,
        )

    async def write_challenge(
        self, symbol: str, challenge_id: str, challenge: Challenge, as_of: date, at: datetime
    ) -> None:
        await self._repo.insert_challenges(
            [
                {
                    "challenge_id": challenge_id,
                    "symbol": symbol,
                    "as_of": as_of,
                    "check_name": challenge.check,
                    "action": challenge.action,
                    "target_keys": list(challenge.target_keys),
                    "factor": challenge.factor,
                    "raised_at": at,
                }
            ]
        )

    async def sync_evidence(self, evidence: list[LiveEvidence]) -> None:
        await self._repo.replace_active_evidence(
            [
                EvidenceRow(
                    evidence_id=ev.evidence_id,
                    symbol=ev.symbol,
                    evidence_key=ev.key,
                    evidence_type=ev.evidence_type,
                    strength=ev.strength,
                    source=ev.source,
                    cluster_id=ev.cluster_id,
                    valid_date=ev.valid_date,
                    known_time=ev.known_time,
                    half_life_sessions=ev.half_life_sessions,
                )
                for ev in evidence
            ]
        )
