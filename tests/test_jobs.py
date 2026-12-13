from pathlib import Path

from videmere.jobs import WHATSAPP, output_root, plan
from conftest import touch


def destinations(jobs):
    return {j.src.name: j.dst for j in jobs}


def test_folder_output_is_a_sibling_with_the_same_structure(tmp_path):
    src = tmp_path / "Kayıtlar"
    touch(src / "a.mp4")
    touch(src / "Alt Klasör ğüş" / "b.mov")
    touch(src / "foto.jpg")
    jobs, roots = plan([src])
    out = tmp_path / "Kayıtlar (Küçültülmüş)"
    assert roots == [out]
    assert destinations(jobs) == {
        "a.mp4": out / "a.mp4",
        "b.mov": out / "Alt Klasör ğüş" / "b.mp4",
        "foto.jpg": out / "foto.jpg",
    }
    assert {j.src.name for j in jobs if j.is_video} == {"a.mp4", "b.mov"}
    labels = {j.src.name: j.label for j in jobs}
    assert labels["b.mov"] == str(Path("Kayıtlar", "Alt Klasör ğüş", "b.mov"))


def test_single_files_go_to_a_subfolder(tmp_path):
    jobs, roots = plan([touch(tmp_path / "kayıt.MKV")])
    assert roots == [tmp_path / "Küçültülmüş"]
    assert jobs[0].dst == tmp_path / "Küçültülmüş" / "kayıt.mp4"


def test_real_mp4_keeps_its_name_when_names_clash(tmp_path):
    touch(tmp_path / "d" / "a.mkv")
    touch(tmp_path / "d" / "a.mp4")
    jobs, _ = plan([tmp_path / "d"])
    assert destinations(jobs)["a.mp4"].name == "a.mp4"
    assert destinations(jobs)["a.mkv"].name == "a_mkv.mp4"


def test_output_folders_and_junk_are_ignored(tmp_path):
    src = tmp_path / "d"
    touch(src / "a.mp4")
    touch(src / "Küçültülmüş" / "a.mp4")
    touch(src / "eski (Küçültülmüş)" / "b.mp4")
    touch(src / "WhatsApp için" / "c.mp4")
    touch(src / "Thumbs.db")
    touch(src / "d.mp4.part")
    assert [j.src.name for j in plan([src])[0]] == ["a.mp4"]
    assert plan([tmp_path / "d (Küçültülmüş)"])[0] == []
    assert plan([src / "Küçültülmüş" / "a.mp4"])[0] == []


def test_a_single_non_video_file_is_ignored(tmp_path):
    assert plan([touch(tmp_path / "belge.pdf")])[0] == []


def test_a_source_is_planned_once_per_format(tmp_path):
    video = touch(tmp_path / "d" / "a.mp4")
    seen: set[str] = set()
    assert len(plan([tmp_path / "d"], seen)[0]) == 1
    assert plan([video, tmp_path / "d"], seen)[0] == []
    assert len(plan([video], seen, WHATSAPP)[0]) == 1


def test_whatsapp_output_has_its_own_folders(tmp_path):
    touch(tmp_path / "Kayıtlar" / "a.mov")
    touch(tmp_path / "tek.mkv")
    jobs, roots = plan([tmp_path / "Kayıtlar", tmp_path / "tek.mkv"], profile=WHATSAPP)
    assert roots == [tmp_path / "Kayıtlar (WhatsApp için)", tmp_path / "WhatsApp için"]
    assert destinations(jobs)["a.mov"] == tmp_path / "Kayıtlar (WhatsApp için)" / "a.mp4"


def test_a_drive_root_gets_a_subfolder():
    assert output_root(Path("D:\\")) == Path("D:\\") / "Küçültülmüş"
