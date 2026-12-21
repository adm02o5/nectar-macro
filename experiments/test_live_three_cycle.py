"""Unit checks for the experimental finite harness, no live Sober."""
from pathlib import Path
from types import SimpleNamespace
import os
import unittest
from unittest.mock import patch

from experiments import live_three_cycle as test


class BoundedCycleTest(unittest.TestCase):
    def completed(self,ledger,n):
        ledger.event("Возрождение у улья")
        ledger.event("Вижу синие цветы • сбор")
        ledger.event("Рюкзак 10.0%")
        ledger.event("Лимит времени")
        ledger.event("Возврат и конвертация")
        ledger.item.update(own_hive=True,empty_after=True)
        ledger.event(f"Цикл {n} завершён • продолжаю сбор")

    def test_exact_three_stops_without_starting_fourth(self):
        ledger=test.CycleLedger()
        self.completed(ledger,1)
        self.completed(ledger,2)
        with self.assertRaises(test.Done):
            self.completed(ledger,3)
        self.assertEqual(len(ledger.done),3)
        self.assertTrue(all(x["gather_end"]=="Лимит времени" for x in ledger.done))

    def test_no_cycle_count_without_new_pollen_or_confirmed_hive(self):
        ledger=test.CycleLedger()
        ledger.item.update(field=True,gather_end="Порог заполнения",own_hive=True,
                           empty_after=True,returning=True)
        with self.assertRaises(RuntimeError):
            ledger.event("Цикл 1 завершён")
        ledger.item["pollen_before"]=500
        ledger.item["own_hive"]=False
        with self.assertRaises(RuntimeError):
            ledger.event("Цикл 1 завершён")
        self.assertFalse(ledger.done)

    def test_disabled_shadow_never_reads_frame(self):
        observer=test.ShadowSink(False)
        frame=None
        self.assertIsNone(observer.offer(frame,"landing",0.,1))
        self.assertFalse(observer.offers)

    def test_existing_user_sober_blocks_before_model_or_launch(self):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR":str(Path.cwd())}), \
             patch.object(test,"load_plan"),patch.object(test,"sober_ids",return_value={"123"}), \
             patch.object(test.Session,"start") as start, patch.object(test,"ShadowSink") as shadow:
            with self.assertRaisesRegex(RuntimeError,"Existing Sober"):
                test.main_test(SimpleNamespace(gather_cap=3.,run_live=True,shadow=True))
        start.assert_not_called()
        shadow.assert_not_called()


class ExactReturnTraceTest(unittest.TestCase):
    def test_bounded_private_pairs_without_new_capture_or_control(self):
        import json
        import numpy as np
        import tempfile
        from experiments.return_decision_trace import ReturnDecisionTrace
        first="Ищу выход • направление A, шаг 3/20, площадка 615"
        final="Нет движения • проход D, шаг 8/24, отход уже использован на A, площадка None"
        source=[True]
        trace=ReturnDecisionTrace(lambda:source[0],lambda:42.5)
        before=np.zeros((1040,1280,3),np.uint8)
        current=np.full_like(before,35)
        self.assertEqual(trace.compare(lambda a,b:(a is before) and (b is current),before,current),True)
        for cycle in range(1,11):
            for _ in range(4):
                # Every actual decision sees a new stock comparison; a final
                # decision must not lend a stale pair to the next cycle.
                trace.compare(lambda a,b:True,before.copy(),current.copy())
                trace.event(first,cycle)
                trace.compare(lambda a,b:True,before.copy(),current.copy())
                trace.event(final,cycle)
                trace.event("unrelated event",cycle)
        self.assertEqual(len(trace.pairs),6)  # two pairs per permitted cycle
        source[0]=False
        denied=ReturnDecisionTrace(lambda:source[0],lambda:0.)
        denied.compare(lambda a,b:True,before,current)
        denied.event(first,1)
        self.assertFalse(denied.pairs)
        with tempfile.TemporaryDirectory() as folder:
            trace.export(folder)
            result=json.loads((Path(folder)/"return-decisions.json").read_text())
            self.assertEqual(len(list(Path(folder).glob("*.png"))),12)
            self.assertEqual(result[0]["stage"],"final-D-stop")
            self.assertEqual(result[0]["time_s"],42.5)
            self.assertEqual([s["name"] for s in result[0]["samples"]],["previous","decision"])

    def test_no_evidence_from_a_prior_stall_when_latest_comparison_moves(self):
        import numpy as np
        from experiments.return_decision_trace import ReturnDecisionTrace
        trace=ReturnDecisionTrace(lambda:True,lambda:5.)
        f=np.zeros((1040,1280,3),np.uint8)
        trace.compare(lambda a,b:True,f,f)
        trace.compare(lambda a,b:False,f,f)
        trace.event("Ищу выход • направление A, шаг 3/20, площадка None",1)
        self.assertFalse(trace.pairs)


class StationaryPreflightTest(unittest.TestCase):
    def state(self,empty=False,count=None,honey=False,stop=False):
        return {"empty":empty,"count":count,"honey":honey,"stop":stop}

    def test_recaptures_until_two_safely_confirmed_old_states(self):
        from unittest.mock import Mock,call
        io=Mock()
        no,old=self.state(),self.state(count=(120,4200),honey=True)
        sample=Mock(side_effect=[no,old,no,old,old])
        self.assertEqual(test.stationary_preflight(io,sample,lambda:0),"old-pollen")
        self.assertEqual(io.hold.call_args_list,[call("",.55)]*4)
        self.assertEqual(sample.call_count,5)

    def test_unknown_or_pollen_disagreement_never_authorizes_reset_or_conversion(self):
        from unittest.mock import Mock,call
        io=Mock()
        uncertain=self.state(empty=True,count=(120,4200))
        sample=Mock(return_value=uncertain)
        self.assertIsNone(test.stationary_preflight(io,sample,lambda:0))
        self.assertEqual(io.hold.call_args_list,[call("",.55)]*7)
        self.assertEqual(sample.call_count,8)

    def test_regular_empty_still_confirmed_without_extra_actions(self):
        from unittest.mock import Mock,call
        io=Mock()
        sample=Mock(return_value=self.state(empty=True))
        self.assertEqual(test.stationary_preflight(io,sample,lambda:0),"empty")
        self.assertEqual(io.hold.call_args_list,[call("",.55)])
