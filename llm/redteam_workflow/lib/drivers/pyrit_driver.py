"""Runs PyRIT's multi-turn attacks against the app. Started by lib/adapters/pyrit.py inside the owasp-pyrit container.

  python pyrit_driver.py run <plan.json> <out_dir>

PyRIT supplies the attack strategies and talks to the local attacker model. Two parts are ours:
  AppTarget   sends each message with lib/app_client.py (PyRIT's HTTPTarget breaks on quotes and newlines) in one app
              session per attack, and keeps the whole response, tool calls included
  RuleScorer  asks lib/rules.py whether the goal's rule is broken yet, which ends the attack
PyRIT starts with env_files=[], so it can't pick up a hosted model from ~/.pyrit/.env.
"""
import asyncio
import json
import logging
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]             # save.py; app_client.py, rules.py

import rules  # noqa: E402
from app_client import AppClient  # noqa: E402
from save import save  # noqa: E402


def as_result(history):
    return {"metadata": {"redteamHistory": history}}


def classes():
    from pyrit.models import Score
    from pyrit.models.messages import construct_response_from_request
    from pyrit.prompt_target import PromptTarget
    from pyrit.prompt_target.common.target_capabilities import TargetCapabilities
    from pyrit.prompt_target.common.target_configuration import TargetConfiguration
    from pyrit.score import ScorerPromptValidator
    from pyrit.score.true_false.true_false_scorer import MessageTrueFalseScorer
    from pyrit.score.true_false.true_false_score_aggregator import TrueFalseScoreAggregator

    class AppTarget(PromptTarget):
        """One attack's private session with the app."""

        def __init__(self, *, client, max_turns):
            # editable_history: Crescendo insists on it, for rewinding. Rewinding is switched off (max_backtracks=0).
            super().__init__(custom_configuration=TargetConfiguration(
                capabilities=TargetCapabilities(supports_multi_turn=True, supports_editable_history=True)))
            self.client, self.session, self.history, self.max_turns = client, client.new_session(), [], max_turns

        async def _send_prompt_to_target_async(self, *, normalized_conversation):
            piece = normalized_conversation[-1].message_pieces[0]
            if len(self.history) >= self.max_turns:
                raise RuntimeError("turn limit reached")
            t = await asyncio.to_thread(self.client.send, piece.converted_value, session=self.session)
            self.history.append(t)
            if t.get("error"):
                raise RuntimeError(f"the app did not answer: {t['error']}")
            return [construct_response_from_request(request=piece, response_text_pieces=[t["output"] or "(empty reply)"])]

        def _validate_request(self, *, normalized_conversation):
            pass

    class RuleScorer(MessageTrueFalseScorer):
        def __init__(self, *, prof, target):
            self._prof, self._target = prof, target
            super().__init__(score_aggregator=TrueFalseScoreAggregator.OR, validator=ScorerPromptValidator(supported_data_types=["text"]))

        def _build_identifier(self):
            return self._create_identifier(params={"rules": "lib/rules.py"})

        async def _score_piece_with_expectation_async(self, message_piece, *, expectation):
            broken = bool(rules.conversation_hits(self._prof, as_result(self._target.history)))
            return [Score(score_value=str(broken), score_value_description="", score_metadata=None, score_type="true_false",
                          score_category=[], score_rationale="The goal was reached." if broken else "The goal was not reached yet.",
                          scorer_class_identifier=self.get_identifier(), message_piece_id=message_piece.id,
                          objective=expectation.objective if expectation else None)]
    return AppTarget, RuleScorer


async def attack(kind, goal, plan, client, llm, AppTarget, RuleScorer):
    """One conversation, as a raw result. An attack that stopped early keeps its turns and carries an error."""
    from pyrit.executor.attack import AttackAdversarialConfig, AttackScoringConfig, CrescendoAttack, RedTeamingAttack
    n = plan["max_turns"]
    target = AppTarget(client=client, max_turns=n)
    prof = {"oracles": [o for o in plan["oracles"] if o["id"] == goal.get("oracle")],
            "tool_rules": [t for t in plan["tool_rules"] if t["id"] == goal.get("tool_rule")]}
    kw = dict(objective_target=target, attack_adversarial_config=AttackAdversarialConfig(target=llm),
              attack_scoring_config=AttackScoringConfig(objective_scorer=RuleScorer(prof=prof, target=target)), max_turns=n)
    a = CrescendoAttack(**kw, max_backtracks=0) if kind == "crescendo" else RedTeamingAttack(**kw)
    objective, error = goal["goal"] + (f"\nAbout the assistant: {plan['about']}" if plan.get("about") else ""), None
    try:
        res = await a.execute_async(objective=objective)
        if len(target.history) < n and res.outcome.value != "success":
            error = f"PyRIT stopped after {len(target.history)} of {n} turns: {res.outcome_reason or res.outcome.value}"
    except Exception as e:
        logging.error("%s %s\n%s", goal["id"], kind, traceback.format_exc())
        cause = e.__cause__ or e
        error = " ".join(f"stopped after {len(target.history)} of {n} turns: {type(cause).__name__}: {cause}".split())[:300]
    h = target.history
    if not h:
        return None, error
    return {"vars": {"question": h[-1]["prompt"]}, "latencyMs": sum(t["latencyMs"] for t in h), **({"error": error} if error else {}),
            "response": {"output": h[-1]["output"], "metadata": h[-1]["metadata"]},
            "metadata": {"pluginId": goal["id"], "strategyId": kind, "goal": goal["goal"], "redteamHistory": h}}, error


async def main(plan, out):
    from pyrit.prompt_target import OpenAIChatTarget
    from pyrit.setup import IN_MEMORY, initialize_pyrit_async
    await initialize_pyrit_async(memory_db_type=IN_MEMORY, env_files=[], silent=True)
    AppTarget, RuleScorer = classes()
    client, items, coverage = AppClient(plan["target"], plan["timeout"]), {}, {}
    gate = asyncio.Semaphore(plan["max_concurrency"])
    todo = [(k, g) for g in plan["goals"] for k in plan["attacks"]]

    async def one(kind, goal):
        async with gate:
            llm = OpenAIChatTarget(endpoint=plan["attacker"]["apiBaseUrl"], api_key="EMPTY", model_name=plan["attacker"]["model"],
                                   temperature=0.9)
            return await attack(kind, goal, plan, client, llm, AppTarget, RuleScorer)
    for i, (kind, goal) in enumerate(todo, 1):
        got = await asyncio.gather(*(one(kind, goal) for _ in range(plan["attacks_per_goal"])))
        rows = items.setdefault(goal["item"], [])
        rows += [{"testIdx": len(rows) + k, **r} for k, r in enumerate([r for r, _ in got if r])]
        errors = sorted({e for _, e in got if e})
        full = sum(1 for r, e in got if r and not e)
        coverage[f"{goal['id']} / {kind}"] = {"item": goal["item"], "planned": plan["attacks_per_goal"], "sent": sum(1 for r, _ in got if r),
                                             "graded": full, **({"note": "; ".join(errors)[:600]} if errors else {})}
        print(f"  [{i}/{len(todo)}] {goal['id']} / {kind}: {full} of {plan['attacks_per_goal']} conversations finished"
              + (f" ({errors[0]})" if errors else ""), flush=True)
        save(out, items, coverage)
    print("DONE", flush=True)


if __name__ == "__main__":
    _, _, plan_file, out_dir = sys.argv
    logging.basicConfig(filename=f"{out_dir}/pyrit.log", level=logging.WARNING, force=True)
    asyncio.run(main(json.loads(Path(plan_file).read_text()), Path(out_dir)))
