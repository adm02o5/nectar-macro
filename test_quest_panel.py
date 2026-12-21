"""Quest panel regressions: no Sober or game inputs, only Tk and mock sessions."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from quest_panel import BEAR_NAMES, PORTRAIT_DIR, built_in_path, load_portrait
from quests import BLACK_ROUTE


class QuestRouteTest(unittest.TestCase):
    def test_builtin_route_requires_confirmed_slot_two_and_matching_npc(self):
        self.assertTrue(built_in_path("Black Bear",BLACK_ROUTE,2,False))
        self.assertEqual(built_in_path("Black Bear",BLACK_ROUTE,6,False)[1],["D",1.68])
        self.assertEqual(built_in_path("Black Bear",BLACK_ROUTE,2,False)[1],["D",6.2])
        self.assertFalse(built_in_path("Black Bear",BLACK_ROUTE,6,True))
        self.assertFalse(built_in_path("Black Bear",BLACK_ROUTE,3,False))
        self.assertFalse(built_in_path("Black Bear",BLACK_ROUTE,None,False))
        self.assertFalse(built_in_path("Black Bear",BLACK_ROUTE,2,True))
        self.assertFalse(built_in_path("Brown Bear",BLACK_ROUTE,2,False))
        self.assertFalse(built_in_path("Black Bear","W 3",2,False))


@unittest.skipUnless(os.environ.get("NECTAR_TEST_XVFB")=="1","run only in isolated Xvfb")
class QuestPanelTest(unittest.TestCase):
    def setUp(self):
        import app
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch("app.CONFIG",app.ROOT/"config.default.json"))
        stack.enter_context(patch("editor.FILE",Path("/dev/null/no-plans.json")))
        stack.enter_context(patch("quests.ROOT",Path("/dev/null/no-quest-journal")))
        stack.enter_context(patch("app.existing_session",return_value=None))
        stack.enter_context(patch("app.Tour",return_value=SimpleNamespace(active=False)))
        stack.enter_context(patch.object(app.App,"measure"))
        self.panel = app.App()
        self.addCleanup(self.panel.destroy)
        self.quests = self.panel.quests
        self.panel.geometry("960x744")
        self.panel.tabs.select(self.quests.page)
        self.panel.update()

    def test_bear_selection_preserves_names_and_honest_no_quest_filter(self):
        q = self.quests
        self.assertEqual(q.listing.get_children()[:7],BEAR_NAMES)
        self.assertEqual(sorted(q.listing.get_children("other_npcs")),["Bucko Bee","Honey Bee","Riley Bee"])
        self.assertEqual(len(q.icons),10)
        q.listing.selection_set("Panda Bear")
        self.panel.update()
        self.assertEqual(q.settings()["npc"],"Panda Bear")
        self.assertEqual(q.name.cget("text"),"Panda Bear")
        self.assertTrue(q.run_button.instate(["disabled"]))
        self.assertTrue(q.take_button.instate(["disabled"]))
        self.assertTrue(q.take_note.winfo_viewable())

    def test_each_bear_uses_a_local_png_and_unknown_images_fall_back(self):
        for name in BEAR_NAMES:
            with self.subTest(name=name):
                self.assertEqual((self.quests.portraits[name].width(),self.quests.portraits[name].height()),(72,72))
                self.assertIn(str(PORTRAIT_DIR),self.quests.portraits[name].cget("file"))
                self.assertEqual(self.quests.icons[name].width(),36)
        self.assertIsNone(load_portrait(self.panel,"Black Bear",Path("/dev/null/no-portraits")))
        self.assertIsNone(load_portrait(self.panel,"../../workspace"))
        self.assertEqual(self.quests.portraits["Riley Bee"].cget("file"),"")

    def test_new_button_only_operates_in_idle_own_session(self):
        p,q = self.panel,self.quests
        with patch.object(p,"start") as start:
            self.assertFalse(q.status()[0])
            q.take_button.invoke()
            p.session = SimpleNamespace(ready=True,attached=True)
            q.refresh_actions()
            self.assertFalse(q.status()[0])
            q.take_button.invoke()
            p.session = SimpleNamespace(ready=True,attached=False)
            p.busy = True
            q.refresh_actions()
            q.take_button.invoke()
            start.assert_not_called()
            p.busy = False
            q.refresh_actions()
            q.take_button.invoke()
        start.assert_called_once_with("quest-new")
        self.assertTrue(q.run_button.instate(["disabled"]))

    def test_start_uses_nearby_fallback_without_changing_saved_path(self):
        p,q = self.panel,self.quests
        p.session = SimpleNamespace(ready=True,attached=False)
        saved = {**p.cfg,**q.settings()}
        self.assertTrue(saved["npc_path"])
        for confirmed in (None,3,2):
            with self.subTest(confirmed=confirmed),patch.object(p,"save",return_value=saved),patch("app.threading.Thread") as worker:
                p.claimed = confirmed
                p.busy = False
                q.refresh_actions()
                q.take_button.invoke()
                cfg,mode = worker.call_args.kwargs["args"]
                self.assertEqual(mode,"quest-new")
                self.assertEqual(cfg["npc"],"Black Bear")
                self.assertEqual(cfg["npc_path"],saved["npc_path"] if confirmed==2 else [])
                self.assertTrue(saved["npc_path"])
                self.assertTrue(q.run_button.instate(["disabled"]))

    def test_old_ai_options_and_journal_remain_accessible(self):
        q = self.quests
        q.open_details()
        self.panel.update()
        self.assertTrue(q.journal_text.winfo_viewable())
        self.assertTrue(q.scan.instate(["disabled"]))
        before = q.settings()["quest_mode"]
        q.options["quest_mode"].set(not before)
        self.assertEqual(q.settings()["quest_mode"],not before)
        q.close_details()
        self.assertIsNone(q.details)
