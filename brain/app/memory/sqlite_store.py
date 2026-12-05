"""SQLite persistente para episódios, descobertas, crenças e locais conhecidos."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

import aiosqlite
from pydantic import ValidationError

from app.config import get_settings
from app.cognition.plans import StrategicPlan, StrategicPlanHistoryEntry
from app.memory.models import (
    BeliefStatus,
    HypothesisRecord,
    KnownLocationRecord,
    MemoryRecord,
    MemoryType,
    StoredDiscovery,
    SpatialPlaceRecord,
)
from app.memory.learning import (
    LearningObservation, classify_cycle, confidence_state,
    derive_procedural_observation, derive_semantic_observation,
)
from app.behavior.profile import (
    BehaviorEvidence, BehaviorProfile, apply_evidence, neutral_profile,
)
from app.providers.base import RealExecutionBlocked
from app.providers.endpoints import canonicalize_nvidia_endpoint
from app.simulation.biology import BiologicalTransition, BiologyState
from app.simulation.biology_v2 import BiologyStateV2, BiologyTransitionV2
from app.security.local_authorization import AuthorizationScope, LocalOperatorApproval
from app.schemas.contracts import (
    ActionExecutionResult,
    ActionStatus,
    DiscoveredProperty,
    Discovery,
    EnvironmentEvent,
    ObjectReference,
    PerceivedObject,
    PerceptibleWorldState,
    WorldPosition,
)

logger = logging.getLogger(__name__)
MAX_QUERY_LIMIT = 500
CURRENT_SCHEMA_VERSION = 21


def _biological_transition(data: dict[str, Any]) -> BiologicalTransition | BiologyTransitionV2:
    if data.get("contract_version") == 2:
        return BiologyTransitionV2.from_dict(data)
    return BiologicalTransition.model_validate(data)


class MemoryStoreError(RuntimeError):
    """Base error for recoverable persistence failures."""


class PersistentRealBudgetExceeded(MemoryStoreError):
    """An authorized real operation reached a configured limit before transport."""

    def __init__(self, limit: str) -> None:
        self.limit = limit
        super().__init__("Persistent real operation budget exhausted before transport.")


class DatabaseCorruptionError(MemoryStoreError):
    """Database cannot be checked or queried; stored data is left untouched."""


class UnsupportedSchemaVersion(MemoryStoreError):
    """The database was created by a newer application version."""


class InvalidMemoryRecord(MemoryStoreError):
    """A result does not contain enough perceptible evidence to persist safely."""


_MIGRATIONS: dict[int, tuple[str, ...]] = {
    1: (
        """CREATE TABLE schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )""",
        """CREATE TABLE agents (
            agent_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE simulation_sessions (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            metadata_json TEXT NOT NULL,
            UNIQUE(session_id, agent_id),
            FOREIGN KEY(agent_id) REFERENCES agents(agent_id)
        )""",
        """CREATE TABLE action_events (
            session_id TEXT NOT NULL,
            event_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            action_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('observation','inspection','approach','wait')),
            status TEXT NOT NULL CHECK (status = 'succeeded'),
            tick INTEGER NOT NULL CHECK (tick >= 0),
            object_id TEXT,
            occurred_at TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            PRIMARY KEY(session_id, event_id),
            FOREIGN KEY(session_id, agent_id)
                REFERENCES simulation_sessions(session_id, agent_id)
        )""",
        """CREATE INDEX idx_action_events_agent_time
            ON action_events(agent_id, occurred_at DESC)""",
        """CREATE TABLE discoveries (
            session_id TEXT NOT NULL,
            discovery_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            source_event_id TEXT NOT NULL,
            object_id TEXT NOT NULL,
            property_key TEXT NOT NULL,
            property_value TEXT NOT NULL,
            description TEXT NOT NULL,
            tick INTEGER NOT NULL CHECK (tick >= 0),
            discovered_at TEXT NOT NULL,
            PRIMARY KEY(session_id, discovery_id),
            FOREIGN KEY(session_id, agent_id)
                REFERENCES simulation_sessions(session_id, agent_id),
            FOREIGN KEY(session_id, source_event_id)
                REFERENCES action_events(session_id, event_id)
        )""",
        """CREATE INDEX idx_discoveries_agent_object
            ON discoveries(agent_id, object_id, discovered_at DESC)""",
        """CREATE TABLE memories (
            memory_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            memory_type TEXT NOT NULL CHECK (
                memory_type IN ('episodic','semantic','spatial','hypothesis')
            ),
            content TEXT NOT NULL,
            object_id TEXT,
            evidence_event_id TEXT,
            evidence_discovery_id TEXT,
            confidence REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
            is_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (is_confirmed IN (0,1)),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(memory_id, agent_id),
            FOREIGN KEY(session_id, agent_id)
                REFERENCES simulation_sessions(session_id, agent_id),
            FOREIGN KEY(session_id, evidence_event_id)
                REFERENCES action_events(session_id, event_id),
            FOREIGN KEY(session_id, evidence_discovery_id)
                REFERENCES discoveries(session_id, discovery_id)
        )""",
        """CREATE INDEX idx_memories_agent_type_time
            ON memories(agent_id, memory_type, created_at DESC)""",
        """CREATE TABLE beliefs (
            memory_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending','confirmed','rejected')),
            evidence_event_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(memory_id, agent_id) REFERENCES memories(memory_id, agent_id),
            FOREIGN KEY(session_id, agent_id)
                REFERENCES simulation_sessions(session_id, agent_id),
            FOREIGN KEY(session_id, evidence_event_id)
                REFERENCES action_events(session_id, event_id)
        )""",
        """CREATE INDEX idx_beliefs_agent_status_time
            ON beliefs(agent_id, status, created_at DESC)""",
        """CREATE TABLE known_locations (
            agent_id TEXT NOT NULL,
            object_id TEXT NOT NULL,
            estimated_x REAL NOT NULL,
            estimated_y REAL NOT NULL,
            uncertainty_m REAL NOT NULL CHECK (uncertainty_m >= 0),
            session_id TEXT NOT NULL,
            evidence_event_id TEXT,
            source_cycle_id TEXT,
            observed_at TEXT NOT NULL,
            PRIMARY KEY(agent_id, object_id),
            FOREIGN KEY(session_id, agent_id)
                REFERENCES simulation_sessions(session_id, agent_id),
            FOREIGN KEY(session_id, evidence_event_id)
                REFERENCES action_events(session_id, event_id)
        )""",
    ),
    2: (
        """CREATE TABLE cognitive_cycles (
            cycle_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, session_id TEXT NOT NULL,
            started_at TEXT NOT NULL, completed_at TEXT, status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            FOREIGN KEY(session_id, agent_id) REFERENCES simulation_sessions(session_id, agent_id)
        )""",
        "CREATE INDEX idx_cycles_agent_time ON cognitive_cycles(agent_id, started_at DESC)",
        """CREATE TABLE cognitive_goals (
            agent_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, objective TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(session_id, agent_id) REFERENCES simulation_sessions(session_id, agent_id)
        )""",
    ),
    3: (
        "ALTER TABLE action_events ADD COLUMN cycle_id TEXT REFERENCES cognitive_cycles(cycle_id)",
        "CREATE INDEX idx_action_events_cycle ON action_events(cycle_id)",
    ),
    4: (
        """CREATE TABLE experiment_budgets (
            experiment_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            max_calls INTEGER NOT NULL CHECK (max_calls BETWEEN 1 AND 3),
            calls_reserved INTEGER NOT NULL DEFAULT 0 CHECK (calls_reserved BETWEEN 0 AND max_calls),
            status TEXT NOT NULL CHECK (status IN ('active','finished','aborted')),
            created_at TEXT NOT NULL,
            finished_at TEXT,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        """CREATE TABLE experiment_call_attempts (
            experiment_id TEXT NOT NULL,
            ordinal INTEGER NOT NULL,
            session_id TEXT NOT NULL,
            cycle_id TEXT,
            reserved_at TEXT NOT NULL,
            completed_at TEXT,
            outcome TEXT NOT NULL CHECK (outcome IN ('reserved','succeeded','failed','invalid_response')),
            latency_ms REAL,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            total_tokens INTEGER,
            PRIMARY KEY(experiment_id,ordinal),
            FOREIGN KEY(experiment_id) REFERENCES experiment_budgets(experiment_id)
        )""",
        "ALTER TABLE cognitive_cycles ADD COLUMN experiment_id TEXT REFERENCES experiment_budgets(experiment_id)",
        "CREATE INDEX idx_cycles_experiment ON cognitive_cycles(experiment_id,started_at)",
    ),
    5: (
        "ALTER TABLE experiment_call_attempts ADD COLUMN finish_reason TEXT",
        "ALTER TABLE experiment_call_attempts ADD COLUMN validation_error_type TEXT",
        "ALTER TABLE experiment_call_attempts ADD COLUMN validation_fields_json TEXT NOT NULL DEFAULT '[]'",
        "ALTER TABLE experiment_call_attempts ADD COLUMN response_length INTEGER",
        "ALTER TABLE experiment_call_attempts ADD COLUMN error_type TEXT",
    ),
    6: (
        (
            "ALTER TABLE experiment_budgets ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'legacy' "
            "CHECK(execution_mode IN ('legacy','mock','real'))"
        ),
        (
            "ALTER TABLE experiment_budgets ADD COLUMN max_cycles INTEGER NOT NULL DEFAULT 3 "
            "CHECK(max_cycles BETWEEN 1 AND 20)"
        ),
        (
            "ALTER TABLE experiment_budgets ADD COLUMN authorization_state TEXT NOT NULL "
            "DEFAULT 'not_required' CHECK(authorization_state IN "
            "('blocked','authorized','revoked','not_required'))"
        ),
        "ALTER TABLE experiment_budgets ADD COLUMN authorization_id TEXT",
        "ALTER TABLE experiment_budgets ADD COLUMN authorized_by TEXT",
        "ALTER TABLE experiment_budgets ADD COLUMN authorized_at TEXT",
        "ALTER TABLE experiment_budgets ADD COLUMN authorized_model TEXT",
        "ALTER TABLE experiment_budgets ADD COLUMN authorized_base_url TEXT",
        (
            "ALTER TABLE experiment_budgets ADD COLUMN execution_state TEXT NOT NULL "
            "DEFAULT 'not_supervised' CHECK(execution_state IN "
            "('not_supervised','prepared','running','completed','stopped','aborted'))"
        ),
        "ALTER TABLE experiment_budgets ADD COLUMN stop_reason TEXT",
        "ALTER TABLE experiment_budgets ADD COLUMN execution_owner TEXT",
    ),
    # v6 databases existed both with and without execution_owner. v7 records
    # that structural repair as a formal, transactional migration.
    7: (),
    8: (
        """CREATE TABLE biological_events (
            session_id TEXT NOT NULL,
            event_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            cycle_id TEXT,
            action_id TEXT NOT NULL,
            tick INTEGER NOT NULL CHECK (tick >= 0),
            kind TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            PRIMARY KEY(session_id,event_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "CREATE INDEX idx_biological_events_session_time ON biological_events(agent_id,session_id,occurred_at)",
    ),
    9: (
        "ALTER TABLE cognitive_goals ADD COLUMN goal_id TEXT",
        "ALTER TABLE cognitive_goals ADD COLUMN goal_type TEXT NOT NULL DEFAULT 'external' CHECK(goal_type IN ('external','hydration','feeding','rest','exploration'))",
        "ALTER TABLE cognitive_goals ADD COLUMN origin TEXT NOT NULL DEFAULT 'external' CHECK(origin IN ('external','internal'))",
        "ALTER TABLE cognitive_goals ADD COLUMN intensity REAL NOT NULL DEFAULT 50 CHECK(intensity BETWEEN 0 AND 100)",
        "ALTER TABLE cognitive_goals ADD COLUMN priority REAL NOT NULL DEFAULT 50 CHECK(priority BETWEEN 0 AND 100)",
        "ALTER TABLE cognitive_goals ADD COLUMN lifecycle TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle IN ('candidate','active','suspended','completed','abandoned'))",
        "ALTER TABLE cognitive_goals ADD COLUMN satisfaction_json TEXT NOT NULL DEFAULT '{}'",
        "ALTER TABLE cognitive_goals ADD COLUMN last_evidence_json TEXT NOT NULL DEFAULT '{}'",
        "ALTER TABLE cognitive_goals ADD COLUMN updated_tick INTEGER NOT NULL DEFAULT 0 CHECK(updated_tick >= 0)",
        "UPDATE cognitive_goals SET goal_id=lower(hex(randomblob(16))) WHERE goal_id IS NULL",
        """CREATE TABLE cognitive_goal_transitions (
            transition_id TEXT PRIMARY KEY,
            goal_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            goal_type TEXT NOT NULL CHECK(goal_type IN ('external','hydration','feeding','rest','exploration')),
            origin TEXT NOT NULL CHECK(origin IN ('external','internal')),
            objective TEXT NOT NULL,
            from_lifecycle TEXT CHECK(from_lifecycle IS NULL OR from_lifecycle IN ('candidate','active','suspended','completed','abandoned')),
            to_lifecycle TEXT NOT NULL CHECK(to_lifecycle IN ('candidate','active','suspended','completed','abandoned')),
            intensity REAL NOT NULL CHECK(intensity BETWEEN 0 AND 100),
            priority REAL NOT NULL CHECK(priority BETWEEN 0 AND 100),
            reason TEXT NOT NULL,
            satisfaction_json TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            tick INTEGER NOT NULL CHECK(tick >= 0),
            occurred_at TEXT NOT NULL,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "CREATE INDEX idx_cognitive_goal_transitions_session ON cognitive_goal_transitions(agent_id,session_id,occurred_at DESC)",
        "CREATE INDEX idx_cognitive_goal_transitions_goal ON cognitive_goal_transitions(goal_id,occurred_at DESC)",
    ),
    10: (
        """CREATE TABLE learned_knowledge (
            knowledge_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            experiment_id TEXT NOT NULL,
            learning_scope_id TEXT NOT NULL,
            knowledge_type TEXT NOT NULL CHECK(knowledge_type IN ('semantic','procedural')),
            topic TEXT NOT NULL CHECK(topic IN ('hydration','feeding','rest','access')),
            fingerprint TEXT NOT NULL,
            subject TEXT NOT NULL,
            predicate TEXT NOT NULL,
            object_value TEXT NOT NULL,
            statement TEXT NOT NULL,
            applicability_json TEXT NOT NULL,
            expected_result_json TEXT NOT NULL,
            support_count INTEGER NOT NULL DEFAULT 0 CHECK(support_count >= 0),
            contradiction_count INTEGER NOT NULL DEFAULT 0 CHECK(contradiction_count >= 0),
            confidence_score REAL NOT NULL CHECK(confidence_score BETWEEN 0 AND 1),
            confidence_label TEXT NOT NULL CHECK(confidence_label IN ('insufficient','low','moderate','high')),
            validity_state TEXT NOT NULL CHECK(validity_state IN ('insufficient','uncertain','supported')),
            first_cycle_id TEXT NOT NULL,
            last_cycle_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(agent_id,experiment_id,learning_scope_id,fingerprint),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id),
            FOREIGN KEY(first_cycle_id) REFERENCES cognitive_cycles(cycle_id),
            FOREIGN KEY(last_cycle_id) REFERENCES cognitive_cycles(cycle_id)
        )""",
        "CREATE INDEX idx_learned_knowledge_scope ON learned_knowledge(agent_id,experiment_id,learning_scope_id,knowledge_type,updated_at DESC)",
        """CREATE TABLE learning_evidence (
            evidence_id TEXT PRIMARY KEY,
            knowledge_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            experiment_id TEXT NOT NULL,
            cycle_id TEXT NOT NULL,
            action_id TEXT,
            polarity TEXT NOT NULL CHECK(polarity IN ('support','contradiction')),
            source_cycle_ids_json TEXT NOT NULL,
            state_before_json TEXT NOT NULL,
            action_effects_json TEXT NOT NULL,
            metabolic_effects_json TEXT NOT NULL,
            state_after_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(agent_id,experiment_id,cycle_id,knowledge_id),
            FOREIGN KEY(knowledge_id) REFERENCES learned_knowledge(knowledge_id),
            FOREIGN KEY(cycle_id) REFERENCES cognitive_cycles(cycle_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "CREATE INDEX idx_learning_evidence_knowledge ON learning_evidence(knowledge_id,created_at DESC)",
    ),
    11: (
        """CREATE TABLE spatial_places (
            agent_id TEXT NOT NULL,
            environment_id TEXT NOT NULL,
            object_id TEXT NOT NULL,
            object_kind TEXT NOT NULL,
            estimated_x REAL NOT NULL,
            estimated_y REAL NOT NULL,
            uncertainty_m REAL NOT NULL CHECK(uncertainty_m >= 0),
            first_observed_tick INTEGER NOT NULL CHECK(first_observed_tick >= 0),
            last_observed_tick INTEGER NOT NULL CHECK(last_observed_tick >= first_observed_tick),
            observation_count INTEGER NOT NULL CHECK(observation_count >= 1),
            known_state_json TEXT NOT NULL,
            availability INTEGER CHECK(availability IS NULL OR availability IN (0,1)),
            session_id TEXT NOT NULL,
            evidence_event_id TEXT,
            source_cycle_id TEXT,
            observed_at TEXT NOT NULL,
            PRIMARY KEY(agent_id,environment_id,object_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id),
            FOREIGN KEY(session_id,evidence_event_id) REFERENCES action_events(session_id,event_id),
            FOREIGN KEY(source_cycle_id) REFERENCES cognitive_cycles(cycle_id)
        )""",
        "CREATE INDEX idx_spatial_places_scope ON spatial_places(agent_id,environment_id,last_observed_tick DESC)",
        """CREATE TABLE spatial_observations (
            observation_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            environment_id TEXT NOT NULL,
            object_id TEXT NOT NULL,
            observation_kind TEXT NOT NULL CHECK(observation_kind IN ('visited','object')),
            object_kind TEXT NOT NULL,
            x REAL NOT NULL,
            y REAL NOT NULL,
            observed_tick INTEGER NOT NULL CHECK(observed_tick >= 0),
            known_state_json TEXT NOT NULL,
            availability INTEGER CHECK(availability IS NULL OR availability IN (0,1)),
            session_id TEXT NOT NULL,
            evidence_event_id TEXT,
            source_cycle_id TEXT,
            observation_key TEXT NOT NULL UNIQUE,
            observed_at TEXT NOT NULL,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id),
            FOREIGN KEY(session_id,evidence_event_id) REFERENCES action_events(session_id,event_id),
            FOREIGN KEY(source_cycle_id) REFERENCES cognitive_cycles(cycle_id)
        )""",
        "CREATE INDEX idx_spatial_observations_scope ON spatial_observations(agent_id,environment_id,observed_tick DESC)",
    ),
    12: (
        """CREATE TABLE spatial_places_scoped (
            agent_id TEXT NOT NULL,
            environment_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            object_id TEXT NOT NULL,
            object_kind TEXT NOT NULL,
            estimated_x REAL NOT NULL,
            estimated_y REAL NOT NULL,
            uncertainty_m REAL NOT NULL CHECK(uncertainty_m >= 0),
            first_observed_tick INTEGER NOT NULL CHECK(first_observed_tick >= 0),
            last_observed_tick INTEGER NOT NULL CHECK(last_observed_tick >= first_observed_tick),
            observation_count INTEGER NOT NULL CHECK(observation_count >= 1),
            known_state_json TEXT NOT NULL,
            availability INTEGER CHECK(availability IS NULL OR availability IN (0,1)),
            evidence_event_id TEXT,
            source_cycle_id TEXT,
            observed_at TEXT NOT NULL,
            PRIMARY KEY(agent_id,environment_id,session_id,object_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id),
            FOREIGN KEY(session_id,evidence_event_id) REFERENCES action_events(session_id,event_id),
            FOREIGN KEY(source_cycle_id) REFERENCES cognitive_cycles(cycle_id)
        )""",
        "CREATE INDEX idx_spatial_places_scoped_scope ON spatial_places_scoped(agent_id,environment_id,session_id)",
    ),
    13: (
        """CREATE TABLE behavior_profiles (
            profile_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            experiment_id TEXT NOT NULL,
            scope_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            profile_json TEXT NOT NULL CHECK(json_valid(profile_json)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(agent_id,experiment_id,scope_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        """CREATE TABLE behavior_processed_experiences (
            profile_id TEXT NOT NULL,
            experience_id TEXT NOT NULL,
            trait TEXT NOT NULL CHECK(trait IN ('curiosity','caution','persistence','familiarity','flexibility')),
            processed_at TEXT NOT NULL,
            PRIMARY KEY(profile_id,experience_id,trait),
            FOREIGN KEY(profile_id) REFERENCES behavior_profiles(profile_id)
        )""",
        """CREATE TABLE behavior_processed_cycles (
            profile_id TEXT NOT NULL,
            cycle_id TEXT NOT NULL,
            processed_at TEXT NOT NULL,
            PRIMARY KEY(profile_id,cycle_id),
            FOREIGN KEY(profile_id) REFERENCES behavior_profiles(profile_id),
            FOREIGN KEY(cycle_id) REFERENCES cognitive_cycles(cycle_id)
        )""",
        """CREATE TABLE behavior_adjustments (
            adjustment_id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            experience_id TEXT NOT NULL,
            trait TEXT NOT NULL CHECK(trait IN ('curiosity','caution','persistence','familiarity','flexibility')),
            before_value REAL NOT NULL CHECK(before_value BETWEEN 0 AND 100),
            after_value REAL NOT NULL CHECK(after_value BETWEEN 0 AND 100),
            rationale TEXT NOT NULL,
            evidence_json TEXT NOT NULL CHECK(json_valid(evidence_json)),
            tick INTEGER NOT NULL CHECK(tick >= 0),
            created_at TEXT NOT NULL,
            UNIQUE(profile_id,experience_id,trait),
            FOREIGN KEY(profile_id) REFERENCES behavior_profiles(profile_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "CREATE INDEX idx_behavior_adjustments_profile ON behavior_adjustments(profile_id,created_at DESC)",
    ),
    14: (
        """CREATE TABLE simulation_clocks (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            environment_id TEXT NOT NULL,
            contract_version INTEGER NOT NULL CHECK(contract_version >= 1),
            revision INTEGER NOT NULL CHECK(revision >= 0),
            elapsed_us INTEGER NOT NULL CHECK(elapsed_us >= 0),
            last_action_id TEXT,
            last_cycle_id TEXT,
            last_action_duration_us INTEGER NOT NULL CHECK(last_action_duration_us >= 0),
            state_json TEXT NOT NULL CHECK(json_valid(state_json)),
            updated_at TEXT NOT NULL,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        """CREATE TABLE simulation_time_advances (
            session_id TEXT NOT NULL,
            action_id TEXT NOT NULL,
            cycle_id TEXT NOT NULL UNIQUE,
            elapsed_before_us INTEGER NOT NULL CHECK(elapsed_before_us >= 0),
            duration_us INTEGER NOT NULL CHECK(duration_us >= 0),
            elapsed_after_us INTEGER NOT NULL CHECK(elapsed_after_us >= elapsed_before_us),
            committed_at TEXT NOT NULL,
            PRIMARY KEY(session_id,action_id),
            FOREIGN KEY(session_id) REFERENCES simulation_clocks(session_id),
            FOREIGN KEY(cycle_id) REFERENCES cognitive_cycles(cycle_id)
        )""",
    ),
    15: (
        """CREATE TABLE world_checkpoints (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            environment_id TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            world_content_hash TEXT NOT NULL,
            payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
            revision INTEGER NOT NULL CHECK(revision >= 0),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
    ),
    16: (
        """CREATE TABLE persistent_execution_budgets (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            max_cycles INTEGER NOT NULL CHECK(max_cycles BETWEEN 1 AND 1000000),
            cycles_reserved INTEGER NOT NULL DEFAULT 0 CHECK(cycles_reserved BETWEEN 0 AND max_cycles),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        """INSERT INTO persistent_execution_budgets(session_id,agent_id,max_cycles,cycles_reserved)
        SELECT w.session_id,w.agent_id,100000,
            MIN(100000,(SELECT COUNT(*) FROM cognitive_cycles c
                        WHERE c.session_id=w.session_id AND c.agent_id=w.agent_id))
        FROM world_checkpoints w
        JOIN simulation_sessions s ON s.session_id=w.session_id AND s.agent_id=w.agent_id""",
    ),
    17: (
        """CREATE TABLE strategic_plans (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            revision INTEGER NOT NULL CHECK(revision >= 1),
            status TEXT NOT NULL CHECK(status IN ('active','completed','interrupted')),
            payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
            updated_at TEXT NOT NULL,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        """CREATE TABLE strategic_plan_history (
            session_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            revision INTEGER NOT NULL CHECK(revision >= 1),
            plan_id TEXT NOT NULL,
            payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
            created_at TEXT NOT NULL,
            PRIMARY KEY(session_id,revision),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "CREATE INDEX idx_strategic_plan_history_agent ON strategic_plan_history(agent_id,session_id,revision DESC)",
    ),
    18: (
        "ALTER TABLE strategic_plans RENAME TO strategic_plans_v17",
        """CREATE TABLE strategic_plans (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            revision INTEGER NOT NULL CHECK(revision >= 1),
            status TEXT NOT NULL CHECK(status IN ('active','completed','failed','cancelled','interrupted')),
            payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
            updated_at TEXT NOT NULL,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "INSERT INTO strategic_plans SELECT * FROM strategic_plans_v17",
        "DROP TABLE strategic_plans_v17",
    ),
    19: (
        """CREATE TABLE persistent_inference_budgets (
            session_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            max_inferences INTEGER NOT NULL CHECK(max_inferences BETWEEN 1 AND 1000000),
            reservations INTEGER NOT NULL DEFAULT 0 CHECK(reservations BETWEEN 0 AND max_inferences),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        # Legacy cycles are a conservative inference estimate because historical inference counts were not tracked.
        """INSERT INTO persistent_inference_budgets(session_id,agent_id,max_inferences,reservations)
        SELECT b.session_id,b.agent_id,10000,MIN(b.cycles_reserved,10000)
        FROM persistent_execution_budgets b
        JOIN world_checkpoints w ON w.session_id=b.session_id AND w.agent_id=b.agent_id""",
    ),
    20: (
        """CREATE TABLE persistent_real_operations (
            operation_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            environment_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            scope_json TEXT NOT NULL CHECK(json_valid(scope_json)),
            scope_hash TEXT NOT NULL,
            max_calls INTEGER NOT NULL CHECK(max_calls BETWEEN 1 AND 10000),
            calls_reserved INTEGER NOT NULL DEFAULT 0 CHECK(calls_reserved BETWEEN 0 AND max_calls),
            max_tokens INTEGER NOT NULL CHECK(max_tokens > 0),
            max_output_tokens INTEGER NOT NULL CHECK(max_output_tokens BETWEEN 1 AND 2048),
            tokens_reserved INTEGER NOT NULL DEFAULT 0 CHECK(tokens_reserved >= 0),
            tokens_reported INTEGER NOT NULL DEFAULT 0 CHECK(tokens_reported >= 0),
            max_real_seconds INTEGER NOT NULL CHECK(max_real_seconds BETWEEN 1 AND 3600),
            active_real_seconds REAL NOT NULL DEFAULT 0 CHECK(active_real_seconds >= 0),
            started_epoch REAL,
            max_simulation_us INTEGER NOT NULL CHECK(max_simulation_us BETWEEN 1 AND 604800000000),
            simulation_start_us INTEGER,
            max_actions INTEGER NOT NULL CHECK(max_actions BETWEEN 1 AND 10000),
            actions_reserved INTEGER NOT NULL DEFAULT 0 CHECK(actions_reserved BETWEEN 0 AND max_actions),
            max_consecutive_failures INTEGER NOT NULL CHECK(max_consecutive_failures BETWEEN 1 AND 5),
            status TEXT NOT NULL CHECK(status IN ('prepared','authorized','running','paused','completed','limit_reached','failed','interrupted','cancelled')),
            operator_id TEXT,
            created_at TEXT NOT NULL,
            authorized_at TEXT,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        """CREATE UNIQUE INDEX idx_persistent_real_one_active ON persistent_real_operations((1))
           WHERE status IN ('prepared','authorized','running','paused')""",
        """CREATE TABLE persistent_real_attempts (
            operation_id TEXT NOT NULL,
            ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
            cycle_id TEXT NOT NULL,
            token_reservation INTEGER NOT NULL CHECK(token_reservation > 0),
            reported_tokens INTEGER CHECK(reported_tokens IS NULL OR reported_tokens >= 0),
            outcome TEXT NOT NULL CHECK(outcome IN ('reserved','succeeded','failed','invalid_response')),
            created_at TEXT NOT NULL,
            completed_at TEXT,
            PRIMARY KEY(operation_id,ordinal),
            UNIQUE(operation_id,cycle_id),
            FOREIGN KEY(operation_id) REFERENCES persistent_real_operations(operation_id)
        )""",
    ),
    21: (
        """CREATE TABLE existence_lifecycle_events (
            session_id TEXT NOT NULL,
            transition_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            tick INTEGER NOT NULL CHECK(tick >= 0),
            elapsed_before_us INTEGER NOT NULL CHECK(elapsed_before_us >= 0),
            duration_us INTEGER NOT NULL CHECK(duration_us > 0),
            elapsed_after_us INTEGER NOT NULL CHECK(elapsed_after_us = elapsed_before_us + duration_us),
            world_revision INTEGER NOT NULL CHECK(world_revision >= 0),
            payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
            occurred_at TEXT NOT NULL,
            PRIMARY KEY(session_id,transition_id),
            FOREIGN KEY(session_id,agent_id) REFERENCES simulation_sessions(session_id,agent_id)
        )""",
        "CREATE INDEX idx_existence_lifecycle_time ON existence_lifecycle_events(agent_id,session_id,occurred_at)",
    ),
}


class SQLiteMemoryStore:
    """Single-agent SQLite store; queries always scope to its stable agent_id."""

    def __init__(
        self,
        connection: aiosqlite.Connection,
        *,
        database_path: str,
        agent_id: str,
        session_id: str,
        learning_continuity_id: str | None = None,
        resume_session: bool = False,
    ) -> str | None:
        self._db = connection
        self.database_path = database_path
        self.agent_id = agent_id
        self.session_id = session_id
        self.learning_continuity_id = learning_continuity_id
        self.resume_session = resume_session
        self._closed = False
        self._session_created = False
        import asyncio

        self._lock = asyncio.Lock()

    @classmethod
    async def open(
        cls,
        database_path: str | Path | None = None,
        *,
        agent_id: str = "fox-01",
        display_name: str = "Raposa",
        session_id: str | None = None,
        learning_continuity_id: str | None = None,
        resume_session: bool = False,
    ) -> "SQLiteMemoryStore":
        configured_path = database_path or get_settings().memory_db_path
        db_path = str(configured_path)
        if db_path != ":memory:":
            path = Path(db_path)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                logger.error("SQLite directory creation failed (type=%s).", type(exc).__name__)
                raise MemoryStoreError("SQLite database directory is unavailable.") from None
            db_path = str(path)
        active_session_id = session_id or uuid4().hex
        if (not agent_id.strip() or not display_name.strip()
                or (learning_continuity_id is not None
                    and (not learning_continuity_id.strip() or len(learning_continuity_id) > 128))):
            raise ValueError("agent_id and display_name must be nonempty")
        try:
            connection = await aiosqlite.connect(db_path, isolation_level=None)
        except (aiosqlite.Error, OSError) as exc:
            logger.error("SQLite connection failed (type=%s).", type(exc).__name__)
            raise MemoryStoreError("SQLite database could not be opened.") from None
        connection.row_factory = aiosqlite.Row
        store = cls(
            connection,
            database_path=db_path,
            agent_id=agent_id,
            session_id=active_session_id,
            learning_continuity_id=learning_continuity_id,
            resume_session=resume_session,
        )
        try:
            await store._configure()
            await store._migrate()
            await store._quick_check()
            await store._start_agent_and_session(display_name)
        except MemoryStoreError:
            await connection.close()
            raise
        except (aiosqlite.Error, sqlite3.DatabaseError) as exc:
            logger.error("SQLite open failed (type=%s).", type(exc).__name__)
            await connection.close()
            raise DatabaseCorruptionError("SQLite database could not be opened safely.") from exc
        return store

    async def __aenter__(self) -> "SQLiteMemoryStore":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def schema_version(self) -> int:
        row = await self._fetchone("PRAGMA user_version", ())
        return int(row[0]) if row is not None else 0

    async def current_strategic_plan(self) -> dict[str, Any] | None:
        row = await self._fetchone(
            "SELECT payload_json FROM strategic_plans WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        return json.loads(row["payload_json"]) if row is not None else None

    async def save_strategic_plan(
        self, plan: StrategicPlan | dict[str, Any], *, replace_active: bool = False,
    ) -> dict[str, Any]:
        try:
            validated = StrategicPlan.model_validate(plan)
        except ValidationError as exc:
            raise ValueError("Strategic plan is invalid.") from exc
        return await self._save_strategic_plan_unlocked(validated, replace_active=replace_active)

    async def replace_strategic_plan(self, plan: StrategicPlan | dict[str, Any]) -> dict[str, Any]:
        return await self.save_strategic_plan(plan, replace_active=True)

    async def cancel_strategic_plan(self, *, tick: int, reason: str = "Cancelado pelo operador.") -> dict[str, Any]:
        if type(tick) is not int or tick < 0 or not reason.strip() or len(reason) > 300:
            raise ValueError("plan cancellation requires a tick and a short reason")
        async with self._transaction():
            current = await self._current_strategic_plan_unlocked()
            if current is None or current.status != "active":
                raise MemoryStoreError("There is no active strategic plan to cancel.")
            updated = current.model_copy(update={
                "status": "cancelled", "updated_tick": tick,
                "history": [*current.history, StrategicPlanHistoryEntry(
                    tick=tick, event="cancelled", index=current.index, details=reason,
                )][-100:],
            })
            return await self._write_strategic_plan_unlocked(updated)

    async def advance_strategic_plan(self, *, tick: int) -> dict[str, Any]:
        if type(tick) is not int or tick < 0:
            raise ValueError("tick must be a nonnegative integer")
        async with self._transaction():
            current = await self._current_strategic_plan_unlocked()
            if current is None or current.status != "active":
                raise MemoryStoreError("There is no active strategic plan to advance.")
            if current.actions_executed >= current.max_actions:
                raise MemoryStoreError("Strategic plan reached its action limit.")
            next_index = current.index + 1
            if next_index > len(current.actions):
                raise MemoryStoreError("Strategic plan has no remaining step.")
            status = "completed" if next_index == len(current.actions) else "active"
            event = "completed" if status == "completed" else "advanced"
            updated = current.model_copy(update={
                "index": next_index,
                "actions_executed": current.actions_executed + 1,
                "status": status,
                "updated_tick": tick,
                "history": [*current.history, StrategicPlanHistoryEntry(
                    tick=tick, event=event, index=next_index,
                )][-100:],
            })
            return await self._write_strategic_plan_unlocked(updated)

    async def _current_strategic_plan_unlocked(self) -> StrategicPlan | None:
        row = await self._fetchone_unlocked(
            "SELECT payload_json FROM strategic_plans WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        return StrategicPlan.model_validate_json(row["payload_json"]) if row is not None else None

    async def _save_strategic_plan_unlocked(
        self, plan: StrategicPlan, *, replace_active: bool = False,
    ) -> dict[str, Any]:
        async with self._transaction():
            return await self._write_strategic_plan_unlocked(plan, replace_active=replace_active)

    async def _write_strategic_plan_unlocked(
        self, plan: StrategicPlan, *, replace_active: bool = False,
    ) -> dict[str, Any]:
        """Write inside a caller-owned _transaction; usable by cycle-result commits."""
        current = await self._current_strategic_plan_unlocked()
        if current is not None:
            if current.plan_id != plan.plan_id and current.status == "active" and not replace_active:
                raise MemoryStoreError("Replacing an active strategic plan requires replace_active=True.")
            if current.plan_id == plan.plan_id:
                if plan.index < current.index or plan.actions_executed < current.actions_executed:
                    raise MemoryStoreError("Strategic plan progress cannot regress.")
                if plan.max_actions != current.max_actions or plan.actions != current.actions:
                    raise MemoryStoreError("An existing strategic plan definition is immutable.")
                if plan.updated_tick < current.updated_tick:
                    raise MemoryStoreError("Strategic plan ticks cannot regress.")
                if current.status != "active" and plan.status != current.status:
                    raise MemoryStoreError("A terminal strategic plan cannot be reactivated or changed.")
            revision_row = await self._fetchone_unlocked(
                "SELECT revision FROM strategic_plans WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            current_revision = int(revision_row["revision"])
            if plan.revision not in (0, current_revision):
                raise MemoryStoreError("Strategic plan revision is stale.")
            revision = current_revision + 1
            event = "replaced" if current.plan_id != plan.plan_id else (
                plan.status if plan.status != "active" and current.status == "active"
                else "advanced" if plan.index > current.index else "updated"
            )
        else:
            session = await self._fetchone_unlocked(
                "SELECT 1 FROM simulation_sessions WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if session is None:
                raise MemoryStoreError("Strategic plan session does not belong to this agent.")
            revision = 1
            event = "created"
        if not plan.history or plan.history[-1].event != event:
            plan = plan.model_copy(update={
                "history": [*plan.history, StrategicPlanHistoryEntry(
                    tick=plan.updated_tick, event=event, index=plan.index,
                )][-100:],
            })
        plan = StrategicPlan.model_validate({**plan.model_dump(), "revision": revision})
        payload = plan.model_dump(mode="json")
        encoded = _json(payload)
        await self._db.execute(
            """INSERT INTO strategic_plans(session_id,agent_id,plan_id,revision,status,payload_json,updated_at)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET
            agent_id=excluded.agent_id,plan_id=excluded.plan_id,revision=excluded.revision,
            status=excluded.status,payload_json=excluded.payload_json,updated_at=excluded.updated_at""",
            (self.session_id, self.agent_id, plan.plan_id, revision, plan.status, encoded, _now()),
        )
        await self._db.execute(
            "INSERT INTO strategic_plan_history(session_id,agent_id,revision,plan_id,payload_json,created_at) "
            "VALUES (?,?,?,?,?,?)",
            (self.session_id, self.agent_id, revision, plan.plan_id, encoded, _now()),
        )
        return payload

    @property
    def is_new_session(self) -> bool:
        return self._session_created

    async def activate_resumed_session(self) -> None:
        if not self.resume_session or self._session_created:
            raise MemoryStoreError("Explicit resume was not requested for this session.")
        async with self._transaction():
            checkpoint = await self._fetchone_unlocked(
                "SELECT 1 FROM world_checkpoints WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if checkpoint is None:
                raise MemoryStoreError("Session has no durable world checkpoint to resume.")
            await self._db.execute(
                "UPDATE simulation_sessions SET ended_at=NULL "
                "WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )

    async def initialize_simulation_clock(self, clock: Any) -> dict[str, Any] | None:
        """Create a clock only for a newly created session; never upgrade history implicitly."""
        from app.simulation.clock import SimulationClock

        if not isinstance(clock, SimulationClock) or clock.session_id != self.session_id:
            raise ValueError("simulation clock must belong to this session")
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if row is not None:
                if (row["environment_id"] != clock.environment_id
                        or row["contract_version"] != clock.temporal_contract_version):
                    raise MemoryStoreError("Persisted temporal contract/environment does not match this session.")
                return self._simulation_clock_record(row)
            if not self._session_created:
                return None
            state = clock.to_dict()
            await self._db.execute(
                """INSERT INTO simulation_clocks
                (session_id,agent_id,environment_id,contract_version,revision,elapsed_us,
                 last_action_id,last_cycle_id,last_action_duration_us,state_json,updated_at)
                VALUES (?,?,?,?,0,?,NULL,NULL,0,?,?)""",
                (self.session_id, self.agent_id, clock.environment_id,
                 clock.temporal_contract_version, clock.elapsed_us, _json(state), _now()),
            )
            row = await self._fetchone_unlocked(
                "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            assert row is not None
            return self._simulation_clock_record(row)

    async def initialize_persistent_existence(
        self, world: Any, clock: Any, max_cycles: int, max_inferences: int | None = None,
    ) -> dict[str, Any]:
        """Commit the initial clock, world checkpoint and execution budgets as one unit."""
        from app.simulation.clock import SimulationClock
        from app.simulation.world import SimulationWorld

        if not isinstance(world, SimulationWorld):
            raise ValueError("persistent existence requires a SimulationWorld")
        if (not isinstance(clock, SimulationClock) or clock.session_id != self.session_id
                or clock.environment_id != world.environment_id):
            raise ValueError("initial clock must match the world and session")
        if type(max_cycles) is not int or not 1 <= max_cycles <= 1_000_000:
            raise ValueError("persistent offline cycle budget must be between 1 and 1000000")
        if max_inferences is not None and (
            type(max_inferences) is not int or not 1 <= max_inferences <= 1_000_000
        ):
            raise ValueError("persistent inference budget must be between 1 and 1000000")
        payload = world.checkpoint_payload()
        if payload.get("environment_id") != world.environment_id:
            raise InvalidMemoryRecord("Initial checkpoint environment identity is inconsistent.")
        payload_json = _json(payload)
        content_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        async with self._transaction():
            if not self._session_created:
                raise MemoryStoreError("Initial persistent existence requires a new session.")
            existing = await self._fetchone_unlocked(
                "SELECT 1 FROM simulation_clocks WHERE session_id=? UNION ALL "
                "SELECT 1 FROM world_checkpoints WHERE session_id=? UNION ALL "
                "SELECT 1 FROM persistent_execution_budgets WHERE session_id=? UNION ALL "
                "SELECT 1 FROM persistent_inference_budgets WHERE session_id=? LIMIT 1",
                (self.session_id, self.session_id, self.session_id, self.session_id),
            )
            if existing is not None:
                raise MemoryStoreError("Persistent existence initialization already has durable state.")
            await self._db.execute(
                """INSERT INTO simulation_clocks
                (session_id,agent_id,environment_id,contract_version,revision,elapsed_us,
                 last_action_id,last_cycle_id,last_action_duration_us,state_json,updated_at)
                VALUES (?,?,?,?,0,?,NULL,NULL,0,?,?)""",
                (self.session_id, self.agent_id, clock.environment_id,
                 clock.temporal_contract_version, clock.elapsed_us, _json(clock.to_dict()), _now()),
            )
            await self._save_world_checkpoint_unlocked(
                payload, 0, world.content_fingerprint(),
            )
            await self._db.execute(
                "INSERT INTO persistent_execution_budgets "
                "(session_id,agent_id,max_cycles,cycles_reserved) VALUES (?,?,?,0)",
                (self.session_id, self.agent_id, max_cycles),
            )
            if max_inferences is not None:
                await self._db.execute(
                    "INSERT INTO persistent_inference_budgets "
                    "(session_id,agent_id,max_inferences,reservations) VALUES (?,?,?,0)",
                    (self.session_id, self.agent_id, max_inferences),
                )
            row = await self._fetchone_unlocked(
                "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            assert row is not None
            return self._simulation_clock_record(row)

    async def unresolved_cognitive_cycles(self) -> list[dict[str, str]]:
        rows = await self._fetchall(
            """SELECT cycle_id,status FROM cognitive_cycles
            WHERE agent_id=? AND session_id=? AND status IN ('started','execution_started')
            ORDER BY started_at,cycle_id""",
            (self.agent_id, self.session_id),
        )
        return [{"cycle_id": row["cycle_id"], "status": row["status"]} for row in rows]

    async def simulation_clock_record(self) -> dict[str, Any] | None:
        row = await self._fetchone(
            "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        return self._simulation_clock_record(row) if row is not None else None

    async def simulation_clock_state(self) -> dict[str, Any] | None:
        row = await self._fetchone(
            "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        return self._simulation_clock_snapshot(row) if row is not None else None

    async def commit_existence_lifecycle_transition(
        self, *, transition_id: str, kind: str, tick: int, duration_us: int,
        clock_after: dict[str, Any], expected_revision: int, elapsed_before_us: int,
        world_checkpoint: dict[str, Any], world_checkpoint_revision: int,
        world_content_hash: str, payload: dict[str, Any],
    ) -> bool:
        """Atomically persist a non-cognitive recovery interval, clock and world checkpoint."""
        from app.simulation.clock import SimulationClock

        if (not transition_id or len(transition_id) > 96 or not kind or len(kind) > 64
                or type(tick) is not int or tick < 0
                or type(duration_us) is not int or duration_us <= 0
                or type(expected_revision) is not int or expected_revision < 0
                or type(elapsed_before_us) is not int or elapsed_before_us < 0
                or type(world_checkpoint_revision) is not int or world_checkpoint_revision < 1
                or not isinstance(payload, dict)):
            raise ValueError("continuous-life transition fields are invalid")
        try:
            clock = SimulationClock.from_dict(clock_after)
        except (TypeError, ValueError):
            raise InvalidMemoryRecord("Lifecycle transition clock is invalid.") from None
        if clock.elapsed_us != elapsed_before_us + duration_us:
            raise InvalidMemoryRecord("Lifecycle transition duration does not match its clock.")
        if world_checkpoint.get("environment_id") != clock.environment_id:
            raise InvalidMemoryRecord("Lifecycle world checkpoint identity is inconsistent.")
        async with self._transaction():
            existing = await self._fetchone_unlocked(
                "SELECT * FROM existence_lifecycle_events WHERE session_id=? AND transition_id=?",
                (self.session_id, transition_id),
            )
            encoded_payload = _json(payload)
            if existing is not None:
                if (existing["kind"] != kind or existing["tick"] != tick
                        or existing["elapsed_before_us"] != elapsed_before_us
                        or existing["duration_us"] != duration_us
                        or existing["payload_json"] != encoded_payload):
                    raise MemoryStoreError("Lifecycle transition id was reused with conflicting data.")
                return False
            row = await self._fetchone_unlocked(
                "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if row is None:
                raise MemoryStoreError("Continuous existence has no authoritative clock.")
            prior = SimulationClock.from_dict(json.loads(row["state_json"]))
            if (row["revision"] != expected_revision or prior.elapsed_us != elapsed_before_us
                    or prior.environment_id != clock.environment_id
                    or prior.session_id != clock.session_id
                    or prior.temporal_contract_version != clock.temporal_contract_version):
                raise MemoryStoreError("Lifecycle transition does not extend the current clock revision.")
            checkpoint = await self._fetchone_unlocked(
                "SELECT revision,world_content_hash FROM world_checkpoints WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if (checkpoint is None or checkpoint["world_content_hash"] != world_content_hash
                    or world_checkpoint_revision != checkpoint["revision"] + 1):
                raise MemoryStoreError("Lifecycle transition checkpoint revision or identity is invalid.")
            await self._save_world_checkpoint_unlocked(
                world_checkpoint, world_checkpoint_revision, world_content_hash,
            )
            now = _now()
            await self._db.execute(
                """UPDATE simulation_clocks SET revision=?,elapsed_us=?,last_action_id=?,
                last_cycle_id=NULL,last_action_duration_us=?,state_json=?,updated_at=?
                WHERE session_id=? AND agent_id=? AND revision=? AND elapsed_us=?""",
                (expected_revision + 1, clock.elapsed_us, transition_id, duration_us,
                 _json(clock.to_dict()), now, self.session_id, self.agent_id,
                 expected_revision, elapsed_before_us),
            )
            changed = await self._fetchone_unlocked("SELECT changes()", ())
            if changed is None or int(changed[0]) != 1:
                raise MemoryStoreError("Lifecycle transition lost its clock revision race.")
            await self._db.execute(
                """INSERT INTO existence_lifecycle_events
                (session_id,transition_id,agent_id,kind,tick,elapsed_before_us,duration_us,
                 elapsed_after_us,world_revision,payload_json,occurred_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (self.session_id, transition_id, self.agent_id, kind, tick,
                 elapsed_before_us, duration_us, clock.elapsed_us,
                 world_checkpoint_revision, encoded_payload, now),
            )
        return True

    async def recent_existence_lifecycle_events(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = _validate_limit(limit)
        rows = await self._fetchall(
            """SELECT transition_id,kind,tick,elapsed_before_us,duration_us,elapsed_after_us,
            world_revision,payload_json,occurred_at FROM existence_lifecycle_events
            WHERE session_id=? AND agent_id=? ORDER BY rowid DESC LIMIT ?""",
            (self.session_id, self.agent_id, limit),
        )
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    async def save_world_checkpoint(self, world: Any, revision: int) -> dict[str, Any]:
        """Persist the complete internal world payload for this session and environment."""
        from app.simulation.world import SimulationWorld

        if not isinstance(world, SimulationWorld):
            raise ValueError("world checkpoint requires a SimulationWorld")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise ValueError("world checkpoint revision must be a non-negative integer")
        payload = world.checkpoint_payload()
        if payload.get("environment_id") != world.environment_id:
            raise InvalidMemoryRecord("World checkpoint environment identity is inconsistent.")
        payload_json = _json(payload)
        content_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        async with self._transaction():
            session = await self._fetchone_unlocked(
                "SELECT agent_id FROM simulation_sessions WHERE session_id=?",
                (self.session_id,),
            )
            if session is None or session["agent_id"] != self.agent_id:
                raise MemoryStoreError("World checkpoint session does not belong to this agent.")
            current = await self._fetchone_unlocked(
                "SELECT * FROM world_checkpoints WHERE session_id=?", (self.session_id,)
            )
            if current is not None:
                if (current["agent_id"] != self.agent_id
                        or current["environment_id"] != world.environment_id
                        or current["world_content_hash"] != world.content_fingerprint()):
                    raise MemoryStoreError("World checkpoint identity does not match this session.")
                if revision < current["revision"]:
                    raise MemoryStoreError("World checkpoint revision is stale.")
                if revision == current["revision"]:
                    if current["content_hash"] != content_hash:
                        raise MemoryStoreError("World checkpoint revision conflicts with existing content.")
                    return self._world_checkpoint_record(current)
            await self._db.execute(
                """INSERT INTO world_checkpoints
                (session_id,agent_id,environment_id,content_hash,world_content_hash,payload_json,revision)
                VALUES (?,?,?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET
                agent_id=excluded.agent_id,environment_id=excluded.environment_id,
                content_hash=excluded.content_hash,world_content_hash=excluded.world_content_hash,
                payload_json=excluded.payload_json,
                revision=excluded.revision""",
                (self.session_id, self.agent_id, world.environment_id, content_hash,
                 world.content_fingerprint(), payload_json, revision),
            )
            row = await self._fetchone_unlocked(
                "SELECT * FROM world_checkpoints WHERE session_id=?", (self.session_id,)
            )
            assert row is not None
            return self._world_checkpoint_record(row)

    async def initialize_persistent_cycle_budget(self, max_cycles: int) -> dict[str, int]:
        if type(max_cycles) is not int or not 1 <= max_cycles <= 1_000_000:
            raise ValueError("persistent offline cycle budget must be between 1 and 1000000")
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT max_cycles,cycles_reserved FROM persistent_execution_budgets WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if row is not None:
                if row["max_cycles"] != max_cycles:
                    raise MemoryStoreError("Persistent execution budget cannot be changed after creation.")
                return {"max_cycles": row["max_cycles"], "cycles_reserved": row["cycles_reserved"]}
            if not self._session_created:
                raise MemoryStoreError("Resumed existence has no persisted execution budget.")
            await self._db.execute(
                "INSERT INTO persistent_execution_budgets(session_id,agent_id,max_cycles,cycles_reserved) VALUES (?,?,?,0)",
                (self.session_id, self.agent_id, max_cycles),
            )
            return {"max_cycles": max_cycles, "cycles_reserved": 0}

    async def persistent_cycle_budget(self) -> dict[str, int]:
        row = await self._fetchone(
            "SELECT max_cycles,cycles_reserved FROM persistent_execution_budgets WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        if row is None:
            raise MemoryStoreError("Persistent execution budget is missing.")
        return {"max_cycles": row["max_cycles"], "cycles_reserved": row["cycles_reserved"]}

    async def reserve_persistent_cycle(self) -> bool:
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT max_cycles,cycles_reserved FROM persistent_execution_budgets WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if row is None:
                raise MemoryStoreError("Persistent execution budget is missing.")
            if row["cycles_reserved"] >= row["max_cycles"]:
                return False
            await self._db.execute(
                "UPDATE persistent_execution_budgets SET cycles_reserved=cycles_reserved+1 WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            return True

    async def initialize_persistent_inference_budget(self, max_inferences: int) -> dict[str, int]:
        if type(max_inferences) is not int or not 1 <= max_inferences <= 1_000_000:
            raise ValueError("persistent inference budget must be between 1 and 1000000")
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT max_inferences,reservations FROM persistent_inference_budgets "
                "WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if row is not None:
                if row["max_inferences"] != max_inferences:
                    raise MemoryStoreError("Persistent inference budget cannot be changed after creation.")
                return {"max_inferences": row["max_inferences"], "reservations": row["reservations"]}
            if not self._session_created:
                raise MemoryStoreError("Resumed existence has no persisted inference budget.")
            await self._db.execute(
                "INSERT INTO persistent_inference_budgets(session_id,agent_id,max_inferences,reservations) "
                "VALUES (?,?,?,0)",
                (self.session_id, self.agent_id, max_inferences),
            )
            return {"max_inferences": max_inferences, "reservations": 0}

    async def persistent_inference_budget(self) -> dict[str, int]:
        row = await self._fetchone(
            "SELECT max_inferences,reservations FROM persistent_inference_budgets "
            "WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        if row is None:
            raise MemoryStoreError("Persistent inference budget is missing.")
        return {"max_inferences": row["max_inferences"], "reservations": row["reservations"]}

    async def reserve_persistent_inference(self) -> bool:
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT max_inferences,reservations FROM persistent_inference_budgets "
                "WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if row is None:
                raise MemoryStoreError("Persistent inference budget is missing.")
            if row["reservations"] >= row["max_inferences"]:
                return False
            await self._db.execute(
                "UPDATE persistent_inference_budgets SET reservations=reservations+1 "
                "WHERE session_id=? AND agent_id=? AND reservations<max_inferences",
                (self.session_id, self.agent_id),
            )
            return True

    async def prepare_persistent_real_operation(self, operation: dict[str, Any]) -> dict[str, Any]:
        required = {
            "operation_id", "session_id", "agent_id", "environment_id", "provider", "model",
            "endpoint", "scope_json", "scope_hash", "max_calls", "max_tokens", "max_output_tokens", "max_real_seconds",
            "max_simulation_us", "max_actions", "max_consecutive_failures", "max_concurrent_operations",
        }
        if set(operation) != required:
            raise ValueError("real operation scope fields are invalid")
        if not isinstance(operation["scope_json"], str) or not isinstance(operation["scope_hash"], str):
            raise ValueError("real operation scope must be canonical JSON with a digest")
        import hashlib
        if hashlib.sha256(operation["scope_json"].encode("utf-8")).hexdigest() != operation["scope_hash"]:
            raise ValueError("real operation scope digest does not match")
        if operation["session_id"] != self.session_id or operation["agent_id"] != self.agent_id:
            raise MemoryStoreError("Real operation session or agent does not match the active store.")
        if operation["max_concurrent_operations"] != 1:
            raise ValueError("persistent real execution allows exactly one concurrent operation")
        now = _now()
        async with self._transaction():
            clock = await self._fetchone_unlocked(
                "SELECT environment_id,elapsed_us FROM simulation_clocks WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if clock is None or clock["environment_id"] != operation["environment_id"]:
                raise MemoryStoreError("Real operation environment does not match the active existence.")
            inference = await self._fetchone_unlocked(
                "SELECT max_inferences,reservations FROM persistent_inference_budgets WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            if inference is None or operation["max_calls"] > inference["max_inferences"] - inference["reservations"]:
                raise MemoryStoreError("Real call limit exceeds the remaining persistent inference budget.")
            await self._db.execute(
                """INSERT INTO persistent_real_operations(
                    operation_id,session_id,agent_id,environment_id,provider,model,endpoint,scope_json,scope_hash,
                    max_calls,max_tokens,max_output_tokens,max_real_seconds,max_simulation_us,simulation_start_us,max_actions,
                    max_consecutive_failures,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'prepared',?,?)""",
                (operation["operation_id"], self.session_id, self.agent_id, operation["environment_id"],
                 operation["provider"], operation["model"], operation["endpoint"], operation["scope_json"],
                 operation["scope_hash"], operation["max_calls"], operation["max_tokens"],
                 operation["max_output_tokens"], operation["max_real_seconds"], operation["max_simulation_us"], clock["elapsed_us"],
                 operation["max_actions"], operation["max_consecutive_failures"], now, now),
            )
        return await self.persistent_real_operation(operation["operation_id"])

    async def persistent_real_operation(self, operation_id: str) -> dict[str, Any]:
        row = await self._fetchone(
            "SELECT * FROM persistent_real_operations WHERE operation_id=? AND session_id=? AND agent_id=?",
            (operation_id, self.session_id, self.agent_id),
        )
        if row is None:
            raise MemoryStoreError("Persistent real operation was not found.")
        return dict(row)

    async def active_persistent_real_operation(self) -> dict[str, Any] | None:
        row = await self._fetchone(
            "SELECT * FROM persistent_real_operations WHERE status IN ('prepared','authorized','running','paused') "
            "ORDER BY created_at DESC LIMIT 1",
            (),
        )
        return dict(row) if row is not None else None

    async def authorize_persistent_real_operation(
        self, operation_id: str, scope_hash: str, operator_id: str,
    ) -> dict[str, Any]:
        async with self._transaction():
            cursor = await self._db.execute(
                """UPDATE persistent_real_operations SET status='authorized',operator_id=?,authorized_at=?,updated_at=?
                   WHERE operation_id=? AND session_id=? AND agent_id=? AND scope_hash=? AND status='prepared'""",
                (operator_id, _now(), _now(), operation_id, self.session_id, self.agent_id, scope_hash),
            )
            if cursor.rowcount != 1:
                raise MemoryStoreError("Real operation is not prepared or its authorized scope changed.")
        return await self.persistent_real_operation(operation_id)

    async def start_persistent_real_operation(self, operation_id: str) -> dict[str, Any]:
        import time
        async with self._transaction():
            cursor = await self._db.execute(
                """UPDATE persistent_real_operations SET status='running',started_epoch=?,updated_at=?
                   WHERE operation_id=? AND session_id=? AND agent_id=? AND status IN ('authorized','paused')""",
                (time.time(), _now(), operation_id, self.session_id, self.agent_id),
            )
            if cursor.rowcount != 1:
                raise MemoryStoreError("Real operation is not authorized for this process.")
        return await self.persistent_real_operation(operation_id)

    async def reserve_persistent_real_action(self, operation_id: str) -> bool:
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT status,actions_reserved,max_actions FROM persistent_real_operations "
                "WHERE operation_id=? AND session_id=? AND agent_id=?",
                (operation_id, self.session_id, self.agent_id),
            )
            if row is None or row["status"] != "running":
                raise MemoryStoreError("Real operation is not running.")
            if row["actions_reserved"] >= row["max_actions"]:
                return False
            await self._db.execute(
                "UPDATE persistent_real_operations SET actions_reserved=actions_reserved+1,updated_at=? "
                "WHERE operation_id=? AND actions_reserved<max_actions",
                (_now(), operation_id),
            )
            return True

    async def persistent_real_operation_remaining_seconds(self, operation_id: str) -> float:
        import time
        row = await self._fetchone(
            "SELECT status,active_real_seconds,started_epoch,max_real_seconds FROM persistent_real_operations "
            "WHERE operation_id=? AND session_id=? AND agent_id=?",
            (operation_id, self.session_id, self.agent_id),
        )
        if row is None:
            raise MemoryStoreError("Persistent real operation was not found.")
        active = row["active_real_seconds"]
        if row["status"] == "running" and row["started_epoch"] is not None:
            now = time.time()
            if now < row["started_epoch"]:
                return 0.0
            active += now - row["started_epoch"]
        return max(0.0, row["max_real_seconds"] - active)

    async def reserve_persistent_real_call(
        self, operation_id: str, *, cycle_id: str, token_reservation: int,
    ) -> tuple[int, float]:
        import time
        if not cycle_id or type(token_reservation) is not int or token_reservation < 1:
            raise ValueError("real inference reservation is invalid")
        now_epoch = time.time()
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT * FROM persistent_real_operations WHERE operation_id=? AND session_id=? AND agent_id=?",
                (operation_id, self.session_id, self.agent_id),
            )
            if row is None or row["status"] != "running" or row["started_epoch"] is None:
                raise MemoryStoreError("Real operation is not actively authorized.")
            duplicate = await self._fetchone_unlocked(
                "SELECT 1 FROM persistent_real_attempts WHERE operation_id=? AND cycle_id=?",
                (operation_id, cycle_id),
            )
            if duplicate is not None:
                raise RealExecutionBlocked("A cognitive cycle cannot reserve a second provider attempt.")
            elapsed = row["active_real_seconds"] + now_epoch - row["started_epoch"]
            if now_epoch < row["started_epoch"]:
                raise MemoryStoreError("System clock moved backwards during the authorized operation.")
            remaining = row["max_real_seconds"] - elapsed
            if remaining <= 0:
                raise PersistentRealBudgetExceeded("real_time")
            if row["calls_reserved"] >= row["max_calls"]:
                raise PersistentRealBudgetExceeded("calls")
            if row["tokens_reserved"] + token_reservation > row["max_tokens"]:
                raise PersistentRealBudgetExceeded("tokens")
            ordinal = row["calls_reserved"] + 1
            now = _now()
            await self._db.execute(
                """UPDATE persistent_real_operations SET calls_reserved=?,tokens_reserved=tokens_reserved+?,updated_at=?
                   WHERE operation_id=?""",
                (ordinal, token_reservation, now, operation_id),
            )
            await self._db.execute(
                """INSERT INTO persistent_real_attempts(operation_id,ordinal,cycle_id,token_reservation,outcome,created_at)
                   VALUES (?,?,?,?, 'reserved', ?)""",
                (operation_id, ordinal, cycle_id, token_reservation, now),
            )
        return ordinal, remaining

    async def finish_persistent_real_call(
        self, operation_id: str, ordinal: int, *, outcome: str, reported_tokens: int | None,
    ) -> str | None:
        if outcome not in {"succeeded", "failed", "invalid_response"}:
            raise ValueError("unsupported real inference outcome")
        if reported_tokens is not None and (type(reported_tokens) is not int or reported_tokens < 0):
            reported_tokens = None
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT reported_tokens,token_reservation,outcome FROM persistent_real_attempts WHERE operation_id=? AND ordinal=?",
                (operation_id, ordinal),
            )
            if row is None:
                raise MemoryStoreError("Persistent real call reservation was not found.")
            if row["outcome"] != "reserved":
                return "operation_closed"
            await self._db.execute(
                "UPDATE persistent_real_attempts SET outcome=?,reported_tokens=?,completed_at=? "
                "WHERE operation_id=? AND ordinal=? AND outcome='reserved'",
                (outcome, reported_tokens, _now(), operation_id, ordinal),
            )
            if reported_tokens is not None:
                operation = await self._fetchone_unlocked(
                    "SELECT tokens_reserved,max_tokens,status FROM persistent_real_operations WHERE operation_id=?",
                    (operation_id,),
                )
                if operation is None:
                    raise MemoryStoreError("Persistent real operation disappeared during token reconciliation.")
                reconciled = operation["tokens_reserved"] + reported_tokens - row["token_reservation"]
                reached_limit = reconciled >= operation["max_tokens"]
                await self._db.execute(
                    "UPDATE persistent_real_operations SET tokens_reported=tokens_reported+?,tokens_reserved=?,"
                    "status=CASE WHEN ? AND status='running' THEN 'limit_reached' ELSE status END,updated_at=? "
                    "WHERE operation_id=?",
                    (reported_tokens, reconciled, int(reached_limit), _now(), operation_id),
                )
                if reached_limit:
                    return "tokens"
            operation = await self._fetchone_unlocked(
                "SELECT status FROM persistent_real_operations WHERE operation_id=?",
                (operation_id,),
            )
            if operation is None or operation["status"] != "running":
                return "operation_closed"
        return None

    async def mark_persistent_real_call_invalid(
        self, operation_id: str, cycle_id: str,
    ) -> None:
        """Reclassify a completed provider response rejected by cognitive/action validation."""
        async with self._transaction():
            await self._db.execute(
                "UPDATE persistent_real_attempts SET outcome='invalid_response' "
                "WHERE operation_id=? AND cycle_id=? AND outcome='succeeded'",
                (operation_id, cycle_id),
            )

    async def list_persistent_real_operation_cycles(
        self, operation_id: str, *, limit: int = 5,
    ) -> list[Any]:
        """Return this authorization's cycles only; prior operations stay historical."""
        from app.cognition.models import CycleRecord

        limit, _ = _validate_page(limit, 0)
        rows = await self._fetchall(
            """SELECT c.payload_json FROM persistent_real_attempts a
               JOIN persistent_real_operations o ON o.operation_id=a.operation_id
               JOIN cognitive_cycles c ON c.cycle_id=a.cycle_id
                    AND c.session_id=o.session_id AND c.agent_id=o.agent_id
               WHERE a.operation_id=? AND o.session_id=? AND o.agent_id=?
               ORDER BY a.ordinal DESC LIMIT ?""",
            (operation_id, self.session_id, self.agent_id, limit),
        )
        return [CycleRecord.model_validate_json(row["payload_json"]) for row in reversed(rows)]

    async def set_persistent_real_operation_status(self, operation_id: str, status: str) -> dict[str, Any]:
        allowed = {"paused", "completed", "limit_reached", "failed", "interrupted", "cancelled"}
        if status not in allowed:
            raise ValueError("unsupported real operation state")
        import time
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT active_real_seconds,started_epoch,status FROM persistent_real_operations "
                "WHERE operation_id=? AND session_id=? AND agent_id=?",
                (operation_id, self.session_id, self.agent_id),
            )
            if row is None:
                raise MemoryStoreError("Persistent real operation was not found.")
            active = row["active_real_seconds"]
            if row["status"] == "running" and row["started_epoch"] is not None:
                now_epoch = time.time()
                active = (row["max_real_seconds"] if now_epoch < row["started_epoch"]
                          else active + now_epoch - row["started_epoch"])
            await self._db.execute(
                "UPDATE persistent_real_operations SET status=?,active_real_seconds=?,started_epoch=NULL,updated_at=? "
                "WHERE operation_id=?",
                (status, active, _now(), operation_id),
            )
        return await self.persistent_real_operation(operation_id)

    async def interrupt_persistent_real_operations(self) -> None:
        import time
        now_epoch = time.time()
        async with self._transaction():
            await self._db.execute(
                """UPDATE persistent_real_operations SET status='interrupted',
                   active_real_seconds=CASE
                     WHEN status='running' AND started_epoch IS NOT NULL AND ? < started_epoch
                       THEN max_real_seconds
                     WHEN status='running' AND started_epoch IS NOT NULL
                       THEN MIN(max_real_seconds,active_real_seconds+?-started_epoch)
                     ELSE active_real_seconds END,
                   started_epoch=NULL,updated_at=?
                   WHERE session_id=? AND agent_id=? AND status IN ('prepared','authorized','running','paused')""",
                (now_epoch, now_epoch, _now(), self.session_id, self.agent_id),
            )

    async def load_world_checkpoint(
        self, environment_id: str, world_content_hash: str | None = None,
    ) -> dict[str, Any] | None:
        """Load only a hash-valid checkpoint matching this store's session identity."""
        if not isinstance(environment_id, str) or not environment_id:
            raise ValueError("environment_id is required")
        row = await self._fetchone(
            "SELECT * FROM world_checkpoints WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        if row is None:
            return None
        if row["environment_id"] != environment_id:
            raise MemoryStoreError("World checkpoint environment does not match the requested environment.")
        if (world_content_hash is not None
                and row["world_content_hash"] != world_content_hash):
            raise MemoryStoreError("World checkpoint content does not match the requested environment revision.")
        record = self._world_checkpoint_record(row)
        return record

    @staticmethod
    def _world_checkpoint_record(row: Any) -> dict[str, Any]:
        payload_json = row["payload_json"]
        payload = json.loads(payload_json)
        content_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        if (content_hash != row["content_hash"]
                or payload.get("environment_id") != row["environment_id"]):
            raise MemoryStoreError("Persisted world checkpoint failed integrity validation.")
        return {
            "session_id": row["session_id"], "agent_id": row["agent_id"],
            "environment_id": row["environment_id"], "content_hash": content_hash,
            "world_content_hash": row["world_content_hash"],
            "payload": payload, "revision": row["revision"],
        }

    @staticmethod
    def _simulation_clock_record(row: Any) -> dict[str, Any]:
        state = json.loads(row["state_json"])
        if (state.get("session_id") != row["session_id"]
                or state.get("environment_id") != row["environment_id"]
                or state.get("temporal_contract_version") != row["contract_version"]
                or state.get("elapsed_us") != row["elapsed_us"]):
            raise MemoryStoreError("Persisted simulation clock is inconsistent with its session record.")
        return {
            **state,
            "revision": row["revision"],
            "last_action_id": row["last_action_id"],
            "last_cycle_id": row["last_cycle_id"],
            "last_action_duration_us": row["last_action_duration_us"],
        }

    @staticmethod
    def _simulation_clock_snapshot(row: Any) -> dict[str, Any]:
        from app.simulation.clock import SimulationClock

        clock = SimulationClock.from_dict(json.loads(row["state_json"]))
        if (clock.session_id != row["session_id"] or clock.environment_id != row["environment_id"]
                or clock.temporal_contract_version != row["contract_version"]
                or clock.elapsed_us != row["elapsed_us"]):
            raise MemoryStoreError("Persisted simulation clock is inconsistent with its session record.")
        return clock.snapshot(
            revision=row["revision"], last_action_id=row["last_action_id"],
            last_cycle_id=row["last_cycle_id"],
            last_action_duration_us=row["last_action_duration_us"],
        )

    async def create_call_budget(self, experiment_id: str, max_calls: int = 3) -> dict[str, Any]:
        """Creates a one-shot, persistent provider-call budget; E-001 is capped at 3."""
        if (not experiment_id or len(experiment_id) > 64 or isinstance(max_calls, bool)
                or not isinstance(max_calls, int) or not 1 <= max_calls <= 3):
            raise ValueError("Experiment id and call budget are invalid; maximum budget is three.")
        now = _now()
        async with self._transaction():
            await self._db.execute(
                """INSERT INTO experiment_budgets
                (experiment_id,agent_id,session_id,max_calls,calls_reserved,status,created_at)
                VALUES (?,?,?,?,0,'active',?)""",
                (experiment_id, self.agent_id, self.session_id, max_calls, now),
            )
            session = await self._fetchone_unlocked(
                "SELECT metadata_json FROM simulation_sessions WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            metadata = json.loads(session["metadata_json"])
            metadata["experiment_id"] = experiment_id
            await self._db.execute(
                "UPDATE simulation_sessions SET metadata_json=? WHERE session_id=? AND agent_id=?",
                (_json(metadata), self.session_id, self.agent_id),
            )
        return await self.call_budget_state(experiment_id)

    async def create_supervised_execution(
        self, experiment_id: str, *, max_cycles: int, max_calls: int, mode: str
    ) -> dict[str, Any]:
        """Creates a supervised budget; real mode starts explicitly unauthorized."""
        if mode not in {"real", "mock"}:
            raise ValueError("Supervised execution mode must be real or mock.")
        if not experiment_id.strip() or len(experiment_id) > 64:
            raise ValueError("Experiment id must contain 1 to 64 non-blank characters.")
        if type(max_cycles) is not int or not 1 <= max_cycles <= 20:
            raise ValueError("Supervised max_cycles must be an integer between 1 and 20.")
        if type(max_calls) is not int or not 1 <= max_calls <= 3:
            raise ValueError("Supervised max_calls must be an integer between 1 and 3.")
        now = _now()
        authorization_state = "blocked" if mode == "real" else "not_required"
        async with self._transaction():
            await self._db.execute(
                """INSERT INTO experiment_budgets
                (experiment_id,agent_id,session_id,max_calls,calls_reserved,status,created_at,
                 execution_mode,max_cycles,authorization_state,execution_state)
                VALUES (?,?,?,?,0,'active',?,?,?,?,'prepared')""",
                (
                    experiment_id, self.agent_id, self.session_id, max_calls, now,
                    mode, max_cycles, authorization_state,
                ),
            )
            session = await self._fetchone_unlocked(
                "SELECT metadata_json FROM simulation_sessions WHERE session_id=? AND agent_id=?",
                (self.session_id, self.agent_id),
            )
            metadata = json.loads(session["metadata_json"])
            metadata["experiment_id"] = experiment_id
            await self._db.execute(
                "UPDATE simulation_sessions SET metadata_json=? WHERE session_id=? AND agent_id=?",
                (_json(metadata), self.session_id, self.agent_id),
            )
        return await self.call_budget_state(experiment_id)

    async def authorize_supervised_execution(
        self,
        *,
        scope: AuthorizationScope,
        approval: LocalOperatorApproval,
    ) -> dict[str, Any]:
        """Persists only a matching local TTY approval for a pending real operation."""
        if type(approval) is not LocalOperatorApproval or not approval.matches(scope):
            raise RealExecutionBlocked("A matching local terminal approval is required.")
        async with self._transaction():
            row = await self._fetchone_unlocked(
                """SELECT session_id,max_cycles,max_calls,status,execution_mode,authorization_state
                FROM experiment_budgets WHERE experiment_id=? AND agent_id=?""",
                (scope.experiment_id, self.agent_id),
            )
            if (
                row is None
                or row["session_id"] != scope.session_id
                or scope.session_id != self.session_id
                or row["max_cycles"] != scope.max_cycles
                or row["max_calls"] != scope.max_calls
                or row["status"] != "active"
                or row["execution_mode"] != "real"
                or row["authorization_state"] != "blocked"
            ):
                raise RealExecutionBlocked("The authorization does not match a pending real execution.")
            await self._db.execute(
                """UPDATE experiment_budgets SET authorization_state='authorized',
                authorization_id=?,authorized_by=?,authorized_at=?,authorized_model=?,authorized_base_url=?
                WHERE experiment_id=? AND agent_id=? AND authorization_state='blocked'""",
                (
                    uuid4().hex, approval.operator_id, _now(), scope.model, scope.base_url,
                    scope.experiment_id, self.agent_id,
                ),
            )
        return await self.call_budget_state(scope.experiment_id)

    async def reserve_call(
        self,
        experiment_id: str,
        *,
        cycle_id: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        require_supervised: bool = False,
        execution_owner: str | None = None,
    ) -> int:
        """Atomically consumes one attempt before the provider is invoked; never refunded."""
        now = _now()
        async with self._transaction():
            row = await self._fetchone_unlocked(
                """SELECT calls_reserved,max_calls,status,session_id,execution_mode,authorization_state,
                authorized_model,authorized_base_url,execution_state,execution_owner
                FROM experiment_budgets WHERE experiment_id=? AND agent_id=?""",
                (experiment_id, self.agent_id),
            )
            if row is None or row["session_id"] != self.session_id or row["status"] != "active":
                raise MemoryStoreError("Experiment call budget is absent or inactive.")
            if row["execution_mode"] == "real":
                try:
                    endpoint_matches = (
                        base_url is not None
                        and canonicalize_nvidia_endpoint(base_url) == row["authorized_base_url"]
                    )
                except ValueError:
                    endpoint_matches = False
                scope_matches = (
                    row["authorization_state"] == "authorized"
                    and model is not None
                    and row["authorized_model"] == model
                    and endpoint_matches
                )
                if not scope_matches:
                    raise RealExecutionBlocked(
                        "Real provider admission requires a matching persistent grant."
                    )
            if require_supervised and (
                row["execution_mode"] != "real"
                or row["execution_state"] != "running"
                or not execution_owner
                or row["execution_owner"] != execution_owner
                or row["authorization_state"] != "authorized"
            ):
                raise RealExecutionBlocked(
                    "External inference requires the active supervised execution owner."
                )
            if row["calls_reserved"] >= row["max_calls"]:
                raise MemoryStoreError("Experiment call budget exhausted; provider was not invoked.")
            ordinal = int(row["calls_reserved"]) + 1
            await self._db.execute(
                "UPDATE experiment_budgets SET calls_reserved=? WHERE experiment_id=? AND agent_id=? AND status='active'",
                (ordinal, experiment_id, self.agent_id),
            )
            await self._db.execute(
                """INSERT INTO experiment_call_attempts
                (experiment_id,ordinal,session_id,cycle_id,reserved_at,outcome)
                VALUES (?,?,?,?,?,'reserved')""",
                (experiment_id, ordinal, self.session_id, cycle_id, now),
            )
        return ordinal

    async def finish_call_attempt(
        self, experiment_id: str, ordinal: int, *, outcome: str,
        latency_ms: float | None = None, usage: dict[str, int | None] | None = None,
        finish_reason: str | None = None, validation_error_type: str | None = None,
        validation_fields: list[str] | None = None, response_length: int | None = None,
        error_type: str | None = None,
    ) -> None:
        if outcome not in {"succeeded", "failed", "invalid_response"}:
            raise ValueError("Unsupported call attempt outcome.")
        usage = usage or {}
        async with self._transaction():
            await self._db.execute(
                """UPDATE experiment_call_attempts SET completed_at=?,outcome=?,latency_ms=?,
                prompt_tokens=?,completion_tokens=?,total_tokens=?,finish_reason=?,
                validation_error_type=?,validation_fields_json=?,response_length=?,error_type=?
                WHERE experiment_id=? AND ordinal=? AND outcome='reserved'""",
                (_now(), outcome, latency_ms, usage.get("prompt_tokens"),
                 usage.get("completion_tokens"), usage.get("total_tokens"), finish_reason,
                 validation_error_type, _json(validation_fields or []), response_length,
                 error_type, experiment_id, ordinal),
            )

    async def mark_call_attempt_invalid(
        self, experiment_id: str, ordinal: int, *, error_type: str | None = None,
        fields: list[str] | None = None
    ) -> None:
        async with self._transaction():
            await self._db.execute(
                """UPDATE experiment_call_attempts SET outcome='invalid_response',
                validation_error_type=?,validation_fields_json=?
                WHERE experiment_id=? AND ordinal=? AND outcome IN ('reserved','succeeded')""",
                (error_type or "CognitiveDecisionValidationError", _json(fields or []), experiment_id, ordinal),
            )

    async def finish_call_budget(self, experiment_id: str, *, aborted: bool = False) -> None:
        async with self._transaction():
            await self._db.execute(
                """UPDATE experiment_budgets SET status=?,finished_at=?
                WHERE experiment_id=? AND agent_id=? AND session_id=? AND status='active'""",
                ("aborted" if aborted else "finished", _now(), experiment_id,
                 self.agent_id, self.session_id),
            )

    async def start_supervised_execution(
        self, experiment_id: str, *, execution_owner: str | None = None
    ) -> None:
        owner = execution_owner or uuid4().hex
        async with self._transaction():
            cursor = await self._db.execute(
                """UPDATE experiment_budgets
                SET execution_state='running',execution_owner=?
                WHERE experiment_id=? AND agent_id=? AND session_id=? AND status='active'
                AND execution_state='prepared' AND calls_reserved=0 AND execution_owner IS NULL""",
                (owner, experiment_id, self.agent_id, self.session_id),
            )
            if cursor.rowcount != 1:
                raise MemoryStoreError(
                    "Supervised execution is not fresh, prepared, and unowned for this session."
                )

    async def finish_supervised_execution(
        self,
        experiment_id: str,
        *,
        execution_owner: str,
        execution_state: str,
        stop_reason: str,
    ) -> None:
        if execution_state not in {"completed", "stopped", "aborted"}:
            raise ValueError("Invalid supervised terminal state.")
        budget_status = "aborted" if execution_state == "aborted" else "finished"
        async with self._transaction():
            cursor = await self._db.execute(
                """UPDATE experiment_budgets SET status=?,finished_at=?,execution_state=?,stop_reason=?
                WHERE experiment_id=? AND agent_id=? AND session_id=? AND execution_owner=?
                AND status='active' AND execution_state IN ('prepared','running')""",
                (
                    budget_status, _now(), execution_state, stop_reason,
                    experiment_id, self.agent_id, self.session_id, execution_owner,
                ),
            )
            if cursor.rowcount != 1:
                row = await self._fetchone_unlocked(
                    """SELECT execution_owner,execution_state,stop_reason,status
                    FROM experiment_budgets
                    WHERE experiment_id=? AND agent_id=? AND session_id=?""",
                    (experiment_id, self.agent_id, self.session_id),
                )
                if (
                    row is not None
                    and row["execution_owner"] == execution_owner
                    and row["execution_state"] == execution_state
                    and row["stop_reason"] == stop_reason
                    and row["status"] == budget_status
                ):
                    return
                raise MemoryStoreError(
                    "Supervised execution is not active for this execution owner."
                )

    async def call_budget_state(self, experiment_id: str) -> dict[str, Any]:
        row = await self._fetchone(
            """SELECT experiment_id,agent_id,session_id,max_calls,calls_reserved,status,created_at,
            finished_at,execution_mode,max_cycles,authorization_state,authorization_id,authorized_by,
            authorized_at,authorized_model,authorized_base_url,execution_state,stop_reason,
            execution_owner
            FROM experiment_budgets WHERE experiment_id=? AND agent_id=?""",
            (experiment_id, self.agent_id),
        )
        if row is None:
            raise MemoryStoreError("Experiment budget not found for this agent.")
        attempts = await self._fetchall(
            """SELECT ordinal,session_id,cycle_id,reserved_at,completed_at,outcome,latency_ms,
            prompt_tokens,completion_tokens,total_tokens,finish_reason,validation_error_type,
            validation_fields_json,response_length,error_type FROM experiment_call_attempts
            WHERE experiment_id=? ORDER BY ordinal""",
            (experiment_id,),
        )
        state = dict(row)
        state["remaining"] = state["max_calls"] - state["calls_reserved"]
        state["attempts"] = [dict(item) for item in attempts]
        return state

    async def tag_cycle_experiment(self, cycle_id: str, experiment_id: str) -> None:
        async with self._transaction():
            await self._db.execute(
                "UPDATE cognitive_cycles SET experiment_id=? WHERE cycle_id=? AND agent_id=? AND session_id=?",
                (experiment_id, cycle_id, self.agent_id, self.session_id),
            )

    async def save_cognitive_cycle(self, cycle: Any) -> None:
        """Creates or updates the durable cycle record used as an execution intent."""
        payload = cycle.model_dump(mode="json")
        async with self._transaction():
            cursor = await self._db.execute(
                """INSERT INTO cognitive_cycles
                (cycle_id,agent_id,session_id,started_at,completed_at,status,payload_json,experiment_id)
                VALUES (?,?,?,?,?,?,?,?)
                ON CONFLICT(cycle_id) DO UPDATE SET
                completed_at=excluded.completed_at,status=excluded.status,
                payload_json=excluded.payload_json,experiment_id=excluded.experiment_id
                WHERE cognitive_cycles.agent_id=excluded.agent_id
                  AND cognitive_cycles.session_id=excluded.session_id""",
                (str(cycle.cycle_id), self.agent_id, self.session_id,
                 cycle.started_at.isoformat(),
                 cycle.completed_at.isoformat() if cycle.completed_at else None,
                  cycle.status, _json(payload), cycle.experiment_id),
            )
            if cursor.rowcount != 1:
                raise InvalidMemoryRecord("Cycle identifier belongs to another agent or session.")
            if cycle.objective:
                await self._save_model_goal_unlocked(cycle.objective, cycle.perception_tick)

    async def _save_model_goal_unlocked(self, objective: str, tick: int) -> None:
        """Preserve an active internal goal; otherwise maintain the legacy model objective."""
        current = await self._fetchone_unlocked(
            "SELECT * FROM cognitive_goals WHERE agent_id=?", (self.agent_id,),
        )
        if (current is not None and current["session_id"] == self.session_id
                and current["origin"] == "internal" and current["lifecycle"] == "active"):
            return
        if (current is not None and current["session_id"] == self.session_id
                and current["origin"] == "internal"
                and current["lifecycle"] in {"completed", "abandoned"}):
            # A model objective from the same cycle must not immediately erase a
            # backend-verified terminal internal goal or recreate an external one.
            return
        if (current is not None and current["session_id"] == self.session_id
                and current["origin"] == "external" and current["objective"] == objective
                and current["lifecycle"] == "active"):
            return
        if current is not None and current["session_id"] == self.session_id and current["lifecycle"] == "active":
            await self._insert_goal_transition_unlocked(
                current, from_lifecycle=current["lifecycle"], to_lifecycle="abandoned",
                reason="cognitive objective replaced", evidence={}, tick=tick,
            )
        goal_id = uuid4().hex
        now = _now()
        row = {
            "goal_id": goal_id, "agent_id": self.agent_id, "session_id": self.session_id,
            "goal_type": "external", "origin": "external", "objective": objective,
            "intensity": 50.0, "priority": 50.0, "lifecycle": "active",
            "satisfaction_json": "{}", "last_evidence_json": "{}", "updated_tick": tick,
            "updated_at": now,
        }
        await self._db.execute(
            """INSERT INTO cognitive_goals
            (agent_id,session_id,objective,updated_at,goal_id,goal_type,origin,intensity,priority,
             lifecycle,satisfaction_json,last_evidence_json,updated_tick)
            VALUES (:agent_id,:session_id,:objective,:updated_at,:goal_id,:goal_type,:origin,:intensity,
                    :priority,:lifecycle,:satisfaction_json,:last_evidence_json,:updated_tick)
            ON CONFLICT(agent_id) DO UPDATE SET
                session_id=excluded.session_id,objective=excluded.objective,updated_at=excluded.updated_at,
                goal_id=excluded.goal_id,goal_type=excluded.goal_type,origin=excluded.origin,
                intensity=excluded.intensity,priority=excluded.priority,lifecycle=excluded.lifecycle,
                satisfaction_json=excluded.satisfaction_json,last_evidence_json=excluded.last_evidence_json,
                updated_tick=excluded.updated_tick""",
            row,
        )
        await self._insert_goal_transition_unlocked(
            row, from_lifecycle="candidate", to_lifecycle="active",
            reason="model objective persisted", evidence={}, tick=tick,
        )

    async def current_goal_record(self) -> dict[str, Any] | None:
        row = await self._fetchone(
            "SELECT * FROM cognitive_goals WHERE agent_id=? AND session_id=? AND lifecycle='active'",
            (self.agent_id, self.session_id),
        )
        if row is None:
            return None
        record = dict(row)
        for key in ("satisfaction_json", "last_evidence_json"):
            record[key.removesuffix("_json")] = json.loads(record.pop(key))
        return record

    async def suspended_goal_record(self, goal_type: str, origin: str = "internal") -> dict[str, Any] | None:
        """Return the newest goal of a kind whose latest lifecycle transition is suspended."""
        rows = await self._fetchall(
            """SELECT * FROM cognitive_goal_transitions WHERE agent_id=? AND session_id=?
            AND goal_type=? AND origin=? ORDER BY rowid DESC""",
            (self.agent_id, self.session_id, goal_type, origin),
        )
        seen: set[str] = set()
        for row in rows:
            if row["goal_id"] in seen:
                continue
            seen.add(row["goal_id"])
            if row["to_lifecycle"] == "suspended":
                record = dict(row)
                record["satisfaction"] = json.loads(record.pop("satisfaction_json"))
                record["evidence"] = json.loads(record.pop("evidence_json"))
                return record
        return None

    async def activate_cognitive_goal(
        self, *, goal_id: str, goal_type: str, origin: str, objective: str,
        intensity: float, priority: float, satisfaction: dict[str, Any],
        tick: int, reason: str, previous_status: str = "candidate",
    ) -> dict[str, Any]:
        """Atomically select an existing goal, suspend its predecessor, and persist the transition."""
        valid_types = {"external", "hydration", "feeding", "rest", "exploration"}
        valid_lifecycle = {"candidate", "active", "suspended", "completed", "abandoned"}
        if goal_type not in valid_types or origin not in {"external", "internal"}:
            raise ValueError("invalid goal type or origin")
        if previous_status not in valid_lifecycle:
            raise ValueError("invalid previous goal lifecycle")
        if not all(math.isfinite(value) and 0 <= value <= 100 for value in (intensity, priority)):
            raise ValueError("goal intensity and priority must be within 0..100")
        if isinstance(tick, bool) or tick < 0:
            raise ValueError("goal tick must be a non-negative integer")
        now = _now()
        async with self._transaction():
            old = await self._fetchone_unlocked(
                "SELECT * FROM cognitive_goals WHERE agent_id=? AND session_id=?",
                (self.agent_id, self.session_id),
            )
            if old is not None and old["goal_id"] == goal_id and old["lifecycle"] == "active":
                changed = abs(float(old["priority"]) - priority) >= 5
                await self._db.execute(
                    """UPDATE cognitive_goals SET objective=?,intensity=?,priority=?,
                    satisfaction_json=?,updated_tick=?,updated_at=? WHERE agent_id=? AND session_id=?""",
                    (objective, intensity, priority, _json(satisfaction), tick, now,
                     self.agent_id, self.session_id),
                )
                updated = dict(old)
                updated.update(objective=objective, intensity=intensity, priority=priority,
                               satisfaction_json=_json(satisfaction), updated_tick=tick, updated_at=now)
                if changed:
                    await self._insert_goal_transition_unlocked(
                        updated, from_lifecycle="active", to_lifecycle="active",
                        reason="meaningful priority change", evidence={"previous_priority": old["priority"]}, tick=tick,
                    )
            else:
                if old is not None and old["lifecycle"] == "active":
                    await self._insert_goal_transition_unlocked(
                        old, from_lifecycle="active", to_lifecycle="suspended",
                        reason=reason, evidence={"superseded_by": goal_id}, tick=tick,
                    )
                    await self._db.execute(
                        "UPDATE cognitive_goals SET lifecycle='suspended',updated_at=? WHERE agent_id=? AND session_id=?",
                        (now, self.agent_id, self.session_id),
                    )
                row = {
                    "goal_id": goal_id, "agent_id": self.agent_id, "session_id": self.session_id,
                    "goal_type": goal_type, "origin": origin, "objective": objective,
                    "intensity": intensity, "priority": priority, "lifecycle": "active",
                    "satisfaction_json": _json(satisfaction), "last_evidence_json": "{}",
                    "updated_tick": tick, "updated_at": now,
                }
                await self._db.execute(
                    """INSERT INTO cognitive_goals
                    (agent_id,session_id,objective,updated_at,goal_id,goal_type,origin,intensity,priority,
                     lifecycle,satisfaction_json,last_evidence_json,updated_tick)
                    VALUES (:agent_id,:session_id,:objective,:updated_at,:goal_id,:goal_type,:origin,:intensity,
                            :priority,:lifecycle,:satisfaction_json,:last_evidence_json,:updated_tick)
                    ON CONFLICT(agent_id) DO UPDATE SET
                        session_id=excluded.session_id,objective=excluded.objective,updated_at=excluded.updated_at,
                        goal_id=excluded.goal_id,goal_type=excluded.goal_type,origin=excluded.origin,
                        intensity=excluded.intensity,priority=excluded.priority,lifecycle=excluded.lifecycle,
                        satisfaction_json=excluded.satisfaction_json,last_evidence_json=excluded.last_evidence_json,
                        updated_tick=excluded.updated_tick""",
                    row,
                )
                await self._insert_goal_transition_unlocked(
                    row, from_lifecycle=previous_status, to_lifecycle="active",
                    reason=reason, evidence={}, tick=tick,
                )
        result = await self.current_goal_record()
        if result is None:
            raise MemoryStoreError("Selected goal could not be read after persistence.")
        return result

    async def finish_cognitive_goal(
        self, *, goal_id: str, lifecycle: str, reason: str,
        evidence: dict[str, Any], tick: int,
    ) -> dict[str, Any] | None:
        if lifecycle not in {"suspended", "completed", "abandoned"}:
            raise ValueError("goal may only finish as suspended, completed, or abandoned")
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT * FROM cognitive_goals WHERE agent_id=? AND session_id=? AND goal_id=? AND lifecycle='active'",
                (self.agent_id, self.session_id, goal_id),
            )
            if row is None:
                return None
            await self._insert_goal_transition_unlocked(
                row, from_lifecycle="active", to_lifecycle=lifecycle,
                reason=reason, evidence=evidence, tick=tick,
            )
            await self._db.execute(
                """UPDATE cognitive_goals SET lifecycle=?,last_evidence_json=?,updated_tick=?,updated_at=?
                WHERE agent_id=? AND session_id=? AND goal_id=?""",
                (lifecycle, _json(evidence), tick, _now(), self.agent_id, self.session_id, goal_id),
            )
        return dict(row) | {
            "from_lifecycle": "active", "to_lifecycle": lifecycle,
            "reason": reason, "evidence": evidence,
            "lifecycle": lifecycle, "last_evidence": evidence, "updated_tick": tick,
        }

    async def goal_transitions(self, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = _validate_limit(limit)
        rows = await self._fetchall(
            """SELECT * FROM cognitive_goal_transitions WHERE agent_id=? AND session_id=?
            ORDER BY occurred_at DESC,rowid DESC LIMIT ?""",
            (self.agent_id, self.session_id, limit),
        )
        rows.reverse()
        result = []
        for row in rows:
            item = dict(row)
            item["satisfaction"] = json.loads(item.pop("satisfaction_json"))
            item["evidence"] = json.loads(item.pop("evidence_json"))
            result.append(item)
        return result

    async def _insert_goal_transition_unlocked(
        self, goal: Any, *, from_lifecycle: str | None, to_lifecycle: str,
        reason: str, evidence: dict[str, Any], tick: int,
    ) -> None:
        await self._db.execute(
            """INSERT INTO cognitive_goal_transitions
            (transition_id,goal_id,agent_id,session_id,goal_type,origin,objective,from_lifecycle,
             to_lifecycle,intensity,priority,reason,satisfaction_json,evidence_json,tick,occurred_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (uuid4().hex, goal["goal_id"], self.agent_id, goal["session_id"], goal["goal_type"],
             goal["origin"], goal["objective"], from_lifecycle, to_lifecycle,
             float(goal["intensity"]), float(goal["priority"]), reason,
             goal["satisfaction_json"] if isinstance(goal["satisfaction_json"], str)
             else _json(goal["satisfaction_json"]), _json(evidence), tick, _now()),
        )

    async def recover_interrupted_cycles(self) -> int:
        """Marks prior-session action intents indeterminate without replaying them."""
        rows = await self._fetchall(
            """SELECT cycle_id,payload_json,status FROM cognitive_cycles
            WHERE agent_id=? AND status IN ('started','execution_started') AND session_id<>?""",
            (self.agent_id, self.session_id),
        )
        if not rows:
            return 0
        async with self._transaction():
            for row in rows:
                payload = json.loads(row["payload_json"])
                payload["status"] = "interrupted"
                payload["completed_at"] = _now()
                payload["result_error"] = (
                    "Processo terminou durante execução; resultado indeterminado e ação não será repetida."
                    if row["status"] == "execution_started"
                    else "Processo terminou antes da intenção de ação; nenhuma ação foi executada."
                )
                await self._db.execute(
                    """UPDATE cognitive_cycles SET status='interrupted',completed_at=?,payload_json=?
                    WHERE cycle_id=? AND agent_id=? AND status IN ('started','execution_started')""",
                    (_now(), _json(payload), row["cycle_id"], self.agent_id),
                )
        return len(rows)

    async def list_sessions(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = _validate_page(limit, offset)
        rows = await self._fetchall(
            """SELECT session_id,agent_id,started_at,ended_at,metadata_json FROM simulation_sessions
            WHERE agent_id=? ORDER BY started_at DESC LIMIT ? OFFSET ?""",
            (self.agent_id, limit, offset),
        )
        return [{
            "session_id": row["session_id"], "agent_id": row["agent_id"],
            "started_at": row["started_at"], "ended_at": row["ended_at"],
            "metadata": json.loads(row["metadata_json"]),
        } for row in rows]

    async def list_cognitive_cycles(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        session_id: str | None = None,
        experiment_id: str | None = None,
    ) -> list[Any]:
        from app.cognition.models import CycleRecord

        limit, offset = _validate_page(limit, offset)
        sql = "SELECT payload_json FROM cognitive_cycles WHERE agent_id=?"
        params: list[Any] = [self.agent_id]
        if session_id is not None:
            sql += " AND session_id=?"
            params.append(session_id)
        if experiment_id is not None:
            sql += " AND experiment_id=?"
            params.append(experiment_id)
        sql += " ORDER BY started_at DESC LIMIT ? OFFSET ?"
        params.extend((limit, offset))
        rows = await self._fetchall(sql, tuple(params))
        return [CycleRecord.model_validate_json(row["payload_json"]) for row in rows]

    async def cognitive_cycle(self, cycle_id: str) -> Any | None:
        from app.cognition.models import CycleRecord

        row = await self._fetchone(
            "SELECT payload_json FROM cognitive_cycles WHERE cycle_id=? AND agent_id=?",
            (cycle_id, self.agent_id),
        )
        return CycleRecord.model_validate_json(row["payload_json"]) if row else None

    async def list_goals(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = _validate_page(limit, offset)
        rows = await self._fetchall(
            """SELECT agent_id,session_id,objective,updated_at FROM (
                SELECT agent_id,session_id,objective,updated_at FROM cognitive_goals
                WHERE agent_id=?
                UNION SELECT agent_id,session_id,
                    json_extract(payload_json,'$.objective') AS objective,started_at AS updated_at
                FROM cognitive_cycles WHERE agent_id=? AND json_extract(payload_json,'$.objective') IS NOT NULL
            ) GROUP BY agent_id,session_id,objective,updated_at
            ORDER BY updated_at DESC LIMIT ? OFFSET ?""",
            (self.agent_id, self.agent_id, limit, offset),
        )
        return [dict(row) for row in rows]

    async def list_hypotheses(
        self, *, status: BeliefStatus | None = None, limit: int = 50, offset: int = 0
    ) -> list[HypothesisRecord]:
        limit, offset = _validate_page(limit, offset)
        sql = """SELECT b.*,m.content,m.object_id FROM beliefs b JOIN memories m
                 ON m.memory_id=b.memory_id AND m.agent_id=b.agent_id WHERE b.agent_id=?"""
        params: tuple[Any, ...] = (self.agent_id,)
        if status is not None:
            sql += " AND b.status=?"
            params += (status.value,)
        sql += " ORDER BY b.updated_at DESC LIMIT ? OFFSET ?"
        params += (limit, offset)
        rows = await self._fetchall(sql, params)
        return [HypothesisRecord(
            memory_id=r["memory_id"], agent_id=r["agent_id"], session_id=r["session_id"],
            statement=r["content"], object_id=r["object_id"], confidence=r["confidence"],
            status=BeliefStatus(r["status"]), evidence_event_id=r["evidence_event_id"],
            created_at=_datetime(r["created_at"]), updated_at=_datetime(r["updated_at"]),
        ) for r in rows]

    async def cognitive_metrics(self) -> dict[str, Any]:
        row = await self._fetchone(
            """SELECT COUNT(*) AS cycles,
            AVG(CAST(json_extract(payload_json,'$.provider_latency_ms') AS REAL)) AS avg_latency,
            SUM(COALESCE(CAST(json_extract(payload_json,'$.token_usage.total_tokens') AS INTEGER),0)) AS tokens,
            SUM(CASE WHEN json_extract(payload_json,'$.provider_latency_ms') IS NOT NULL THEN 1 ELSE 0 END) AS measured
            FROM cognitive_cycles WHERE agent_id=?""",
            (self.agent_id,),
        )
        return {
            "cycles": int(row["cycles"]),
            "provider_calls_with_latency": int(row["measured"]),
            "average_latency_ms": row["avg_latency"],
            "total_tokens": int(row["tokens"] or 0),
        }

    def _behavior_scope(self) -> str:
        return self.learning_continuity_id or f"session:{self.session_id}"

    async def behavior_profile(self, *, experiment_id: str | None = None) -> dict[str, Any]:
        """Return or initialize the profile within explicit agent/experiment continuity."""
        experiment_key = experiment_id or ""
        scope_id = self._behavior_scope()
        profile_id = uuid5(
            NAMESPACE_URL,
            f"raposa-behavior:{self.agent_id}:{experiment_key}:{scope_id}",
        ).hex
        now = _now()
        initial = neutral_profile()
        payload = {"values": initial.values, "evidence_counts": initial.evidence_counts}
        async with self._transaction():
            await self._db.execute(
                """INSERT OR IGNORE INTO behavior_profiles
                (profile_id,agent_id,experiment_id,scope_id,session_id,profile_json,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?)""",
                (profile_id, self.agent_id, experiment_key, scope_id, self.session_id,
                 _json(payload), now, now),
            )
            row = await self._fetchone_unlocked(
                """SELECT profile_json FROM behavior_profiles
                WHERE profile_id=? AND agent_id=? AND experiment_id=? AND scope_id=?""",
                (profile_id, self.agent_id, experiment_key, scope_id),
            )
            if row is None:
                raise InvalidMemoryRecord("Behavior profile could not be resolved in its scope.")
            profile = json.loads(row["profile_json"])
            history = await self._fetchall_unlocked(
                """SELECT trait,before_value,after_value,experience_id,rationale,tick,agent_id,session_id
                FROM behavior_adjustments WHERE profile_id=?
                ORDER BY created_at DESC,adjustment_id DESC LIMIT 5""",
                (profile_id,),
            )
        return {**self._serialize_behavior_profile(profile),
                "recent_changes": [dict(item) for item in history]}

    async def adapt_behavior_from_cycle(
        self, cycle_id: str, *, experiment_id: str | None = None,
        source_session_id: str | None = None,
    ) -> dict[str, Any]:
        """Adapt only from a committed successful cycle; replay is idempotent."""
        from app.cognition.models import CycleRecord

        experiment_key = experiment_id or ""
        source_session_id = source_session_id or self.session_id
        if source_session_id != self.session_id and self.learning_continuity_id is None:
            raise InvalidMemoryRecord("Behavior continuity is not enabled for this session.")
        scope_id = self._behavior_scope()
        profile_id = uuid5(
            NAMESPACE_URL,
            f"raposa-behavior:{self.agent_id}:{experiment_key}:{scope_id}",
        ).hex
        now = _now()
        initial = neutral_profile()
        async with self._transaction():
            await self._db.execute(
                """INSERT OR IGNORE INTO behavior_profiles
                (profile_id,agent_id,experiment_id,scope_id,session_id,profile_json,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?)""",
                (profile_id, self.agent_id, experiment_key, scope_id, self.session_id,
                 _json({"values": initial.values, "evidence_counts": initial.evidence_counts}), now, now),
            )
            row = await self._fetchone_unlocked(
                """SELECT c.payload_json,c.status,c.experiment_id,c.session_id
                FROM cognitive_cycles c JOIN simulation_sessions s ON s.session_id=c.session_id
                WHERE c.cycle_id=? AND c.agent_id=? AND c.session_id=?
                AND COALESCE(c.experiment_id,'')=? AND (c.session_id=? OR
                    (? IS NOT NULL AND json_extract(s.metadata_json,'$.learning_continuity_id')=?))""",
                (cycle_id, self.agent_id, source_session_id, experiment_key,
                 self.session_id, self.learning_continuity_id, self.learning_continuity_id),
            )
            if row is None:
                raise InvalidMemoryRecord("Behavior source cycle is outside this session or experiment.")
            source_session_id = row["session_id"]
            cycle = CycleRecord.model_validate_json(row["payload_json"])
            if cycle.cycle_id.hex != cycle_id.replace("-", "") or row["status"] != cycle.status:
                raise InvalidMemoryRecord("Behavior source differs from its durable cycle record.")
            profile_row = await self._fetchone_unlocked(
                "SELECT profile_json FROM behavior_profiles WHERE profile_id=? AND agent_id=?",
                (profile_id, self.agent_id),
            )
            profile_payload = json.loads(profile_row["profile_json"])
            profile = BehaviorProfile(
                values=profile_payload.get("values", {}),
                evidence_counts=profile_payload.get("evidence_counts", {}),
            )
            profile.validate()
            already_processed = await self._fetchone_unlocked(
                "SELECT 1 FROM behavior_processed_cycles WHERE profile_id=? AND cycle_id=?",
                (profile_id, cycle_id),
            )
            if already_processed is not None:
                return {
                    "profile": self._serialize_behavior_profile(profile_payload),
                    "updates": [], "recent_changes": [], "signals_processed": 0,
                    "already_processed": True,
                }
            prior_rows = await self._fetchall_unlocked(
                """SELECT c.payload_json,c.session_id FROM cognitive_cycles c
                JOIN simulation_sessions s ON s.session_id=c.session_id
                WHERE c.agent_id=? AND COALESCE(c.experiment_id,'')=? AND c.cycle_id<>?
                AND (c.session_id=? OR (? IS NOT NULL AND
                    json_extract(s.metadata_json,'$.learning_continuity_id')=?))
                ORDER BY COALESCE(c.completed_at,c.started_at) DESC LIMIT 30""",
                (self.agent_id, experiment_key, cycle_id, self.session_id,
                 self.learning_continuity_id, self.learning_continuity_id),
            )
            prior_cycles = [(CycleRecord.model_validate_json(item["payload_json"]), item["session_id"])
                            for item in prior_rows]
            action_event = await self._fetchone_unlocked(
                """SELECT event_id,kind,object_id FROM action_events WHERE cycle_id=? AND agent_id=?
                AND session_id=? AND action_id=? AND status='succeeded' LIMIT 1""",
                (cycle_id, self.agent_id, source_session_id, str(cycle.action_id)),
            ) if cycle.action_id is not None else None
            expected_event_kind = {
                "approach": "approach", "inspect": "inspection",
                "observe": "observation", "wait": "wait",
            }.get(cycle.action_kind)
            action_event_valid = bool(
                action_event is not None and action_event["kind"] == expected_event_kind
                and (not (cycle.action_parameters.get("target") or {}).get("object_id")
                     or action_event["object_id"] == (cycle.action_parameters.get("target") or {}).get("object_id"))
            )
            discovery_event = None
            adverse_event = None
            biological_action_valid = False
            prior_success_ids: set[str] = set()
            if cycle.action_id is not None:
                biology_rows = await self._fetchall_unlocked(
                    "SELECT action_id,payload_json FROM biological_events WHERE cycle_id=? AND agent_id=? AND session_id=?",
                    (cycle_id, self.agent_id, source_session_id),
                )
                for biology_row in biology_rows:
                    event_payload = json.loads(biology_row["payload_json"])
                    if (biology_row["action_id"] == str(cycle.action_id)
                            and event_payload.get("event", {}).get("kind") == "biology.changed"
                            and event_payload.get("event", {}).get("data", {}).get("action") == cycle.action_kind
                            and event_payload.get("transition") == cycle.biological_transition):
                        biological_action_valid = True
                        adverse_event = True
                        break
            if action_event is not None:
                discovery_rows = await self._fetchall_unlocked(
                    """SELECT d.discovery_id,d.object_id,d.property_key,d.property_value,d.description
                    FROM discoveries d JOIN action_events e
                    ON e.session_id=d.session_id AND e.event_id=d.source_event_id
                    WHERE d.agent_id=? AND d.session_id=? AND e.cycle_id=? AND e.kind='inspection'""",
                    (self.agent_id, source_session_id, cycle_id),
                )
                durable_discoveries = {(
                    item["discovery_id"], item["object_id"], item["property_key"],
                    item["property_value"], item["description"],
                ) for item in discovery_rows}
                cycle_discoveries = {
                    (item.get("discovery_id"), item.get("object_ref", {}).get("object_id"),
                     item.get("property", {}).get("property_key"),
                     item.get("property", {}).get("value"),
                     item.get("property", {}).get("description"))
                    for item in cycle.discoveries
                }
                discovery_event = bool(durable_discoveries & cycle_discoveries)
            for prior, prior_session_id in prior_cycles:
                if prior.status != "completed" or prior.result_status != "succeeded" or not prior.action_id:
                    continue
                prior_kind = {"approach": "approach", "inspect": "inspection",
                              "observe": "observation", "wait": "wait"}.get(prior.action_kind)
                verified_event = False
                if prior_kind is not None:
                    verified_event = await self._fetchone_unlocked(
                        """SELECT 1 FROM action_events WHERE cycle_id=? AND agent_id=? AND session_id=?
                        AND action_id=? AND status='succeeded' AND kind=? LIMIT 1""",
                        (str(prior.cycle_id), self.agent_id, prior_session_id,
                         str(prior.action_id), prior_kind),
                    ) is not None
                biology_rows = await self._fetchall_unlocked(
                    """SELECT action_id,payload_json FROM biological_events WHERE cycle_id=? AND agent_id=?
                    AND session_id=? AND kind='biology.changed'""",
                    (str(prior.cycle_id), self.agent_id, prior_session_id),
                )
                biology_valid = any(
                    item["action_id"] == str(prior.action_id)
                    and (payload := json.loads(item["payload_json"])).get("event", {}).get("data", {}).get("action")
                        == prior.action_kind
                    and payload.get("transition") == prior.biological_transition
                    for item in biology_rows
                )
                if verified_event or biology_valid:
                    prior_success_ids.add(str(prior.cycle_id))
            signals = self._behavior_signals(
                cycle, [item for item, _ in prior_cycles],
                action_event_valid=(action_event_valid or biological_action_valid),
                discovery_valid=bool(discovery_event), adverse_valid=bool(adverse_event),
                prior_success_ids=prior_success_ids,
            )
            updates: list[dict[str, Any]] = []
            for evidence in signals:
                inserted = await self._db.execute(
                    """INSERT OR IGNORE INTO behavior_processed_experiences
                    (profile_id,experience_id,trait,processed_at) VALUES (?,?,?,?)""",
                    (profile_id, evidence.experience_id, evidence.trait, now),
                )
                if inserted.rowcount != 1:
                    continue
                change = apply_evidence(profile, evidence)
                if change is not None:
                    adjustment_id = uuid5(
                        NAMESPACE_URL,
                        f"raposa-behavior-adjustment:{profile_id}:{evidence.experience_id}:{evidence.trait}",
                    ).hex
                    await self._db.execute(
                        """INSERT INTO behavior_adjustments
                        (adjustment_id,profile_id,agent_id,session_id,experience_id,trait,before_value,after_value,
                         rationale,evidence_json,tick,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (adjustment_id, profile_id, self.agent_id, source_session_id,
                         evidence.experience_id, evidence.trait,
                         change["before"], change["after"], evidence.rationale,
                         _json({"direction": evidence.direction, "evidence_count": change["evidence_count"]}),
                         evidence.tick, now),
                    )
                    updates.append(change)
            await self._db.execute(
                "UPDATE behavior_profiles SET profile_json=?,updated_at=? WHERE profile_id=? AND agent_id=?",
                (_json({"values": profile.values, "evidence_counts": profile.evidence_counts}),
                 now, profile_id, self.agent_id),
            )
            history_rows = await self._fetchall_unlocked(
                """SELECT trait,before_value,after_value,experience_id,rationale,tick,agent_id,session_id
                FROM behavior_adjustments WHERE profile_id=? ORDER BY created_at DESC,adjustment_id DESC LIMIT 5""",
                (profile_id,),
            )
            cycle.behavior_profile = profile.compact()
            cycle.behavior_updates = updates
            await self._db.execute(
                "UPDATE cognitive_cycles SET payload_json=? WHERE cycle_id=? AND agent_id=? AND session_id=?",
                (_json(cycle.model_dump(mode="json")), cycle_id, self.agent_id, source_session_id),
            )
            await self._db.execute(
                "INSERT INTO behavior_processed_cycles(profile_id,cycle_id,processed_at) VALUES (?,?,?)",
                (profile_id, cycle_id, now),
            )
        return {
            "profile": self._serialize_behavior_profile(
                {"values": profile.values, "evidence_counts": profile.evidence_counts}
            ),
            "updates": updates,
            "recent_changes": [dict(item) for item in history_rows],
            "signals_processed": len(signals),
            "already_processed": False,
        }

    async def reconcile_behavior_profile(
        self, *, experiment_id: str | None = None, limit: int = MAX_QUERY_LIMIT,
    ) -> list[dict[str, Any]]:
        """Recover behavior consolidation from committed cycles without rerunning actions."""
        limit = _validate_limit(limit)
        experiment_key = experiment_id or ""
        profile = await self.behavior_profile(experiment_id=experiment_id)
        scope_id = self._behavior_scope()
        profile_id = uuid5(
            NAMESPACE_URL,
            f"raposa-behavior:{self.agent_id}:{experiment_key}:{scope_id}",
        ).hex
        profile_row = await self._fetchone(
            "SELECT created_at FROM behavior_profiles WHERE profile_id=? AND agent_id=?",
            (profile_id, self.agent_id),
        )
        profile_created_at = profile_row["created_at"]
        session_scope = "c.session_id=?"
        params: list[Any] = [self.agent_id, experiment_key, profile_created_at,
                             self.session_id, profile_id]
        if self.learning_continuity_id is not None:
            session_scope = (
                "(c.session_id=? OR c.session_id IN (SELECT session_id FROM simulation_sessions "
                "WHERE agent_id=? AND json_extract(metadata_json,'$.learning_continuity_id')=?))"
            )
            params = [self.agent_id, experiment_key, profile_created_at, self.session_id,
                      self.agent_id, self.learning_continuity_id, profile_id]
        params.append(limit)
        rows = await self._fetchall(
            f"""SELECT c.cycle_id,c.session_id FROM cognitive_cycles c WHERE c.agent_id=?
            AND COALESCE(c.experiment_id,'')=? AND c.started_at>=? AND {session_scope}
            AND c.status NOT IN ('started','execution_started')
            AND NOT EXISTS (SELECT 1 FROM behavior_processed_cycles p
                WHERE p.profile_id=? AND p.cycle_id=c.cycle_id)
            ORDER BY c.started_at,c.cycle_id LIMIT ?""",
            tuple(params),
        )
        outcomes = []
        for row in rows:
            outcome = await self.adapt_behavior_from_cycle(
                row["cycle_id"], experiment_id=experiment_id,
                source_session_id=row["session_id"],
            )
            if outcome["updates"]:
                outcomes.append({"cycle_id": row["cycle_id"],
                                 "source_session_id": row["session_id"], **outcome})
        return outcomes

    @staticmethod
    def _serialize_behavior_profile(payload: dict[str, Any]) -> dict[str, Any]:
        profile = BehaviorProfile(
            values={key: float(value) for key, value in payload.get("values", {}).items()},
            evidence_counts={key: int(value) for key, value in payload.get("evidence_counts", {}).items()},
        )
        profile.validate()
        return {"values": dict(profile.values), "compact": profile.compact(),
                "evidence_counts": dict(profile.evidence_counts)}

    @staticmethod
    def _behavior_signals(
        cycle: Any, prior_cycles: list[Any], *, action_event_valid: bool,
        discovery_valid: bool, adverse_valid: bool, prior_success_ids: set[str],
    ) -> list[BehaviorEvidence]:
        """Classify only validated environment outcomes, never model rationales."""
        if (cycle.status != "completed" or cycle.result_status != "succeeded"
                or cycle.action_id is None or not cycle.action_kind or not action_event_valid):
            return []
        experience_id = str(cycle.cycle_id)
        tick = cycle.result_perception.tick if cycle.result_perception else cycle.perception_tick
        signals: list[BehaviorEvidence] = []

        def add(trait: str, rationale: str) -> None:
            signals.append(BehaviorEvidence(
                experience_id=experience_id, trait=trait, direction=1,
                rationale=rationale, tick=tick,
            ))

        if cycle.discoveries and discovery_valid:
            add("curiosity", "a successful cycle produced a backend-validated discovery")

        goal = cycle.active_goal or {}
        goal_id = goal.get("goal_id")
        target = (cycle.action_parameters.get("target") or {}).get("object_id")
        prior_success = [item for item in prior_cycles
                         if item.status == "completed" and item.result_status == "succeeded"
                         and item.action_id is not None and str(item.cycle_id) in prior_success_ids]
        if target and any(
            ((item.action_parameters.get("target") or {}).get("object_id") == target)
            for item in prior_success
        ):
            add("familiarity", "a previously interacted-with target was used successfully again")

        if goal_id and cycle.strategic_plan_status == "completed" and (cycle.strategic_plan_step or 0) >= 2:
            add("persistence", "a bounded multi-action strategy was completed toward the same active goal")

        if goal_id and any(
            (item.active_goal or {}).get("goal_id") == goal_id
            and item.status == "rejected"
            and item.result_error_code in {"out_of_reach", "not_visible", "resource_unavailable"}
            and item.action_kind != cycle.action_kind
            for item in prior_cycles
        ):
            add("flexibility", "a different valid strategy succeeded after an environmental precondition failure")

        transition = cycle.biological_transition or {}
        action_delta = transition.get("action_delta") or {}
        if adverse_valid and float(action_delta.get("health", 0.0)) < 0:
            add("caution", "an authoritative action consequence reduced simulated health")
        return signals

    async def current_goal(self) -> str | None:
        row = await self._fetchone(
            "SELECT objective FROM cognitive_goals WHERE agent_id=? AND session_id=? AND lifecycle='active'",
            (self.agent_id, self.session_id),
        )
        return str(row[0]) if row else None

    async def update_hypothesis_from_evidence(
        self, memory_id: str, *, evidence_discovery_id: str,
    ) -> HypothesisRecord:
        """Resolves only exact ``property_key=value`` hypotheses against discoveries."""
        now = _now()
        async with self._transaction():
            row = await self._fetchone_unlocked(
                """SELECT b.*,m.content,m.object_id FROM beliefs b JOIN memories m
                ON m.memory_id=b.memory_id AND m.agent_id=b.agent_id
                WHERE b.memory_id=? AND b.agent_id=? AND b.status='pending'""",
                (memory_id, self.agent_id),
            )
            discovery = await self._fetchone_unlocked(
                """SELECT object_id,property_key,property_value,source_event_id FROM discoveries
                WHERE discovery_id=? AND agent_id=? AND session_id=?""",
                (evidence_discovery_id, self.agent_id, self.session_id),
            )
            if row is None or discovery is None:
                raise InvalidMemoryRecord("A pending belief and an agent-owned discovery are required.")
            if row["object_id"] != discovery["object_id"]:
                raise InvalidMemoryRecord("Hypothesis and evidence refer to different objects.")
            if "=" not in row["content"]:
                raise InvalidMemoryRecord("Hypothesis must use the verifiable property_key=value form.")
            expected_key, expected_value = row["content"].split("=", 1)
            if expected_key.strip() != discovery["property_key"]:
                raise InvalidMemoryRecord("Discovery does not address the hypothesis property.")
            status = (
                BeliefStatus.CONFIRMED
                if expected_value.strip() == discovery["property_value"]
                else BeliefStatus.REJECTED
            )
            await self._db.execute(
                "UPDATE beliefs SET status=?,evidence_event_id=?,updated_at=? WHERE memory_id=? AND agent_id=?",
                (status.value, discovery["source_event_id"], now, memory_id, self.agent_id),
            )
            await self._db.execute(
                "UPDATE memories SET is_confirmed=?,evidence_event_id=?,updated_at=? WHERE memory_id=? AND agent_id=?",
                (int(status == BeliefStatus.CONFIRMED), discovery["source_event_id"], now, memory_id, self.agent_id),
            )
        return HypothesisRecord(
            memory_id=memory_id, agent_id=self.agent_id, session_id=row["session_id"],
            statement=row["content"], object_id=row["object_id"], confidence=row["confidence"],
            status=status, evidence_event_id=discovery["source_event_id"],
            created_at=_datetime(row["created_at"]), updated_at=_datetime(now),
        )

    async def close(self) -> None:
        if self._closed:
            return
        try:
            async with self._transaction():
                await self._db.execute(
                    "UPDATE simulation_sessions SET ended_at = ? "
                    "WHERE session_id = ? AND agent_id = ? AND ended_at IS NULL",
                    (_now(), self.session_id, self.agent_id),
                )
        finally:
            self._closed = True
            await self._db.close()

    async def suspend_prepared_session(self, experiment_id: str) -> None:
        """Close only an untouched, blocked supervised session for a later local resume."""
        if self._closed:
            return
        state = await self.call_budget_state(experiment_id)
        cycles = await self.list_cognitive_cycles(limit=1, session_id=self.session_id)
        if (
            state["execution_mode"] != "real"
            or state["authorization_state"] != "blocked"
            or state["execution_state"] != "prepared"
            or state["calls_reserved"] != 0
            or state["attempts"]
            or cycles
        ):
            raise MemoryStoreError(
                "Only a fresh, unauthorized, zero-attempt supervised session can be suspended."
            )
        self._closed = True
        await self._db.close()

    async def record_action_result(
        self, result: ActionExecutionResult, *, cycle_id: str | None = None,
        cycle_record: Any | None = None,
        simulation_time_after: dict[str, Any] | None = None,
        simulation_time_before_us: int | None = None,
        simulation_time_duration_us: int | None = None,
        simulation_time_revision: int | None = None,
        world_checkpoint: dict[str, Any] | None = None,
        world_checkpoint_revision: int | None = None,
        world_content_hash: str | None = None,
        strategic_plan_after: StrategicPlan | dict[str, Any] | None = None,
    ) -> int:
        """Atomically stores successful events, discoveries and their memories.

        Returns the number of newly inserted event records. Replaying an identical
        result in this session has no side effects.
        """
        if result.status == ActionStatus.REJECTED and strategic_plan_after is None:
            return 0
        if result.status == ActionStatus.SUCCEEDED and not result.events:
            raise InvalidMemoryRecord("Successful action result has no environment events.")
        has_temporal_commit = simulation_time_after is not None
        if has_temporal_commit and (
            cycle_id is None or cycle_record is None or simulation_time_before_us is None
            or simulation_time_duration_us is None or simulation_time_revision is None
        ):
            raise InvalidMemoryRecord("Temporal advancement requires its action cycle and prior clock revision.")
        if not has_temporal_commit and any(value is not None for value in (
            simulation_time_before_us, simulation_time_duration_us, simulation_time_revision,
        )):
            raise InvalidMemoryRecord("Temporal advancement data is incomplete.")
        if (world_checkpoint is None) != (world_checkpoint_revision is None):
            raise InvalidMemoryRecord("World checkpoint payload and revision must be supplied together.")
        if world_checkpoint is not None and (
            world_content_hash is None or world_checkpoint.get("environment_id") is None
            or world_checkpoint_revision < 0
        ):
            raise InvalidMemoryRecord("World checkpoint identity is incomplete.")
        if strategic_plan_after is not None and (cycle_id is None or cycle_record is None):
            raise InvalidMemoryRecord("Strategic plan commits require their atomic cognitive cycle.")
        if strategic_plan_after is not None:
            try:
                strategic_plan_after = StrategicPlan.model_validate(strategic_plan_after)
            except ValidationError as exc:
                raise InvalidMemoryRecord("Strategic plan snapshot is invalid.") from exc

        legacy_kinds = {"observation", "inspection", "approach", "wait"}
        safe_payloads = {
            event.event_id: self._safe_event_payload(event)
            for event in result.events if event.kind in legacy_kinds
        }
        if len({event.event_id for event in result.events}) != len(result.events):
            raise InvalidMemoryRecord("Action result contains duplicate event identifiers.")
        event_by_discovery: dict[str, EnvironmentEvent] = {}
        for discovery in result.discoveries:
            matching = next(
                (
                    event
                    for event in result.events
                    if event.kind == "inspection"
                    and event.object_ref is not None
                    and event.object_ref.object_id == discovery.object_ref.object_id
                ),
                None,
            )
            if matching is None:
                raise InvalidMemoryRecord("Discovery lacks a matching inspection event.")
            if result.state is None or not self._state_contains_discovery(result.state, discovery):
                raise InvalidMemoryRecord("Discovery is not present in the perceptible result state.")
            event_by_discovery[discovery.discovery_id] = matching
        if len(event_by_discovery) != len(result.discoveries):
            raise InvalidMemoryRecord("Action result contains duplicate discovery identifiers.")

        occurred_at = result.completed_at.astimezone(UTC).isoformat()
        inserted_events: list[EnvironmentEvent] = []
        async with self._transaction():
            if cycle_id is not None:
                cycle_row = await self._fetchone_unlocked(
                    "SELECT status,payload_json FROM cognitive_cycles WHERE cycle_id=? AND agent_id=? AND session_id=?",
                    (cycle_id, self.agent_id, self.session_id),
                )
                if cycle_row is None:
                    raise InvalidMemoryRecord("Action result has no durable cycle intent.")
                if cycle_record is None or str(cycle_record.cycle_id) != cycle_id:
                    raise InvalidMemoryRecord("Action result must finalize its matching cycle atomically.")
                if cycle_row["status"] != "execution_started":
                    if cycle_row["status"] == cycle_record.status:
                        persisted = json.loads(cycle_row["payload_json"])
                        incoming = cycle_record.model_dump(mode="json")
                        if (
                            str(result.action_id) != str(incoming.get("action_id"))
                            or incoming.get("result_status") != result.status.value
                            or incoming.get("result_error") != result.error
                            or incoming.get("biological_transition") != result.biological_transition
                            or any(persisted.get(key) != incoming.get(key) for key in (
                                "action_id", "action_kind", "action_parameters", "result_status",
                                "result_error", "result_error_code", "result_perception",
                                "discoveries", "biological_transition", "simulation_time",
                            ))
                        ):
                            raise InvalidMemoryRecord("Finalized cycle conflicts with the replayed action result.")
                        persisted_action_events = await self._fetchall_unlocked(
                            """SELECT event_id,action_id,kind,status,tick,object_id,payload_json
                            FROM action_events WHERE cycle_id=? AND agent_id=? AND session_id=?""",
                            (cycle_id, self.agent_id, self.session_id),
                        )
                        replayable_action_events = {
                            event.event_id: event for event in result.events if event.kind in legacy_kinds
                        }
                        action_events_match = {
                            item["event_id"]: item for item in persisted_action_events
                        }.keys() == replayable_action_events.keys() and all(
                            item["action_id"] == str(result.action_id)
                            and item["kind"] == replayable_action_events[item["event_id"]].kind
                            and item["status"] == result.status.value
                            and item["tick"] == replayable_action_events[item["event_id"]].tick
                            and item["object_id"] == (
                                replayable_action_events[item["event_id"]].object_ref.object_id
                                if replayable_action_events[item["event_id"]].object_ref else None
                            )
                            and json.loads(item["payload_json"]) == safe_payloads[item["event_id"]]
                            for item in persisted_action_events
                        )
                        bio_event_kinds = {"biology.changed", "resource.consumed", "rest"}
                        replayable_bio_events = {
                            event.event_id: event for event in result.events if event.kind in bio_event_kinds
                        }
                        persisted_bio_events = await self._fetchall_unlocked(
                            """SELECT event_id,action_id,tick,kind,payload_json FROM biological_events
                            WHERE cycle_id=? AND agent_id=? AND session_id=?""",
                            (cycle_id, self.agent_id, self.session_id),
                        )
                        transition_json = (
                            _biological_transition(result.biological_transition).model_dump(mode="json")
                            if result.biological_transition is not None else None
                        )
                        bio_events_match = {
                            item["event_id"]: item for item in persisted_bio_events
                        }.keys() == replayable_bio_events.keys() and all(
                            item["action_id"] == str(result.action_id)
                            and item["tick"] == replayable_bio_events[item["event_id"]].tick
                            and item["kind"] == replayable_bio_events[item["event_id"]].kind
                            and json.loads(item["payload_json"]) == {
                                "transition": transition_json,
                                "event": {
                                    "event_id": item["event_id"],
                                    "kind": replayable_bio_events[item["event_id"]].kind,
                                    "tick": replayable_bio_events[item["event_id"]].tick,
                                    "object_id": (
                                        replayable_bio_events[item["event_id"]].object_ref.object_id
                                        if replayable_bio_events[item["event_id"]].object_ref else None
                                    ),
                                    "data": self._safe_biological_event_payload(
                                        replayable_bio_events[item["event_id"]]
                                    ),
                                },
                            }
                            for item in persisted_bio_events
                        )
                        if not action_events_match or not bio_events_match:
                            raise InvalidMemoryRecord("Finalized cycle event identities conflict with the replay.")
                        durable_discoveries = await self._fetchall_unlocked(
                            """SELECT d.discovery_id,d.object_id,d.property_key,d.property_value,
                            d.description,d.tick FROM discoveries d JOIN action_events e
                            ON e.session_id=d.session_id AND e.event_id=d.source_event_id
                            WHERE e.cycle_id=? AND d.agent_id=? AND d.session_id=?""",
                            (cycle_id, self.agent_id, self.session_id),
                        )
                        persisted_discoveries = {
                            (item["discovery_id"], item["object_id"], item["property_key"],
                             item["property_value"], item["description"], item["tick"])
                            for item in durable_discoveries
                        }
                        replayed_discoveries = {
                            (item.discovery_id, item.object_ref.object_id,
                             item.property.property_key, item.property.value,
                             item.property.description, item.tick)
                            for item in result.discoveries
                        }
                        if persisted_discoveries != replayed_discoveries:
                            raise InvalidMemoryRecord("Finalized cycle discoveries conflict with the replay.")
                        if has_temporal_commit:
                            advance = await self._fetchone_unlocked(
                                """SELECT action_id,duration_us,elapsed_after_us FROM simulation_time_advances
                                WHERE session_id=? AND cycle_id=?""",
                                (self.session_id, cycle_id),
                            )
                            if (advance is None or advance["action_id"] != str(result.action_id)
                                    or advance["duration_us"] != simulation_time_duration_us
                                    or advance["elapsed_after_us"] != simulation_time_after.get("elapsed_us")):
                                raise InvalidMemoryRecord("Finalized cycle temporal advance conflicts with the replay.")
                        return 0
                    raise InvalidMemoryRecord("Cycle is not awaiting its first action result.")
            if result.status == ActionStatus.FAILED:
                if result.events or result.discoveries or result.biological_transition is not None:
                    raise InvalidMemoryRecord(
                        "Failed action partial events or biological effects have no persisted contract."
                    )
                if cycle_record is None or not has_temporal_commit:
                    raise InvalidMemoryRecord("Attempted failed actions require an atomic temporal result commit.")
                await self._update_cycle_unlocked(cycle_record)
                assert cycle_id is not None
                await self._commit_simulation_time_unlocked(
                    result, cycle_id, simulation_time_after,
                    expected_elapsed_us=simulation_time_before_us,
                    duration_us=simulation_time_duration_us,
                    expected_revision=simulation_time_revision,
                )
                if world_checkpoint is not None:
                    await self._save_world_checkpoint_unlocked(
                        world_checkpoint, world_checkpoint_revision, world_content_hash
                    )
                if strategic_plan_after is not None:
                    await self._write_strategic_plan_unlocked(strategic_plan_after)
                return 0
            for event in result.events:
                if event.kind not in legacy_kinds:
                    continue
                cursor = await self._db.execute(
                    """INSERT OR IGNORE INTO action_events
                    (session_id,event_id,agent_id,action_id,kind,status,tick,object_id,
                     occurred_at,payload_json,cycle_id)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        self.session_id,
                        event.event_id,
                        self.agent_id,
                        str(result.action_id),
                        event.kind,
                        result.status.value,
                        event.tick,
                        event.object_ref.object_id if event.object_ref else None,
                        occurred_at,
                        _json(safe_payloads[event.event_id]),
                        cycle_id,
                    ),
                )
                if cursor.rowcount == 1:
                    inserted_events.append(event)

            if result.biological_transition is not None:
                transition = _biological_transition(result.biological_transition)
                bio_events = [event for event in result.events
                              if event.kind in {"biology.changed", "resource.consumed", "rest"}]
                if not bio_events:
                    raise InvalidMemoryRecord("Biological transition lacks an auditable biological event.")
                state_events = [event for event in bio_events if event.kind == "biology.changed"]
                if len(state_events) != 1:
                    raise InvalidMemoryRecord("Biological transition must have exactly one state-change event.")
                state_event = self._safe_biological_event_payload(state_events[0])
                if (state_event["state"] != transition.state_after.model_dump(mode="json")
                        or state_event["delta"] != transition.delta):
                    raise InvalidMemoryRecord("Biological transition and event state do not match.")
                resource_events = [event for event in bio_events if event.kind == "resource.consumed"]
                if state_event["action"] in {"drink", "eat"}:
                    if (len(resource_events) != 1 or
                            self._safe_biological_event_payload(resource_events[0])["units_consumed"]
                            != transition.resource_units_consumed):
                        raise InvalidMemoryRecord("Resource consumption and biological transition do not match.")
                elif resource_events:
                    raise InvalidMemoryRecord("A non-resource action cannot consume a resource.")
                for event in bio_events:
                    biology_payload = {
                        "transition": transition.model_dump(mode="json"),
                        "event": {"event_id": event.event_id, "kind": event.kind,
                                  "tick": event.tick,
                                  "object_id": event.object_ref.object_id if event.object_ref else None,
                                  "data": self._safe_biological_event_payload(event)},
                    }
                    await self._db.execute(
                        """INSERT OR IGNORE INTO biological_events
                        (session_id,event_id,agent_id,cycle_id,action_id,tick,kind,payload_json,occurred_at)
                        VALUES (?,?,?,?,?,?,?,?,?)""",
                        (self.session_id, event.event_id, self.agent_id, cycle_id,
                         str(result.action_id), event.tick, event.kind,
                         _json(biology_payload), occurred_at),
                    )

            if not inserted_events and cycle_record is not None and cycle_id is not None:
                target_id = (cycle_record.action_parameters.get("target") or {}).get("object_id")
                await self._insert_memory(
                    memory_id=f"episodic:cycle:{cycle_id}",
                    memory_type=MemoryType.EPISODIC,
                    content=(f"Tick {cycle_record.perception_tick}: {cycle_record.action_kind} "
                             f"succeeded" + (f" on {target_id}" if target_id else "")),
                    object_id=target_id,
                    payload={
                        "cycle_id": cycle_id, "experiment_id": cycle_record.experiment_id,
                        "action": cycle_record.action_kind, "result": "succeeded",
                        "state_before": cycle_record.perception.biology,
                        "state_after": (result.state.biology if result.state else None),
                        "biological_transition": result.biological_transition,
                    },
                    created_at=occurred_at,
                )
            if not inserted_events and not (has_temporal_commit and result.biological_transition is not None):
                if has_temporal_commit:
                    raise InvalidMemoryRecord("A temporal action requires a newly committed result event.")
                if cycle_record is not None:
                    await self._update_cycle_unlocked(cycle_record)
                return 0

            inserted_ids = {event.event_id for event in inserted_events}
            for event in inserted_events:
                await self._insert_memory(
                    memory_id=f"episodic:{self.session_id}:{event.event_id}",
                    memory_type=MemoryType.EPISODIC,
                    content=_episode_text(event),
                    object_id=event.object_ref.object_id if event.object_ref else None,
                    evidence_event_id=event.event_id,
                    payload={**safe_payloads[event.event_id], "cycle_id": cycle_id,
                             "experiment_id": cycle_record.experiment_id if cycle_record else None},
                    created_at=occurred_at,
                )

            for discovery in result.discoveries:
                source_event = event_by_discovery[discovery.discovery_id]
                if source_event.event_id not in inserted_ids:
                    continue
                property_data = discovery.property
                cursor = await self._db.execute(
                    """INSERT OR IGNORE INTO discoveries
                    (session_id,discovery_id,agent_id,source_event_id,object_id,property_key,
                     property_value,description,tick,discovered_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        self.session_id,
                        discovery.discovery_id,
                        self.agent_id,
                        source_event.event_id,
                        discovery.object_ref.object_id,
                        property_data.property_key,
                        property_data.value,
                        property_data.description,
                        discovery.tick,
                        occurred_at,
                    ),
                )
                if cursor.rowcount == 1:
                    await self._insert_memory(
                        memory_id=f"semantic:{self.session_id}:{discovery.discovery_id}",
                        memory_type=MemoryType.SEMANTIC,
                        content=property_data.description,
                        object_id=discovery.object_ref.object_id,
                        evidence_event_id=source_event.event_id,
                        evidence_discovery_id=discovery.discovery_id,
                        confidence=1.0,
                        is_confirmed=True,
                        payload={
                            "property_key": property_data.property_key,
                            "value": property_data.value,
                        },
                        created_at=occurred_at,
                    )

            schema_row = await self._fetchone_unlocked("PRAGMA user_version", ())
            spatial_schema_ready = schema_row is not None and int(schema_row[0]) >= 11
            if spatial_schema_ready and result.state is not None and inserted_events:
                evidence_event = inserted_events[0]
                await self._record_spatial_memory(
                    result.state, evidence_event, occurred_at, cycle_id=cycle_id,
                )
            if cycle_record is not None:
                await self._update_cycle_unlocked(cycle_record)
            if has_temporal_commit:
                assert cycle_id is not None
                await self._commit_simulation_time_unlocked(
                    result, cycle_id, simulation_time_after,
                    expected_elapsed_us=simulation_time_before_us,
                    duration_us=simulation_time_duration_us,
                    expected_revision=simulation_time_revision,
                )
            if world_checkpoint is not None:
                await self._save_world_checkpoint_unlocked(
                    world_checkpoint, world_checkpoint_revision, world_content_hash
                )
            if strategic_plan_after is not None:
                await self._write_strategic_plan_unlocked(strategic_plan_after)
        return len(inserted_events)

    async def _save_world_checkpoint_unlocked(
        self, payload: dict[str, Any], revision: int, world_content_hash: str,
    ) -> None:
        payload_json = _json(payload)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        environment_id = payload["environment_id"]
        current = await self._fetchone_unlocked(
            "SELECT * FROM world_checkpoints WHERE session_id=?", (self.session_id,)
        )
        if current is not None:
            if (current["agent_id"] != self.agent_id
                    or current["environment_id"] != environment_id
                    or current["world_content_hash"] != world_content_hash):
                raise MemoryStoreError(
                    "World checkpoint identity does not match this session "
                    f"(environment={current['environment_id'] == environment_id}, "
                    f"content={current['world_content_hash'] == world_content_hash})."
                )
            if revision <= current["revision"]:
                if (revision == current["revision"] and current["content_hash"] == payload_hash):
                    return
                raise MemoryStoreError("World checkpoint revision is stale or conflicts with stored state.")
        else:
            session = await self._fetchone_unlocked(
                "SELECT agent_id FROM simulation_sessions WHERE session_id=?",
                (self.session_id,),
            )
            if session is None or session["agent_id"] != self.agent_id:
                raise MemoryStoreError("World checkpoint session does not belong to this agent.")
        await self._db.execute(
            """INSERT INTO world_checkpoints
            (session_id,agent_id,environment_id,content_hash,world_content_hash,payload_json,revision)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET
            content_hash=excluded.content_hash,world_content_hash=excluded.world_content_hash,
            payload_json=excluded.payload_json,revision=excluded.revision""",
            (self.session_id, self.agent_id, environment_id, payload_hash,
             world_content_hash, payload_json, revision),
        )

    async def _commit_simulation_time_unlocked(
        self, result: ActionExecutionResult, cycle_id: str,
        state: dict[str, Any] | None, *, expected_elapsed_us: int | None,
        duration_us: int | None, expected_revision: int | None,
    ) -> None:
        from app.simulation.clock import SimulationClock

        if state is None or expected_elapsed_us is None or duration_us is None or expected_revision is None:
            raise InvalidMemoryRecord("Temporal commit is incomplete.")
        try:
            clock = SimulationClock.from_dict(state)
        except (TypeError, ValueError):
            raise InvalidMemoryRecord("Temporal action result contains an invalid clock state.") from None
        row = await self._fetchone_unlocked(
            "SELECT * FROM simulation_clocks WHERE session_id=? AND agent_id=?",
            (self.session_id, self.agent_id),
        )
        if row is None:
            raise InvalidMemoryRecord("Session has no initialized temporal contract.")
        prior = SimulationClock.from_dict(json.loads(row["state_json"]))
        if (clock.session_id != self.session_id or clock.environment_id != row["environment_id"]
                or clock.temporal_contract_version != row["contract_version"]
                or int(row["revision"]) != expected_revision
                or int(row["elapsed_us"]) != expected_elapsed_us
                or clock.elapsed_us != expected_elapsed_us + duration_us
                or prior.elapsed_us != expected_elapsed_us):
            raise InvalidMemoryRecord("Temporal action result does not extend the persisted clock revision.")
        action_id = str(result.action_id)
        duplicate = await self._fetchone_unlocked(
            "SELECT 1 FROM simulation_time_advances WHERE session_id=? AND action_id=?",
            (self.session_id, action_id),
        )
        if duplicate is not None:
            raise InvalidMemoryRecord("Action already advanced this session clock.")
        await self._db.execute(
            """INSERT INTO simulation_time_advances
            (session_id,action_id,cycle_id,elapsed_before_us,duration_us,elapsed_after_us,committed_at)
            VALUES (?,?,?,?,?,?,?)""",
            (self.session_id, action_id, cycle_id, expected_elapsed_us, duration_us,
             clock.elapsed_us, _now()),
        )
        await self._db.execute(
            """UPDATE simulation_clocks SET revision=?,elapsed_us=?,last_action_id=?,last_cycle_id=?,
            last_action_duration_us=?,state_json=?,updated_at=?
            WHERE session_id=? AND agent_id=? AND revision=? AND elapsed_us=?""",
            (expected_revision + 1, clock.elapsed_us, action_id, cycle_id, duration_us,
             _json(clock.to_dict()), _now(), self.session_id, self.agent_id,
             expected_revision, expected_elapsed_us),
        )
        updated = await self._fetchone_unlocked("SELECT changes()", ())
        if updated is None or int(updated[0]) != 1:
            raise InvalidMemoryRecord("Temporal clock revision changed during action commit.")

    async def _update_cycle_unlocked(self, cycle: Any) -> None:
        payload = cycle.model_dump(mode="json")
        cursor = await self._db.execute(
            """UPDATE cognitive_cycles SET completed_at=?,status=?,payload_json=?,experiment_id=?
            WHERE cycle_id=? AND agent_id=? AND session_id=?""",
            (cycle.completed_at.isoformat() if cycle.completed_at else None, cycle.status,
             _json(payload), cycle.experiment_id, str(cycle.cycle_id), self.agent_id, self.session_id),
        )
        if cursor.rowcount != 1:
            raise InvalidMemoryRecord("Cycle record disappeared before its atomic completion.")

    async def add_hypothesis(
        self,
        statement: str,
        confidence: float,
        *,
        object_id: str | None = None,
        evidence_event_id: str | None = None,
    ) -> HypothesisRecord:
        now = _now()
        memory_id = f"hypothesis:{uuid4().hex}"
        try:
            hypothesis = HypothesisRecord(
                memory_id=memory_id,
                agent_id=self.agent_id,
                session_id=self.session_id,
                statement=statement,
                object_id=object_id,
                confidence=confidence,
                status=BeliefStatus.PENDING,
                evidence_event_id=evidence_event_id,
                created_at=now,
                updated_at=now,
            )
        except ValidationError as exc:
            raise ValueError("Hypothesis fields are invalid.") from exc

        async with self._transaction():
            if evidence_event_id is not None:
                row = await self._fetchone_unlocked(
                    "SELECT 1 FROM action_events WHERE agent_id=? AND session_id=? AND event_id=?",
                    (self.agent_id, self.session_id, evidence_event_id),
                )
                if row is None:
                    raise InvalidMemoryRecord("Hypothesis evidence event was not found for this agent session.")
            await self._insert_memory(
                memory_id=memory_id,
                memory_type=MemoryType.HYPOTHESIS,
                content=statement,
                object_id=object_id,
                evidence_event_id=evidence_event_id,
                confidence=confidence,
                is_confirmed=False,
                payload={"status": BeliefStatus.PENDING.value},
                created_at=now,
            )
            await self._db.execute(
                """INSERT INTO beliefs
                (memory_id,agent_id,session_id,confidence,status,evidence_event_id,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?)""",
                (
                    memory_id,
                    self.agent_id,
                    self.session_id,
                    confidence,
                    BeliefStatus.PENDING.value,
                    evidence_event_id,
                    now,
                    now,
                ),
            )
        return hypothesis

    async def recent_experiences(
        self, limit: int = 20, *, session_id: str | None = None,
        experiment_id: str | None = None, include_continuity: bool = False,
    ) -> list[MemoryRecord]:
        limit = _validate_limit(limit)
        sql = "SELECT m.* FROM memories m WHERE m.agent_id=? AND m.memory_type='episodic'"
        params: list[Any] = [self.agent_id]
        if (include_continuity and session_id is not None
                and self.learning_continuity_id is not None):
            sql += " AND (m.session_id=? OR m.session_id IN (SELECT session_id FROM simulation_sessions " \
                   "WHERE agent_id=? AND json_extract(metadata_json,'$.learning_continuity_id')=?))"
            params.extend([session_id, self.agent_id, self.learning_continuity_id])
        elif session_id is not None:
            sql += " AND m.session_id=?"
            params.append(session_id)
        if experiment_id is not None:
            sql += " AND json_extract(m.payload_json,'$.experiment_id') IS ?"
            params.append(experiment_id)
        sql += " ORDER BY m.created_at DESC, m.memory_id DESC LIMIT ?"
        params.append(limit)
        rows = await self._fetchall(sql, tuple(params))
        return [_memory_from_row(row) for row in rows]

    async def count_recent_experiences(
        self, *, session_id: str | None = None, experiment_id: str | None = None,
        include_continuity: bool = False,
    ) -> int:
        sql = "SELECT COUNT(*) FROM memories WHERE agent_id=? AND memory_type='episodic'"
        params: list[Any] = [self.agent_id]
        if (include_continuity and session_id is not None
                and self.learning_continuity_id is not None):
            sql += " AND (session_id=? OR session_id IN (SELECT session_id FROM simulation_sessions " \
                   "WHERE agent_id=? AND json_extract(metadata_json,'$.learning_continuity_id')=?))"
            params.extend([session_id, self.agent_id, self.learning_continuity_id])
        elif session_id is not None:
            sql += " AND session_id=?"
            params.append(session_id)
        if experiment_id is not None:
            sql += " AND json_extract(payload_json,'$.experiment_id')=?"
            params.append(experiment_id)
        row = await self._fetchone(sql, tuple(params))
        return int(row[0]) if row else 0

    async def relevant_learning_knowledge(
        self, *, topics: list[str], experiment_id: str | None = None,
        evidence_limit: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Retrieve only scoped, topic-relevant knowledge; locations are never returned."""
        if not topics:
            return [], 0
        if evidence_limit < 0 or evidence_limit > 10:
            raise ValueError("evidence_limit must be between 0 and 10")
        allowed_topics = {"hydration", "feeding", "rest", "access"}
        if any(topic not in allowed_topics for topic in topics):
            raise ValueError("Unknown learning topic.")
        exp = experiment_id or ""
        placeholders = ",".join("?" for _ in set(topics))
        scope_sql = "session_id=?"
        scope_params: list[Any] = [self.session_id]
        if self.learning_continuity_id is not None:
            scope_sql = f"({scope_sql} OR learning_scope_id=?)"
            scope_params.append(self.learning_continuity_id)
        query = f"""SELECT * FROM learned_knowledge WHERE agent_id=? AND experiment_id=?
            AND {scope_sql} AND topic IN ({placeholders})
            ORDER BY CASE validity_state WHEN 'supported' THEN 0 WHEN 'uncertain' THEN 1 ELSE 2 END,
            confidence_score DESC, updated_at DESC, knowledge_id LIMIT 100"""
        rows = await self._fetchall(query, tuple([self.agent_id, exp, *scope_params, *sorted(set(topics))]))
        records: list[dict[str, Any]] = []
        for row in rows:
            supports, contradictions = int(row["support_count"]), int(row["contradiction_count"])
            record = {
                "knowledge_id": row["knowledge_id"], "type": row["knowledge_type"],
                "topic": row["topic"], "fingerprint": row["fingerprint"],
                "subject": row["subject"], "predicate": row["predicate"],
                "object_value": row["object_value"], "statement": row["statement"],
                "applicability": json.loads(row["applicability_json"]),
                "expected_result": json.loads(row["expected_result_json"]),
                "support_count": supports, "contradiction_count": contradictions,
                "confidence_score": float(row["confidence_score"]),
                "confidence_label": row["confidence_label"],
                "validity_state": row["validity_state"],
                "first_cycle_id": row["first_cycle_id"], "last_cycle_id": row["last_cycle_id"],
                "evidence_details": [],
            }
            if evidence_limit:
                evidence = await self._fetchall(
                    """SELECT cycle_id,polarity,source_cycle_ids_json,action_effects_json,
                    metabolic_effects_json,state_before_json,state_after_json
                    FROM learning_evidence WHERE knowledge_id=? AND agent_id=? AND experiment_id=?
                    ORDER BY created_at DESC,evidence_id DESC LIMIT ?""",
                    (row["knowledge_id"], self.agent_id, exp, evidence_limit),
                )
                record["evidence_details"] = [{
                    "cycle_id": item["cycle_id"], "polarity": item["polarity"],
                    "source_cycle_ids": json.loads(item["source_cycle_ids_json"]),
                    "action_effects": json.loads(item["action_effects_json"]),
                    "metabolic_effects": json.loads(item["metabolic_effects_json"]),
                    "state_before": json.loads(item["state_before_json"]),
                    "state_after": json.loads(item["state_after_json"]),
                } for item in evidence]
            records.append(record)
        return records, len(records)

    async def consolidate_persisted_cycle(
        self, cycle_id: str, *, experiment_id: str | None = None,
    ) -> dict[str, Any]:
        """Consolidate only the exact finalized cycle already committed in this store."""
        from app.cognition.models import CycleRecord

        exp = experiment_id
        async with self._transaction():
            row = await self._fetchone_unlocked(
                """SELECT payload_json,status,session_id,agent_id,experiment_id FROM cognitive_cycles
                WHERE cycle_id=? AND agent_id=? AND session_id=?""",
                (cycle_id, self.agent_id, self.session_id),
            )
            if row is None or (row["experiment_id"] or "") != (exp or ""):
                raise InvalidMemoryRecord("Learning source cycle is outside this session or experiment.")
            cycle = CycleRecord.model_validate_json(row["payload_json"])
            if row["status"] != cycle.status or cycle.cycle_id.hex != cycle_id.replace("-", ""):
                raise InvalidMemoryRecord("Learning source cycle payload differs from its durable record.")
            if cycle.status not in {"completed", "rejected"}:
                return {"classification": "no_result", "reason": "cycle_not_finalized", "updates": []}

            observations: list[LearningObservation] = []
            semantic = derive_semantic_observation(cycle)
            if semantic is not None:
                # Tie the claimed direct effect to the authoritative committed
                # biology and resource events for this exact cycle/action/target.
                biology_rows = await self._fetchall_unlocked(
                    "SELECT kind,action_id,payload_json FROM biological_events "
                    "WHERE cycle_id=? AND agent_id=? AND session_id=?",
                    (cycle_id, self.agent_id, self.session_id),
                )
                event_records = [{**json.loads(item["payload_json"]),
                                  "_action_id": item["action_id"]} for item in biology_rows]
                state_record = next((item for item in event_records
                                     if item.get("event", {}).get("kind") == "biology.changed"), None)
                target_id = (cycle.action_parameters.get("target") or {}).get("object_id")
                resource_record = next((item for item in event_records
                                         if item.get("event", {}).get("kind") == "resource.consumed"), None)
                valid_effect = bool(
                    state_record
                    and state_record.get("_action_id") == str(cycle.action_id)
                    and state_record.get("event", {}).get("data", {}).get("action") == cycle.action_kind
                    and state_record.get("transition") == cycle.biological_transition
                )
                if cycle.action_kind in {"drink", "eat"}:
                    expected_type = "water" if cycle.action_kind == "drink" else "food"
                    valid_effect = bool(
                        valid_effect and resource_record
                        and resource_record.get("event", {}).get("object_id") == target_id
                        and resource_record.get("event", {}).get("data", {}).get("resource_type") == expected_type
                        and resource_record.get("event", {}).get("data", {}).get("units_consumed")
                            == cycle.biological_transition.get("resource_units_consumed")
                        and resource_record.get("_action_id") == str(cycle.action_id)
                    )
                elif cycle.action_kind == "rest":
                    valid_effect = bool(valid_effect and any(
                        item.get("event", {}).get("kind") == "rest"
                        and item.get("_action_id") == str(cycle.action_id)
                        for item in event_records
                    ))
                if not valid_effect:
                    semantic = None
            if semantic is not None:
                observations.append(semantic)
            previous_row = await self._fetchone_unlocked(
                """SELECT payload_json FROM cognitive_cycles WHERE agent_id=? AND session_id=?
                AND COALESCE(experiment_id,'')=? AND status='completed' AND cycle_id<>?
                ORDER BY completed_at DESC,started_at DESC LIMIT 1""",
                (self.agent_id, self.session_id, exp, cycle_id),
            )
            previous = CycleRecord.model_validate_json(previous_row["payload_json"]) if previous_row else None
            procedural = derive_procedural_observation(previous, cycle)
            if procedural is not None:
                observations.append(procedural)

            if observations:
                classification = ("contradictory" if any(item.polarity == "contradiction" for item in observations)
                                  else "supported")
                reason = "validated_direct_action_effect" if semantic else "validated_approach_then_interaction"
            else:
                classification = classify_cycle(cycle)
                reason = {
                    "precondition_failed": "environment_precondition_not_met",
                    "action_failed": "environment_rejected_or_failed_action",
                    "no_result": "cycle_has_no_observed_result",
                    "insufficient_evidence": "no_separable_direct_effect",
                    "not_applicable": "action_has_no_learning_rule",
                }.get(classification, "no_applicable_observation")

            updates: list[dict[str, Any]] = []
            scope_id = self.learning_continuity_id or self.session_id
            experiment_key = exp or ""
            now = _now()
            for observation in observations:
                source_ids = tuple(dict.fromkeys(observation.source_cycle_ids))
                if not source_ids:
                    raise InvalidMemoryRecord("Learning evidence requires at least one source cycle.")
                source_placeholders = ",".join("?" for _ in source_ids)
                source_rows = await self._fetchall_unlocked(
                    f"""SELECT cycle_id FROM cognitive_cycles WHERE cycle_id IN ({source_placeholders})
                    AND agent_id=? AND session_id=? AND COALESCE(experiment_id,'')=?
                    AND status='completed'""",
                    (*source_ids, self.agent_id, self.session_id, exp or ""),
                )
                if {item["cycle_id"] for item in source_rows} != set(source_ids):
                    raise InvalidMemoryRecord("Learning provenance contains a source outside its durable scope.")
                knowledge_id = uuid5(
                    NAMESPACE_URL,
                    f"raposa-learning:{self.agent_id}:{experiment_key}:{scope_id}:{observation.fingerprint}",
                ).hex
                await self._db.execute(
                    """INSERT OR IGNORE INTO learned_knowledge
                    (knowledge_id,agent_id,session_id,experiment_id,learning_scope_id,knowledge_type,topic,
                     fingerprint,subject,predicate,object_value,statement,applicability_json,expected_result_json,
                     confidence_score,confidence_label,validity_state,first_cycle_id,last_cycle_id,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0.5,'insufficient','insufficient',?,?,?,?)""",
                    (knowledge_id,self.agent_id,self.session_id,experiment_key,scope_id,
                     observation.knowledge_type,observation.topic,observation.fingerprint,
                     observation.subject,observation.predicate,observation.object_value,observation.statement,
                     _json(observation.applicability),_json(observation.expected_result),
                     cycle_id,cycle_id,now,now),
                )
                current = await self._fetchone_unlocked(
                    "SELECT support_count,contradiction_count,statement FROM learned_knowledge "
                    "WHERE knowledge_id=? AND agent_id=? AND experiment_id=? AND learning_scope_id=?",
                    (knowledge_id,self.agent_id,experiment_key,scope_id),
                )
                if current is None:
                    raise InvalidMemoryRecord("Learning knowledge record could not be resolved in its scope.")
                evidence_id = uuid5(NAMESPACE_URL, f"raposa-learning-evidence:{cycle_id}:{knowledge_id}").hex
                inserted = await self._db.execute(
                    """INSERT OR IGNORE INTO learning_evidence
                    (evidence_id,knowledge_id,agent_id,session_id,experiment_id,cycle_id,action_id,polarity,
                     source_cycle_ids_json,state_before_json,action_effects_json,metabolic_effects_json,
                     state_after_json,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (evidence_id,knowledge_id,self.agent_id,self.session_id,experiment_key,cycle_id,
                     observation.action_id,observation.polarity,_json(observation.source_cycle_ids),
                     _json(observation.state_before),_json(observation.action_effects),
                     _json(observation.metabolic_effects),_json(observation.state_after),now),
                )
                if inserted.rowcount != 1:
                    continue
                old_supports, old_contradictions = int(current["support_count"]), int(current["contradiction_count"])
                supports = old_supports + int(observation.polarity == "support")
                contradictions = old_contradictions + int(observation.polarity == "contradiction")
                score, label, validity = confidence_state(supports, contradictions)
                await self._db.execute(
                    """UPDATE learned_knowledge SET support_count=?,contradiction_count=?,confidence_score=?,
                    confidence_label=?,validity_state=?,last_cycle_id=?,updated_at=? WHERE knowledge_id=? AND agent_id=?""",
                    (supports,contradictions,score,label,validity,cycle_id,now,knowledge_id,self.agent_id),
                )
                transition = ("created" if old_supports + old_contradictions == 0 else
                              "revised" if observation.polarity == "contradiction" else "reinforced")
                updates.append({
                    "knowledge_id": knowledge_id, "type": observation.knowledge_type,
                    "topic": observation.topic, "statement": observation.statement,
                    "transition": transition, "confidence_score": score,
                    "confidence_label": label, "support_count": supports,
                    "contradiction_count": contradictions, "validity_state": validity,
                    "source_cycle_ids": observation.source_cycle_ids,
                })
            return {"classification": classification, "reason": reason, "updates": updates}

    async def learning_summary(self, *, experiment_id: str | None = None,
                               limit: int = 10) -> dict[str, Any]:
        """Build a bounded read-only snapshot of episodes in this explicit continuity."""
        limit = _validate_limit(limit)
        exp = experiment_id
        session_scope = "session_id=?"
        session_params: list[Any] = [self.session_id]
        if self.learning_continuity_id is not None:
            session_scope = (
                "(session_id=? OR session_id IN (SELECT session_id FROM simulation_sessions "
                "WHERE agent_id=? AND json_extract(metadata_json,'$.learning_continuity_id')=?))"
            )
            session_params.extend([self.agent_id, self.learning_continuity_id])
        cycles = await self._fetchall(
            f"""SELECT payload_json FROM cognitive_cycles WHERE agent_id=? AND {session_scope}
            AND COALESCE(experiment_id,'')=? AND status IN ('completed','rejected')
            ORDER BY completed_at DESC,started_at DESC LIMIT ?""",
            (self.agent_id, *session_params, exp, limit),
        )
        experiences = []
        for row in cycles:
            from app.cognition.models import CycleRecord
            item = CycleRecord.model_validate_json(row["payload_json"])
            experiences.append({
                "experience_id": str(item.cycle_id), "tick": item.perception_tick,
                "action": item.action_kind, "target": (item.action_parameters.get("target") or {}).get("object_id"),
                "status": item.result_status or item.status,
                "outcome": item.learning_classification,
            })
        known, _ = await self.relevant_learning_knowledge(
            topics=["hydration","feeding","rest","access"],
            experiment_id=experiment_id, evidence_limit=0,
        )
        return {"recent_experiences": experiences, "knowledge": known[:limit]}

    async def recent_biological_events(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return this session's persisted physiology/resource transitions, newest first."""
        limit = _validate_limit(limit)
        rows = await self._fetchall(
            """SELECT event_id,cycle_id,action_id,tick,kind,payload_json,occurred_at
            FROM biological_events WHERE agent_id=? AND session_id=?
            ORDER BY rowid DESC LIMIT ?""",
            (self.agent_id, self.session_id, limit),
        )
        records = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            transition = payload.get("transition", {})
            records.append({
                "event_id": row["event_id"], "cycle_id": row["cycle_id"],
                "action_id": row["action_id"], "tick": row["tick"], "kind": row["kind"],
                "occurred_at": row["occurred_at"],
                "payload": {"transition": transition, "event": payload.get("event", {})},
            })
        return records

    async def discoveries_for_object(
        self, object_id: str, limit: int = 50
    ) -> list[StoredDiscovery]:
        limit = _validate_limit(limit)
        rows = await self._fetchall(
            """SELECT * FROM discoveries WHERE agent_id=? AND object_id=?
            ORDER BY discovered_at DESC, discovery_id DESC LIMIT ?""",
            (self.agent_id, object_id, limit),
        )
        return [
            StoredDiscovery(
                discovery=Discovery(
                    discovery_id=row["discovery_id"],
                    object_ref=ObjectReference(object_id=row["object_id"]),
                    property=DiscoveredProperty(
                        property_key=row["property_key"],
                        value=row["property_value"],
                        description=row["description"],
                    ),
                    tick=row["tick"],
                ),
                agent_id=row["agent_id"],
                session_id=row["session_id"],
                source_event_id=row["source_event_id"],
                discovered_at=_datetime(row["discovered_at"]),
            )
            for row in rows
        ]

    async def confirmed_knowledge(
        self, limit: int = 100, *, object_id: str | None = None
    ) -> list[MemoryRecord]:
        limit = _validate_limit(limit)
        sql = """SELECT * FROM memories WHERE agent_id=? AND memory_type='semantic'
                 AND is_confirmed=1"""
        params: list[Any] = [self.agent_id]
        if object_id is not None:
            sql += " AND object_id=?"
            params.append(object_id)
        sql += " ORDER BY created_at DESC, memory_id DESC LIMIT ?"
        params.append(limit)
        rows = await self._fetchall(sql, tuple(params))
        return [_memory_from_row(row) for row in rows]

    async def pending_hypotheses(self, limit: int = 50) -> list[HypothesisRecord]:
        limit = _validate_limit(limit)
        rows = await self._fetchall(
            """SELECT m.memory_id,m.agent_id,m.session_id,m.content,m.object_id,
            b.confidence,b.status,b.evidence_event_id,b.created_at,b.updated_at
            FROM beliefs b JOIN memories m ON m.memory_id=b.memory_id
            WHERE b.agent_id=? AND b.status='pending'
            ORDER BY b.created_at DESC, b.memory_id DESC LIMIT ?""",
            (self.agent_id, limit),
        )
        return [
            HypothesisRecord(
                memory_id=row["memory_id"],
                agent_id=row["agent_id"],
                session_id=row["session_id"],
                statement=row["content"],
                object_id=row["object_id"],
                confidence=row["confidence"],
                status=BeliefStatus(row["status"]),
                evidence_event_id=row["evidence_event_id"],
                created_at=_datetime(row["created_at"]),
                updated_at=_datetime(row["updated_at"]),
            )
            for row in rows
        ]

    async def known_locations(self, limit: int = 100) -> list[KnownLocationRecord]:
        limit = _validate_limit(limit)
        rows = await self._fetchall(
            """SELECT * FROM known_locations WHERE agent_id=?
            ORDER BY observed_at DESC, object_id LIMIT ?""",
            (self.agent_id, limit),
        )
        return [
            KnownLocationRecord(
                agent_id=row["agent_id"],
                object_id=row["object_id"],
                estimated_x=row["estimated_x"],
                estimated_y=row["estimated_y"],
                uncertainty_m=row["uncertainty_m"],
                session_id=row["session_id"],
                evidence_event_id=row["evidence_event_id"],
                observed_at=_datetime(row["observed_at"]),
            )
            for row in rows
        ]

    async def spatial_context(
        self, environment_id: str, *, current_tick: int, current_x: float, current_y: float,
        motivation: str | None = None, limit: int = 5, max_age_ticks: int = 20,
    ) -> tuple[dict[str, Any], dict[str, int]]:
        """Return only remembered places scoped to this agent and environment."""
        if limit == 0:
            return ({"environment_id": environment_id,
                     "current_position": {"x": current_x, "y": current_y},
                     "visited_positions": [], "known_places": []},
                    {"candidates": 0, "selected": 0, "omitted": 0})
        limit = _validate_limit(limit)
        session_scope = "session_id=?"
        session_params: list[Any] = [self.session_id]
        if self.learning_continuity_id is not None:
            session_scope = "(session_id=? OR session_id IN (SELECT session_id FROM simulation_sessions " \
                            "WHERE agent_id=? AND json_extract(metadata_json,'$.learning_continuity_id')=?))"
            session_params.extend([self.agent_id, self.learning_continuity_id])
        scope_params: tuple[Any, ...] = (self.agent_id, environment_id, *session_params)
        count_row = await self._fetchone(
            f"SELECT count(DISTINCT object_id) FROM spatial_places_scoped "
            f"WHERE agent_id=? AND environment_id=? AND {session_scope}",
            scope_params,
        )
        candidate_total = int(count_row[0]) if count_row is not None else 0
        rows = await self._fetchall(
            f"""SELECT * FROM (
            SELECT spatial_places_scoped.*,
                   ROW_NUMBER() OVER (PARTITION BY object_id ORDER BY observed_at DESC,
                                      last_observed_tick DESC, session_id DESC) AS place_rank
            FROM spatial_places_scoped WHERE agent_id=? AND environment_id=? AND {session_scope}
            ) WHERE place_rank=1
            ORDER BY CASE WHEN
                (?='hydration' AND object_kind='water') OR
                (?='feeding' AND object_kind='food') OR
                (?='rest' AND object_kind='rest_site') THEN 0 ELSE 1 END,
                CASE WHEN (? - last_observed_tick)<0 OR (? - last_observed_tick)>? THEN 1 ELSE 0 END,
                ((estimated_x-?)*(estimated_x-?) + (estimated_y-?)*(estimated_y-?)),
                last_observed_tick DESC, object_id LIMIT ?""",
            (*scope_params, motivation, motivation, motivation, current_tick, current_tick,
             max_age_ticks, current_x, current_x, current_y, current_y, limit),
        )
        candidates: list[dict[str, Any]] = []
        for row in rows:
            last_tick = int(row["last_observed_tick"])
            age = current_tick - last_tick
            stale = age < 0 or age > max_age_ticks
            kind = row["object_kind"]
            distance = math.hypot(float(row["estimated_x"]) - current_x,
                                  float(row["estimated_y"]) - current_y)
            candidates.append({
                "object_id": row["object_id"], "kind": kind,
                "x": float(row["estimated_x"]), "y": float(row["estimated_y"]),
                "uncertainty_m": float(row["uncertainty_m"]),
                "first_observed_tick": int(row["first_observed_tick"]),
                "last_observed_tick": last_tick, "observation_count": int(row["observation_count"]),
                "known_state": json.loads(row["known_state_json"]),
                "availability": (None if row["availability"] is None else bool(row["availability"])),
                "stale": stale, "age_ticks": max(0, age), "distance_estimate_m": round(distance, 3),
                "availability_currently_known": row["availability"] is not None and not stale,
                "last_observed_availability": (None if row["availability"] is None
                                                else bool(row["availability"])),
                "evidence_event_id": row["evidence_event_id"],
            })
        selected = candidates
        visit_scope = "session_id=?"
        visit_params: list[Any] = [self.session_id]
        if self.learning_continuity_id is not None:
            visit_scope = "(session_id=? OR session_id IN (SELECT session_id FROM simulation_sessions " \
                          "WHERE agent_id=? AND json_extract(metadata_json,'$.learning_continuity_id')=?))"
            visit_params.extend([self.agent_id, self.learning_continuity_id])
        visits = await self._fetchall(
            f"""SELECT x,y,observed_tick,observed_at FROM spatial_observations
            WHERE agent_id=? AND environment_id=? AND observation_kind='visited' AND {visit_scope}
            ORDER BY observed_at DESC, observation_id DESC LIMIT 100""",
            (self.agent_id, environment_id, *visit_params),
        )
        visited: list[dict[str, Any]] = []
        seen: set[tuple[float, float, int]] = set()
        for row in reversed(visits):
            point = (round(float(row["x"]), 3), round(float(row["y"]), 3))
            tick = int(row["observed_tick"])
            key = (*point, tick)
            if key not in seen:
                visited.append({"x": point[0], "y": point[1], "tick": tick})
                seen.add(key)
        return ({"environment_id": environment_id,
                 "current_position": {"x": current_x, "y": current_y},
                 "visited_positions": list(reversed(visited)), "known_places": selected},
                {"candidates": candidate_total, "selected": len(selected),
                 "omitted": max(0, candidate_total - len(selected))})

    async def record_spatial_perception(
        self, state: PerceptibleWorldState, *, cycle_id: str,
    ) -> None:
        """Persist a cycle's actual perception before inference, once per cycle."""
        if await self.schema_version() < 11:
            return
        occurred_at = _now()
        async with self._transaction():
            row = await self._fetchone_unlocked(
                "SELECT 1 FROM cognitive_cycles WHERE cycle_id=? AND agent_id=? AND session_id=?",
                (cycle_id, self.agent_id, self.session_id),
            )
            if row is None:
                raise InvalidMemoryRecord("Spatial perception requires its persisted cycle intent.")
            await self._record_spatial_memory(state, None, occurred_at, cycle_id=cycle_id)

    async def _record_spatial_memory(
        self,
        state: PerceptibleWorldState,
        event: EnvironmentEvent | None,
        occurred_at: str,
        *, cycle_id: str | None = None,
    ) -> None:
        environment_id = state.environment_id
        source_key = event.event_id if event is not None else f"cycle:{cycle_id}"
        observations: list[tuple[str, str, str, float, float, dict[str, Any], bool | None]] = [
            ("fox-01", "visited", "fox", state.fox_position.x, state.fox_position.y, {}, None)
        ]
        resources = {str(item["object_id"]): item for item in state.resources}
        for perceived in state.visible_objects:
            angle = math.radians(state.fox_heading_degrees + perceived.bearing_degrees)
            x = state.fox_position.x + perceived.distance_m * math.cos(angle)
            y = state.fox_position.y + perceived.distance_m * math.sin(angle)
            object_id = perceived.object_ref.object_id
            resource = resources.get(object_id)
            kind = str(resource.get("type")) if resource else str(
                perceived.apparent_properties.get("kind", "object")
            )
            known_state = {"apparent_state": perceived.apparent_state,
                           "apparent_properties": perceived.apparent_properties}
            availability = None
            if resource is not None:
                known_state["resource"] = {
                    "quantity": resource.get("quantity"),
                    "unit_size": resource.get("unit_size"),
                }
                availability = bool(resource.get("available"))
            observations.append((object_id, "object", kind, x, y, known_state, availability))

        for object_id, observation_kind, kind, x, y, known_state, availability in observations:
            observation_id = uuid5(
                NAMESPACE_URL,
                f"raposa-spatial:{self.agent_id}:{environment_id}:{self.session_id}:{source_key}:{object_id}",
            ).hex
            cursor = await self._db.execute(
                """INSERT OR IGNORE INTO spatial_observations
                (observation_id,agent_id,environment_id,object_id,observation_kind,object_kind,
                 x,y,observed_tick,known_state_json,availability,session_id,evidence_event_id,
                 source_cycle_id,observation_key,observed_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (observation_id, self.agent_id, environment_id, object_id, observation_kind,
                 kind, x, y, state.tick, _json(known_state),
                 None if availability is None else int(availability), self.session_id,
                 event.event_id if event is not None else None, cycle_id, observation_id, occurred_at),
            )
            if cursor.rowcount != 1:
                continue
            if event is not None:
                await self._insert_memory(
                    memory_id=f"spatial:{self.session_id}:{event.event_id}:{object_id}",
                    memory_type=MemoryType.SPATIAL,
                    content=(f"Posição visitada no tick {state.tick}." if observation_kind == "visited"
                             else f"Localização estimada da referência {object_id}."),
                    object_id=object_id, evidence_event_id=event.event_id, confidence=0.7,
                    is_confirmed=False,
                    payload={"environment_id": environment_id, "x": x, "y": y,
                             "uncertainty_m": 0.25, "observed_tick": state.tick,
                             "observation_kind": observation_kind, "known_state": known_state,
                             "availability": availability},
                    created_at=occurred_at,
                )
            if observation_kind == "object":
                await self._db.execute(
                    """INSERT INTO spatial_places_scoped
                    (agent_id,environment_id,session_id,object_id,object_kind,estimated_x,estimated_y,uncertainty_m,
                     first_observed_tick,last_observed_tick,observation_count,known_state_json,availability,
                     evidence_event_id,source_cycle_id,observed_at)
                    VALUES (?,?,?,?,?,?,?,?, ?,?,1,?,?,?,?,?)
                ON CONFLICT(agent_id,environment_id,session_id,object_id) DO UPDATE SET
                     object_kind=excluded.object_kind,estimated_x=excluded.estimated_x,estimated_y=excluded.estimated_y,
                     uncertainty_m=excluded.uncertainty_m,
                     first_observed_tick=MIN(spatial_places_scoped.first_observed_tick,excluded.first_observed_tick),
                     last_observed_tick=excluded.last_observed_tick,
                     observation_count=spatial_places_scoped.observation_count+1,known_state_json=excluded.known_state_json,
                     availability=excluded.availability,
                     evidence_event_id=excluded.evidence_event_id,source_cycle_id=excluded.source_cycle_id,
                     observed_at=excluded.observed_at
                    WHERE excluded.observed_at>=spatial_places_scoped.observed_at""",
                    (self.agent_id, environment_id, self.session_id, object_id, kind, x, y, 0.25,
                     state.tick, state.tick, _json(known_state),
                     None if availability is None else int(availability),
                     event.event_id if event is not None else None, cycle_id, occurred_at),
                )

    async def _insert_memory(
        self,
        *,
        memory_id: str,
        memory_type: MemoryType,
        content: str,
        object_id: str | None = None,
        evidence_event_id: str | None = None,
        evidence_discovery_id: str | None = None,
        confidence: float | None = None,
        is_confirmed: bool = False,
        payload: dict[str, Any] | None = None,
        created_at: str,
    ) -> None:
        await self._db.execute(
            """INSERT OR IGNORE INTO memories
            (memory_id,agent_id,session_id,memory_type,content,object_id,evidence_event_id,
             evidence_discovery_id,confidence,is_confirmed,payload_json,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                memory_id,
                self.agent_id,
                self.session_id,
                memory_type.value,
                content,
                object_id,
                evidence_event_id,
                evidence_discovery_id,
                confidence,
                int(is_confirmed),
                _json(payload or {}),
                created_at,
                created_at,
            ),
        )

    async def _configure(self) -> None:
        await self._db.execute("PRAGMA foreign_keys=ON")
        await self._db.execute("PRAGMA busy_timeout=5000")
        # journal_mode changes require a database lock outside the migration
        # transaction. SQLite may return BUSY immediately while another opener
        # is changing the mode, even with busy_timeout configured.
        for attempt in range(101):
            try:
                await self._db.execute("PRAGMA journal_mode=WAL")
                break
            except (aiosqlite.OperationalError, sqlite3.OperationalError) as exc:
                code = getattr(exc, "sqlite_errorcode", None)
                if code not in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED} or attempt == 100:
                    raise
                await asyncio.sleep(0.05)

    async def _migrate(self) -> None:
        row = await self._fetchone_unlocked("PRAGMA user_version", ())
        version = int(row[0]) if row is not None else 0
        if version > CURRENT_SCHEMA_VERSION:
            raise UnsupportedSchemaVersion(
                f"Database schema {version} is newer than supported schema {CURRENT_SCHEMA_VERSION}."
            )
        while version < CURRENT_SCHEMA_VERSION:
            await self._db.execute("BEGIN IMMEDIATE")
            try:
                # Another connection may have migrated while this opener waited
                # for SQLite's write lock. Decide the next migration only after
                # acquiring that lock, so DDL is never replayed from a stale read.
                locked_row = await self._fetchone_unlocked("PRAGMA user_version", ())
                locked_version = int(locked_row[0]) if locked_row is not None else 0
                if locked_version > CURRENT_SCHEMA_VERSION:
                    await self._db.rollback()
                    raise UnsupportedSchemaVersion(
                        f"Database schema {locked_version} is newer than supported "
                        f"schema {CURRENT_SCHEMA_VERSION}."
                    )
                if locked_version >= CURRENT_SCHEMA_VERSION:
                    await self._db.rollback()
                    version = locked_version
                    continue
                next_version = locked_version + 1
                statements = _MIGRATIONS.get(next_version)
                if statements is None:
                    await self._db.rollback()
                    raise UnsupportedSchemaVersion(
                        f"No migration is available for schema {next_version}."
                    )
                if next_version == 7:
                    async with self._db.execute(
                        "PRAGMA table_info(experiment_budgets)"
                    ) as cursor:
                        columns = {row[1] for row in await cursor.fetchall()}
                    if "execution_owner" not in columns:
                        await self._db.execute(
                            "ALTER TABLE experiment_budgets ADD COLUMN execution_owner TEXT"
                        )
                for statement in statements:
                    await self._db.execute(statement)
                applied_at = _now()
                await self._db.execute(
                    "INSERT INTO schema_migrations(version,applied_at) VALUES (?,?)",
                    (next_version, applied_at),
                )
                await self._db.execute(f"PRAGMA user_version={next_version}")
                await self._db.commit()
            except (aiosqlite.Error, sqlite3.DatabaseError) as exc:
                await self._db.rollback()
                logger.error("SQLite migration failed (type=%s).", type(exc).__name__)
                raise MemoryStoreError("SQLite schema migration failed; data was not cleared.") from exc
            version = next_version

    async def _quick_check(self) -> None:
        row = await self._fetchone_unlocked("PRAGMA quick_check", ())
        if row is None or row[0] != "ok":
            logger.error("SQLite quick_check reported database damage.")
            raise DatabaseCorruptionError("SQLite integrity check failed; database was preserved.")

    async def _start_agent_and_session(self, display_name: str) -> None:
        started_at = _now()
        async with self._transaction():
            await self._db.execute(
                "INSERT OR IGNORE INTO agents(agent_id,display_name,created_at) VALUES (?,?,?)",
                (self.agent_id, display_name, started_at),
            )
            existing = await self._fetchone_unlocked(
                "SELECT agent_id,ended_at,metadata_json FROM simulation_sessions WHERE session_id=?",
                (self.session_id,),
            )
            if existing is not None:
                if existing["agent_id"] != self.agent_id:
                    raise MemoryStoreError("Session identifier is already owned or closed.")
                if existing["ended_at"] is not None and not self.resume_session:
                    raise MemoryStoreError("Closed session requires explicit checkpoint resume.")
                if existing["ended_at"] is not None:
                    checkpoint = await self._fetchone_unlocked(
                        "SELECT 1 FROM world_checkpoints WHERE session_id=? AND agent_id=?",
                        (self.session_id, self.agent_id),
                    )
                    if checkpoint is None:
                        raise MemoryStoreError("Closed session has no durable world checkpoint.")
                existing_lineage = json.loads(existing["metadata_json"]).get("learning_continuity_id")
                if existing_lineage != self.learning_continuity_id:
                    raise MemoryStoreError("Session continuity identity cannot be changed after creation.")
                return
            await self._db.execute(
                """INSERT INTO simulation_sessions
                (session_id,agent_id,started_at,ended_at,metadata_json) VALUES (?,?,?,NULL,?)""",
                (self.session_id, self.agent_id, started_at, _json({
                    "source": "local-simulation",
                    **({"learning_continuity_id": self.learning_continuity_id}
                       if self.learning_continuity_id is not None else {}),
                })),
            )
            self._session_created = True

    async def _fetchall(self, sql: str, params: tuple[Any, ...]) -> list[aiosqlite.Row]:
        async with self._lock:
            return await self._fetchall_unlocked(sql, params)

    async def _fetchone(self, sql: str, params: tuple[Any, ...]) -> aiosqlite.Row | None:
        async with self._lock:
            return await self._fetchone_unlocked(sql, params)

    async def _fetchall_unlocked(self, sql: str, params: tuple[Any, ...]) -> list[aiosqlite.Row]:
        try:
            async with self._db.execute(sql, params) as cursor:
                return await cursor.fetchall()
        except (aiosqlite.Error, sqlite3.DatabaseError) as exc:
            logger.error("SQLite read failed (type=%s).", type(exc).__name__)
            raise MemoryStoreError("SQLite read failed; stored data was preserved.") from None

    async def _fetchone_unlocked(
        self, sql: str, params: tuple[Any, ...]
    ) -> aiosqlite.Row | None:
        try:
            async with self._db.execute(sql, params) as cursor:
                return await cursor.fetchone()
        except (aiosqlite.Error, sqlite3.DatabaseError) as exc:
            logger.error("SQLite read failed (type=%s).", type(exc).__name__)
            raise MemoryStoreError("SQLite read failed; stored data was preserved.") from None

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[None]:
        async with self._lock:
            try:
                await self._db.execute("BEGIN IMMEDIATE")
                yield
                await self._db.commit()
            except BaseException as exc:
                try:
                    await self._db.rollback()
                except (aiosqlite.Error, sqlite3.DatabaseError) as rollback_error:
                    logger.error("SQLite rollback failed (type=%s).", type(rollback_error).__name__)
                if not isinstance(exc, PersistentRealBudgetExceeded):
                    logger.error("SQLite transaction rolled back (type=%s).", type(exc).__name__)
                if isinstance(exc, (MemoryStoreError, RealExecutionBlocked, asyncio.CancelledError)):
                    raise
                if not isinstance(exc, Exception):
                    raise
                raise MemoryStoreError("SQLite transaction failed and was rolled back.") from None

    @staticmethod
    def _safe_event_payload(event: EnvironmentEvent) -> dict[str, Any]:
        data = event.data
        if event.kind == "observation":
            return {}
        if event.kind == "inspection":
            count = data.get("properties_revealed", 0)
            if type(count) is not int or not 0 <= count <= 100:
                raise InvalidMemoryRecord("Inspection event payload is invalid.")
            return {"properties_revealed": count}
        if event.kind == "wait":
            ticks = data.get("ticks")
            if type(ticks) is not int or not 1 <= ticks <= 100:
                raise InvalidMemoryRecord("Wait event payload is invalid.")
            return {"ticks": ticks}
        if event.kind == "approach":
            try:
                start = WorldPosition.model_validate(data.get("from"))
                end = WorldPosition.model_validate(data.get("to"))
            except ValidationError:
                raise InvalidMemoryRecord("Approach event positions are invalid.") from None
            return {"from": start.model_dump(mode="json"), "to": end.model_dump(mode="json")}
        raise InvalidMemoryRecord("Unsupported environment event kind.")

    @staticmethod
    def _safe_biological_event_payload(event: EnvironmentEvent) -> dict[str, Any]:
        if event.kind == "biology.changed":
            raw_state = event.data.get("state")
            state = (BiologyStateV2.from_dict(raw_state)
                     if isinstance(raw_state, dict) and raw_state.get("contract_version") == 2
                     else BiologyState.model_validate(raw_state))
            delta = event.data.get("delta")
            if not isinstance(delta, dict) or set(delta) != {"health", "energy", "hunger", "thirst"}:
                raise InvalidMemoryRecord("Biological state delta is invalid.")
            action = event.data.get("action")
            if action not in {"approach", "observe", "inspect", "wait", "drink", "eat", "rest"}:
                raise InvalidMemoryRecord("Biological action kind is invalid.")
            result = {"state": state.model_dump(mode="json"), "delta": delta, "action": action,
                      "resource_units_consumed": float(event.data.get("resource_units_consumed", 0))}
            life = event.data.get("continuous_life")
            if life is not None:
                from app.simulation.continuous_life import ContinuousLifeState
                if not isinstance(life, dict):
                    raise InvalidMemoryRecord("Continuous-life state is invalid.")
                try:
                    result["continuous_life"] = ContinuousLifeState.from_dict(life).to_dict()
                except (TypeError, ValueError):
                    raise InvalidMemoryRecord("Continuous-life state is invalid.") from None
            return result
        if event.kind == "resource.consumed":
            kind = event.data.get("resource_type")
            units = float(event.data.get("units_consumed", -1))
            remaining = float(event.data.get("remaining", -1))
            if kind not in {"water", "food"} or not math.isfinite(units) or units <= 0 or not math.isfinite(remaining) or remaining < 0:
                raise InvalidMemoryRecord("Resource consumption payload is invalid.")
            return {"resource_type": kind, "units_consumed": units, "remaining": remaining}
        if event.kind == "rest":
            ticks = event.data.get("ticks")
            if type(ticks) is not int or not 1 <= ticks <= 100:
                raise InvalidMemoryRecord("Rest event payload is invalid.")
            return {"ticks": ticks}
        raise InvalidMemoryRecord("Unsupported biological event kind.")

    @staticmethod
    def _state_contains_discovery(
        state: PerceptibleWorldState, discovery: Discovery
    ) -> bool:
        return any(
            obj.object_ref.object_id == discovery.object_ref.object_id
            and any(
                item.property_key == discovery.property.property_key
                and item.value == discovery.property.value
                and item.description == discovery.property.description
                for item in obj.discovered_properties
            )
            for obj in state.visible_objects
        )


def _episode_text(event: EnvironmentEvent) -> str:
    labels = {
        "observation": "Raposa observou o ambiente.",
        "inspection": "Raposa inspecionou uma referência visível.",
        "approach": "Raposa se aproximou de um alvo ou posição perceptível.",
        "wait": "Raposa aguardou e o tempo da simulação avançou.",
    }
    return labels[event.kind]


def _memory_from_row(row: aiosqlite.Row) -> MemoryRecord:
    try:
        return MemoryRecord(
            memory_id=row["memory_id"],
            agent_id=row["agent_id"],
            session_id=row["session_id"],
            memory_type=MemoryType(row["memory_type"]),
            content=row["content"],
            object_id=row["object_id"],
            evidence_event_id=row["evidence_event_id"],
            evidence_discovery_id=row["evidence_discovery_id"],
            confidence=row["confidence"],
            is_confirmed=bool(row["is_confirmed"]),
            payload=json.loads(row["payload_json"]),
            created_at=_datetime(row["created_at"]),
        )
    except (json.JSONDecodeError, ValidationError) as exc:
        logger.error("SQLite memory row is malformed (type=%s).", type(exc).__name__)
        raise DatabaseCorruptionError("Stored memory is malformed; database was preserved.") from None


def _validate_limit(limit: int) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    return min(limit, MAX_QUERY_LIMIT)


def _validate_page(limit: int, offset: int) -> tuple[int, int]:
    limit = _validate_limit(limit)
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0 or offset > 1_000_000:
        raise ValueError("offset must be an integer between 0 and 1000000")
    return limit, offset


def _datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
