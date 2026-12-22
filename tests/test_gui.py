"""Window behaviour. The window stays hidden and ffmpeg never runs."""
import tkinter as tk

import pytest

from videmere import __version__, gui, system
from videmere.jobs import Job, Status
from conftest import touch


@pytest.fixture(scope="module")
def tk_root():
    # Creating several Tk() roots in one process can fail on Windows ("tcl_findLibrary"),
    # so one hidden root is shared and each test gets a Toplevel.
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def app(tk_root, monkeypatch):
    monkeypatch.setattr(gui, "TkinterDnD", None)
    monkeypatch.setattr(gui.update, "check", lambda: None)
    monkeypatch.setattr(gui.App, "_start_worker", lambda self: None)
    window = tk.Toplevel(tk_root)
    window.withdraw()
    yield gui.App(window, ffmpeg="ffmpeg")
    window.destroy()


def test_a_failing_event_does_not_stop_polling(app, monkeypatch):
    scheduled = []
    monkeypatch.setattr(app.root, "after", lambda ms, fn: scheduled.append(fn))

    def boom(*args):
        raise RuntimeError("test failure")

    monkeypatch.setattr(app, "_handle", boom)
    app.events.put((None, gui.BATCH_OVER, None))
    app._poll()
    assert scheduled == [app._poll]
    assert "test failure" in system.log_file().read_text(encoding="utf-8")


def test_a_deleted_source_does_not_break_its_row(app, tmp_path):
    video = touch(tmp_path / "a.mp4")
    app.add_paths([str(video)])
    job = app.batch[0]
    video.unlink()
    job.status, job.src_size = Status.FAILED, 0
    app._update_row(job)
    assert app.tree.item(app.rows[id(job)])["values"][1:] == ["", ""]


def test_rows_of_an_earlier_batch_keep_their_jobs(app, tmp_path):
    app.add_paths([str(touch(tmp_path / "a.mp4"))])
    first = app.batch[0]
    row = app.rows[id(first)]
    app.add_paths([str(touch(tmp_path / "b.mp4"))])
    assert first not in app.batch
    assert app.row_jobs[row] is first


def test_a_folder_without_videos_is_left_alone(app, tmp_path):
    touch(tmp_path / "fotolar" / "a.jpg")
    app.add_paths([str(tmp_path / "fotolar")])
    assert app.batch == [] and not app.list_open
    assert app.zone.message == "Bıraktıklarınızın içinde video yok."


def test_the_same_video_twice_is_reported(app, tmp_path):
    video = touch(tmp_path / "a.mp4")
    app.add_paths([str(video)])
    app.add_paths([str(video)])
    assert len(app.rows) == 1
    assert app.zone.message == "Bu videolar zaten listede."


def test_the_chosen_format_is_used_and_remembered(app, tmp_path):
    app.format_var.set("whatsapp")
    app._on_format_change()
    app.add_paths([str(touch(tmp_path / "a.mp4"))])
    assert app.batch[0].profile.key == "whatsapp"
    assert app.batch[0].dst == tmp_path / "videmere" / "a.mp4"
    assert system.load_settings() == {"format": "whatsapp"}


def test_settings_menu(app):
    labels = [app.menu.entrycget(i, "label") for i in range(app.menu.index("end") + 1)
              if app.menu.type(i) != "separator"]
    assert labels == [gui.SENDTO_LABEL, gui.DESKTOP_LABEL, gui.LOG_LABEL, f"Videmere {__version__}"]
    app._refresh_menu()
    assert app.menu.entrycget(gui.LOG_LABEL, "state") == "disabled"
    system.write_log("test", "x")
    app._refresh_menu()
    assert app.menu.entrycget(gui.LOG_LABEL, "state") == "normal"


def test_time_left_follows_encoding_work_not_file_size(app, tmp_path, monkeypatch):
    def job(cost, still, status, size):
        return Job(tmp_path / "a.mp4", tmp_path / "b.mp4", True, status=status, src_size=size,
                   still=still, cost=cost)
    game = job(1000.0, False, Status.RUNNING, 10**8)
    lesson = job(1000.0, True, Status.QUEUED, 10**9)  # ten times bigger file, same work
    app.speeds = {True: [4.0, 1000.0]}  # an earlier lesson took 4 s per 1000 megapixels
    monkeypatch.setattr(gui.time, "monotonic", lambda: 100.0)
    app.current, app.current_fraction, app.started_at = game, 0.5, 97.0
    assert app._seconds_left([game, lesson]) == pytest.approx(3.0 + 4.0)
    lesson.cost = None  # not looked at yet
    assert app._seconds_left([game, lesson]) is None
