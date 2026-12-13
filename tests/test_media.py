from pathlib import Path

from videmere import text
from videmere.jobs import SMALL, WHATSAPP
from videmere.media import MediaInfo, check_ffmpeg, encode_args, is_whatsapp_ready


def value_after(args, flag):
    return args[args.index(flag) + 1]


def args_for(profile, screen=False, has_audio=True):
    return encode_args("ffmpeg", Path("a.mov"), Path("a.mp4"), screen, has_audio, profile)


def test_small_format_is_av1_and_opus():
    args = args_for(SMALL)
    assert value_after(args, "-c:v") == "libsvtav1"
    assert value_after(args, "-c:a") == "libopus"
    assert "min(1080" in value_after(args, "-vf")
    assert "min(720" in value_after(args_for(SMALL, screen=True), "-vf")


def test_whatsapp_format_is_h264_aac_720p_30fps():
    args = args_for(WHATSAPP)
    assert value_after(args, "-c:v") == "libx264"
    assert value_after(args, "-pix_fmt") == "yuv420p"
    assert value_after(args, "-c:a") == "aac"
    assert value_after(args, "-fpsmax") == "30"
    assert "min(720" in value_after(args, "-vf")


def test_no_audio_stream_means_no_audio_options():
    args = args_for(WHATSAPP, has_audio=False)
    assert "0:a:0" not in args and "-c:a" not in args


def test_whatsapp_ready_needs_h264_aac_in_mp4():
    h264 = MediaInfo(10.0, True, True, "h264", "aac")
    assert is_whatsapp_ready(Path("a.mp4"), h264)
    assert is_whatsapp_ready(Path("a.mp4"), MediaInfo(10.0, True, False, "h264", None))
    assert not is_whatsapp_ready(Path("a.mkv"), h264)
    assert not is_whatsapp_ready(Path("a.mp4"), MediaInfo(10.0, True, True, "hevc", "aac"))
    assert not is_whatsapp_ready(Path("a.mp4"), MediaInfo(10.0, True, True, "h264", "opus"))


def test_missing_ffmpeg_is_explained():
    assert check_ffmpeg(None) == text.FFMPEG_NOT_FOUND
    assert check_ffmpeg("C:\\yok\\ffmpeg.exe").startswith("Video işleme bileşeni (ffmpeg) çalıştırılamadı")
