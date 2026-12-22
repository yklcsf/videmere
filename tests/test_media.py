import subprocess
from pathlib import Path

from videmere import media, text
from videmere.jobs import QUALITY, SMALLEST, WHATSAPP
from videmere.media import MediaInfo, check_ffmpeg, encode_args, is_whatsapp_ready


def value_after(args, flag):
    return args[args.index(flag) + 1]


def args_for(profile, still=False, audio_tracks=1):
    return encode_args("ffmpeg", Path("a.mov"), Path("a.mp4"), still, audio_tracks, profile)


def test_quality_and_smallest_are_av1_and_opus():
    for profile in (QUALITY, SMALLEST):
        args = args_for(profile)
        assert value_after(args, "-c:v") == "libsvtav1"
        assert value_after(args, "-c:a") == "libopus"
    assert "min(1080" in value_after(args_for(QUALITY), "-vf")
    assert "min(720" in value_after(args_for(QUALITY, still=True), "-vf")


def test_smallest_is_smaller_than_quality():
    def crf(profile, still):
        return int(value_after(args_for(profile, still), "-crf"))
    assert crf(SMALLEST, False) > crf(QUALITY, False)
    assert crf(SMALLEST, True) > crf(QUALITY, True)
    for still in (True, False):
        assert value_after(args_for(SMALLEST, still), "-fpsmax") == "30"
        assert value_after(args_for(SMALLEST, still), "-b:a") == "32k"
    assert "min(1080" in value_after(args_for(SMALLEST), "-vf")


def test_the_format_is_written_into_the_video():
    assert value_after(args_for(SMALLEST), "-metadata:s:v:0") == "handler_name=videmere smallest"


def test_whatsapp_format_is_h264_aac_720p_30fps():
    args = args_for(WHATSAPP)
    assert value_after(args, "-c:v") == "libx264"
    assert value_after(args, "-pix_fmt") == "yuv420p"
    assert value_after(args, "-c:a") == "aac"
    assert value_after(args, "-fpsmax") == "30"
    assert "min(720" in value_after(args, "-vf")


def test_no_audio_stream_means_no_audio_options():
    args = args_for(WHATSAPP, audio_tracks=0)
    assert "0:a:0" not in args and "-c:a" not in args


def test_every_audio_track_is_mixed_into_one():
    args = args_for(QUALITY, audio_tracks=2)
    graph = value_after(args, "-filter_complex")
    assert graph.startswith("[0:a:0][0:a:1]amix=inputs=2")
    assert value_after(args, "-map") == "0:V:0" and "[mix]" in args and "0:a:0" not in args


def test_whatsapp_ready_needs_h264_aac_in_mp4():
    h264 = MediaInfo(10.0, True, 1, "h264", "aac")
    assert is_whatsapp_ready(Path("a.mp4"), h264)
    assert is_whatsapp_ready(Path("a.mp4"), MediaInfo(10.0, True, 0, "h264", None))
    assert not is_whatsapp_ready(Path("a.mkv"), h264)
    assert not is_whatsapp_ready(Path("a.mp4"), MediaInfo(10.0, True, 1, "hevc", "aac"))
    assert not is_whatsapp_ready(Path("a.mp4"), MediaInfo(10.0, True, 1, "h264", "opus"))


def fake_frame_differences(monkeypatch, values):
    filters = []

    def run(args):
        filters.append(value_after(args, "-vf"))
        return subprocess.CompletedProcess(args, 0, "", "".join(f"YDIF={v}\n" for v in [0.0, *values]))
    monkeypatch.setattr(media, "run", run)
    return filters


def test_a_game_at_60_fps_is_moving(monkeypatch):
    filters = fake_frame_differences(monkeypatch, [1.0, 1.4, 0.9])
    assert not media.is_still("ffmpeg", Path("a.mp4"), 120.0)
    assert all(f.startswith("fps=10,") for f in filters)


def test_slides_and_meetings_are_still(monkeypatch):
    fake_frame_differences(monkeypatch, [0.0, 0.05, 0.4, 0.3])
    assert media.is_still("ffmpeg", Path("a.mp4"), 120.0)


def test_missing_ffmpeg_is_explained():
    assert check_ffmpeg(None) == text.FFMPEG_NOT_FOUND
    assert check_ffmpeg("C:\\yok\\ffmpeg.exe").startswith("Video işleme bileşeni (ffmpeg) çalıştırılamadı")
