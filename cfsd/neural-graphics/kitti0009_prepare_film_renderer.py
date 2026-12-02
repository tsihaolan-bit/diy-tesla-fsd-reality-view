"""Prepare the isolated E Viewer from F's already-built private NVIDIA source checkout."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def replace_once(path, old, new):
    src=path.read_text(encoding="utf8")
    if src.count(old)!=1:
        raise ValueError(f"Unexpected source revision: {path}")
    path.write_text(src.replace(old,new),encoding="utf8")


def pin_capture_sample(renderer):
    # Scene loading runs asynchronously, so elapsed warm-up draws cannot
    # determine the random ray sample in a matched warm/cold capture.
    source = renderer/"src/gaussian_splatting.cpp"
    marker = "  // Do the actual rendering"
    patch = """#if defined(USE_DLSS)
  if(m_surveyStep >= 0 && prmFrame.replayGuide.x && m_dlss.isEnabled())
    prmFrame.frameSampleId = m_surveyStep;
#endif
"""
    replace_once(source,marker,patch+marker)


def prepare(private, capture=False):
    shared=private/"kitti-v77/film-repair"
    root=shared.parent/"film-temporal" if capture else shared
    root.mkdir(exist_ok=True)
    e=shared/("E2" if capture else "E")/"cfsd/viewer/native/vk_sr"
    dest=root/"renderer"
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage=Path(temp)/"renderer"
        shutil.copytree(private/"kitti-v75/sr-work",stage,ignore=shutil.ignore_patterns("_bin",".git","__pycache__"))
        # The baseline already links F's private Vulkan/Slang SDKs on Windows.
        apply=["git","apply","--ignore-space-change"]
        subprocess.run([*apply,"--exclude=CMakeLists.txt","--exclude=3rdparty/vrdx/CMakeLists.txt",e/"drive.patch"],cwd=stage,check=True)
        subprocess.run([*apply,"--directory=nvpro_core2",e/"framebuffer.patch"],cwd=stage,check=True)
        for name in ("replay_io.slang","replay_guides.slang","drive_replay.cpp","drive_replay.hpp"):
            shutil.copyfile(e/name,stage/("shaders" if name.endswith(".slang") else "src")/name)
        if capture:
            subprocess.run([*apply,e/"capture/capture.patch"],cwd=stage,check=True)
            pin_capture_sample(stage)
            stage.rename(dest)
            return
        ui=stage/"src/gaussian_splatting_ui.cpp"
        replace_once(ui,"if(m_app->fullWindowViewport()) advanceDrive();",
                     "if(m_app->fullWindowViewport() || (*m_pBenchmarkEnabled && m_surveyStep >= 0)) advanceDrive();")
        drive=stage/"src/drive_replay.cpp"
        replace_once(drive,"if(m_driveClock.time_since_epoch().count()) {",
                     "const bool capture = *m_pBenchmarkEnabled && m_surveyStep >= 0; if(capture) m_drive.time = m_surveyStep / 30.0; else if(m_driveClock.time_since_epoch().count()) {")
        replace_once(drive,"m_assets.cameras.setCamera(camera);",
                     'if(!capture) m_assets.cameras.setCamera(camera); else LOGI("CFSD_GUIDE step=%d exposure=%zu boxes=%u cut=%d\\n",m_surveyStep,exposure,prmFrame.replayGuide.y,int(m_drive.cut));')
        stage.rename(dest)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("--capture",action="store_true")
    args=p.parse_args()
    prepare(args.private.resolve(),args.capture)
