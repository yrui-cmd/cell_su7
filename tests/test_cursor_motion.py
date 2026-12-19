"""Regression checks for the fixed view and transient desktop cursors."""
import ast
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / 'scripts/ppt_swarm_playback.py').is_file():
    ROOT = ROOT / 'plugins/cell_su7/skills/cell_su7'
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from cursor_overlay import CursorOverlay
from swarm_motion import COLORS, flight, frame_budget, leaders


class CursorMotionTests(unittest.TestCase):
    def layer(self, trace=False):
        shape = Obj(Line=Obj(), Fill=Obj(UserPicture=Mock()), Visible=0)
        slide = Obj(Shapes=Obj(AddShape=lambda *args: shape, Range=Mock()))
        layer = CursorOverlay(slide, 400, 240, COLORS, trace_mode=trace)
        self.addCleanup(layer.close)
        return layer

    def test_bow_and_opening_fan_keep_endpoints_and_bounds(self):
        origin, edge = (400, 250), (800, 0)
        middle = set()
        for index in range(12):
            points = [flight(origin, edge, index, k/64, 800, 500, opening=True) for k in range(65)]
            self.assertEqual((points[0], points[-1]), (origin, edge))
            self.assertTrue(all(0 <= x <= 800 and 0 <= y <= 500 for x, y in points))
            middle.add(points[32])
        self.assertEqual(len(middle), 12)
        for side in (0, 1):
            x, y = flight((0, 250), (800, 250), side, .5, 800, 500)
            self.assertAlmostEqual(x, 400)
            self.assertGreater((y - 250) * (1 if side else -1), 20)

    def test_labels_only_follow_active_leaders(self):
        layer = self.layer()
        parts = [[], [2], [], [4, 5], [6], [7], [9]]
        layer.style(leaders(parts, {5, 7}))
        self.assertEqual(list(layer.badges), [3, 5, 1])
        self.assertEqual(len(set(layer.colors)), 12)
        layer.style(leaders([[], [1], [], [2]], {2}))
        self.assertEqual(list(layer.badges), [3, 1])
        self.assertTrue(all(min(frame_budget(n)) >= 1 for n in (1, 70, 610, 30000)))
        self.assertGreater(sum(frame_budget(12)), sum(frame_budget(3000)))

    def test_real_contour_turns_have_no_diagonal_shortcut_or_transfer(self):
        layer = self.layer(trace=True)
        pointer = layer.pointers[0]
        pointer.Left, pointer.Top, pointer.Visible = 10, 10, -1
        layer.trace_paths[0] = (((10, 10),),)
        layer.last_snapshot = layer.snapshot(0)
        pointer.Left, pointer.Top = 18, 15
        layer.trace_paths[0] = (((10, 10), (18, 10), (18, 15)),)
        layer.last_snapshot = layer.snapshot(.02)
        segments = layer.last_snapshot[0][1]
        self.assertEqual(len(segments), 2)
        self.assertTrue(all(x1 == x2 or y1 == y2 for (x1, y1), (x2, y2), _ in segments))
        pointer.Left, pointer.Top = 65, 70
        layer.trace_paths[0] += (((65, 70),),)
        self.assertFalse(layer.snapshot(.04)[0][1])

    def test_native_surface_needs_no_picture_and_finishes_blank(self):
        layer = self.layer()
        sink = layer.surface = Mock()
        tip = layer.pointers[0]
        tip.Left, tip.Top, tip.Visible = 115, 65, -1
        layer.click(0)
        layer.publish()
        self.assertEqual(sink.present.call_count, 1)
        self.assertIsNotNone(layer.last_snapshot[0][5])
        self.assertFalse(list(Path(layer.directory.name).iterdir()))
        tip.Visible = 0
        layer.publish()
        self.assertIsNone(layer.image.getbbox())
        self.assertFalse(layer.pulses)
        self.assertFalse(layer.histories[0])
        self.assertFalse(layer.shape.Visible)
        layer.set_picture.assert_not_called()
        layer.detach()
        sink.close.assert_called_once()
        self.assertIsNone(layer.last_snapshot)

    def test_surface_failure_keeps_the_same_slide_and_bounds_disk_use(self):
        layer = self.layer()
        sink = layer.surface = Mock()
        sink.present.side_effect = OSError('unavailable')
        tip = layer.pointers[1]
        tip.Visible, tip.Top = -1, 18
        with patch('builtins.print'):
            for i in range(7):
                tip.Left = 30 + i
                layer.publish()
        self.assertEqual(layer.fallbacks, 1)
        self.assertEqual(layer.set_picture.call_count, 7)
        self.assertLessEqual(len(list(Path(layer.directory.name).glob('frame*'))), 2)
        self.assertEqual(layer.image.size, (800, 480))
        sink.close.assert_called_once()

    def test_no_follow_zoom_pan_or_os_pointer_in_playback(self):
        source = (SCRIPTS / 'ppt_swarm_playback.py').read_text(encoding='utf-8-sig')
        tree = ast.parse(source)
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef) or fn.name in ('configure_preview_window', 'fit_preview'):
                continue
            for n in ast.walk(fn):
                if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store):
                    self.assertNotIn(n.attr, ('Zoom', 'ZoomToFit', 'HorizontalScroll', 'VerticalScroll'))
                if isinstance(n, ast.Call):
                    self.assertNotIn(getattr(n.func, 'id', None), ('fit_preview', 'follow_tips'))
                    self.assertNotEqual(getattr(n.func, 'attr', None), 'ScrollIntoView')
        surface = (SCRIPTS / 'desktop_cursor_surface.py').read_text(encoding='utf-8-sig')
        for token in ('SetCursorPos', 'SendInput', 'SetForegroundWindow', 'BitBlt(', 'GetWindowDC'):
            self.assertNotIn(token, surface)
        for flag in ('WS_EX_NOACTIVATE', 'WS_EX_TRANSPARENT', 'SW_SHOWNOACTIVATE'):
            self.assertIn(flag, surface)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows surface')
    def test_focus_loss_and_double_close_do_not_activate_any_window(self):
        import desktop_cursor_surface as module
        desk = object.__new__(module.DesktopSurface)
        desk.hwnd, desk.dc, desk.dib, desk.old = 1, 2, 3, 4
        desk.owner, desk.shown = 8, True
        with patch.object(module, 'gui') as gui:
            gui.GetAncestor.return_value = 9
            desk.present(None)
            self.assertFalse(desk.shown)
            gui.UpdateLayeredWindow.assert_not_called()
            gui.ShowWindow.assert_called_once_with(1, module.con.SW_HIDE)
            desk.close()
            desk.close()
            gui.DestroyWindow.assert_called_once_with(1)
            gui.SelectObject.assert_called_once_with(2, 4)
            gui.DeleteObject.assert_called_once_with(3)
            gui.DeleteDC.assert_called_once_with(2)

    @unittest.skipUnless(shutil.which('node'), 'Install Node to run JSX unit tests')
    def test_illustrator_runtime_uses_fixed_view_and_removes_preview(self):
        script = Path(__file__).with_name('test_cursor_runtime.js')
        subprocess.run(['node', str(script)], check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
