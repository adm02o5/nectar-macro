"""Real Tk workspace regressions; explicitly opt in under an isolated display."""
import os
from pathlib import Path
import tkinter.ttk as ttk
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from plans import FIELD


@unittest.skipUnless(os.environ.get("NECTAR_TEST_XVFB")=="1","run only in isolated Xvfb")
class PanelLayout(unittest.TestCase):
    def setUp(self):
        import app
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch("app.CONFIG",app.ROOT/"config.default.json"))
        stack.enter_context(patch("editor.FILE",Path("/dev/null/no-plans.json")))
        stack.enter_context(patch("app.existing_session",return_value=None))
        stack.enter_context(patch("app.Tour"))
        stack.enter_context(patch.object(app.App,"measure"))
        self.real_start = app.App.start
        self.start = stack.enter_context(patch.object(app.App,"start"))
        self.pause = stack.enter_context(patch.object(app.App,"pause"))
        self.stop = stack.enter_context(patch.object(app.App,"stop"))
        self.panel = app.App()
        self.addCleanup(self.panel.destroy)
        self.panel.geometry("960x744")
        self.panel.update()

    @staticmethod
    def widgets(parent):
        for w in parent.winfo_children():
            yield w
            yield from PanelLayout.widgets(w)

    def assertFits(self,w):
        self.assertTrue(w.winfo_viewable(),str(w))
        self.assertGreaterEqual(w.winfo_height(),w.winfo_reqheight(),str(w))
        self.assertLessEqual(w.winfo_rooty()+w.winfo_height(),
                             self.panel.winfo_rooty()+self.panel.winfo_height(),str(w))

    def test_minimum_window_keeps_all_settings_and_actions_visible(self):
        p = self.panel
        g = p.gather
        self.assertTrue(g.names())
        for width,height in ((960,744),(1104,804)):
            with self.subTest(size=(width,height)):
                p.geometry(f"{width}x{height}")
                p.tabs.select(g.page)
                p.update()
                self.assertFits(g.warning)
                self.assertFits(g.choice)
                self.assertFits(g.edit_button)
                entries = [w for w in self.widgets(g.card) if type(w) is ttk.Entry]
                self.assertEqual(len(entries),7)
                for entry in entries:
                    self.assertFits(entry)
                p.tabs.select(next(tab for tab in p.tabs.tabs() if p.tabs.tab(tab,"text")=="Система"))
                p.update()
                self.assertFits(p.profile_picker)
                self.assertFits(p.hive_note)
                self.assertFits(p.inspect)
                self.assertFits(p.template)
                self.assertFits(p.github_btn)
        self.assertFits(p.log)
        self.assertFits(p.start_btn)
        self.assertFits(p.view_btn)
        self.assertFits(p.desktop_btn)

    def test_settings_github_opens_project_url(self):
        with patch("app.webbrowser.open",return_value=True) as open_url:
            self.panel.github_btn.invoke()
        open_url.assert_called_once_with("https://github.com/adm02o5/nectar-macro#readme",new=2)

    def test_settings_github_displays_url_without_browser(self):
        with patch("app.webbrowser.open",return_value=False), patch("app.messagebox.showinfo") as info:
            self.panel.github_btn.invoke()
        info.assert_called_once_with("GitHub","https://github.com/adm02o5/nectar-macro#readme",parent=self.panel)

    def test_queue_buttons_and_shared_editor_settings(self):
        p,g = self.panel,self.panel.gather
        names = g.names()
        last = g.extra.get()
        g.add_button.invoke()
        p.update()
        self.assertEqual(g.names(),names+[last])
        g.up_button.invoke()
        p.update()
        self.assertEqual(g.names(),names[:-1]+[last,names[-1]])
        g.down_button.invoke()
        p.update()
        self.assertEqual(g.names(),names+[last])
        g.edit_button.invoke()
        p.update()
        listing,pane = p.editor.pages[FIELD]
        self.assertEqual(p.tabs.select(),str(pane.master))
        self.assertEqual(listing.selection(),(last,))
        self.assertIs(g.vars[names[0]]["percent"],p.editor.vars[last]["percent"])
        p.tabs.select(g.page)
        p.update()
        g.remove_button.invoke()
        p.update()
        self.assertEqual(g.names(),names)

    def test_primary_buttons_keep_original_callbacks(self):
        p = self.panel
        p.start_btn.invoke()
        p.quest_btn.invoke()
        self.assertEqual([c.args for c in self.start.call_args_list],[(False,),(False,)])
        self.assertEqual(self.start.call_args.kwargs,{"quest_run":True})
        buttons = {w.cget("text"):w for w in self.widgets(p) if type(w) is ttk.Button}
        buttons["Пауза  ·  F2"].invoke()
        buttons["Стоп  ·  F3"].invoke()
        self.pause.assert_called_once_with()
        self.stop.assert_called_once_with()
        p.view_btn.invoke()
        p.update()
        self.assertEqual(p.tabs.select(),str(p.live.page))
        self.assertIsNone(p.session)

    def test_diagnostics_one_click_and_no_game_on_open(self):
        import diagnostics
        p = self.panel
        p.diag_button.invoke()
        p.update()
        self.assertIsNone(p.session)
        self.start.assert_not_called()
        d = p.diagnostics
        for button, name in zip(d.buttons[:2], (diagnostics.ALL_FIELDS, diagnostics.ALL_ROUTES)):
            self.assertFits(button)
            button.invoke()
            self.assertEqual(self.start.call_args.kwargs["diagnostic"], (name,10,20,True))
        self.assertTrue(d.resume.instate(["disabled"]))
        self.assertTrue(p.diag_button.winfo_width() >= p.diag_button.winfo_reqwidth())

    def test_all_routes_button_runs_worker_with_simulated_game(self):
        import app, diagnostics, json, tempfile, time
        from unittest.mock import MagicMock
        # Use the real Start, event loop and worker, but no socket or game.
        p = self.panel
        original = self.start
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root=Path(folder)
            p.diagnostics.root=root/"diagnostics"
            stack.enter_context(patch("app.CONFIG",root/"config.json"))
            stack.enter_context(patch("editor.FILE",root/"plans.json"))
            stack.enter_context(patch("app.Remote",return_value=MagicMock(stop_requested=False,done=False)))
            stack.enter_context(patch("pine.require_empty"))
            stack.enter_context(patch("app.startup.claim",return_value=2))
            stack.enter_context(patch("app.Session",return_value=MagicMock(address=root/"session",ready=True,env={})))
            def run(io,cfg,*args):
                r=cfg["_diagnostic"].current
                r.update(confirmed=True,converted=r["field"] in diagnostics.BACK)
            stub=stack.enter_context(patch("main.run",side_effect=run))
            p.tour.active=False
            p.diag_button.invoke()
            p.diagnostics.frames.set(False)
            p.ready.set(True)
            original.side_effect=lambda *a,**kw:self.real_start(p,*a,**kw)
            p.diagnostics.buttons[1].invoke()
            deadline=time.monotonic()+5
            while p.busy and time.monotonic()<deadline:
                p.update()
                time.sleep(.015)
            self.assertFalse(p.busy)
            self.assertEqual(stub.call_count,18)
            self.assertEqual(p.diagnostics.session.data["status"],"Завершено")
            self.assertIn("Завершено",p.diagnostics.output.get("1.0","end"))
            self.assertEqual(sum(t.get("enabled",False) for t in json.loads((root/"plans.json").read_text()).values()),1)

    def test_imported_route_picker_and_diagnostic_menu(self):
        import natro_routes
        p = self.panel
        p.diag_button.invoke()
        p.gather.route_mode.set(natro_routes.MODES[1])
        p.update()
        self.assertFits(p.gather.route_picker)
        self.assertFits(p.gather.bee_picker)
        self.assertTrue(p.gather.bee_picker.instate(["readonly"]))
        self.assertIn("Black Bear",p.diagnostics.destinations["values"])
        self.assertIn("Кашпо • Pine Tree Forest",p.diagnostics.destinations["values"])
        p.diagnostics.choice.set("Black Bear")
        p.diagnostics.buttons[2].invoke()
        self.assertEqual(self.start.call_args.kwargs["diagnostic"][0], "Black Bear")
        p.gather.route_mode.set("Nectar")
        p.update()
        self.assertEqual(p.diagnostics.choice.get(),"Pine Tree Forest")
