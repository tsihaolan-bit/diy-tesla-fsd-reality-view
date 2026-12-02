"""Replay the published F 1500-step trained checkpoint through F's Vulkan benchmark sequencer."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from f_capture import benchmark
from film import diagnose, render_movie
from sequence import digest
from run import build
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from bind import build as bind_scene, scene_file

STATIC="0960a41601da9fd303cb08f496950ce1b7ba08caf74ff793b558d8a07c534ed5"
CHECKPOINT="37094d21d3af6391fc5e13bcc5b3e1445606a680a2a510e30163905e932b1b57"
SIDE_CONFIGS={
    "native":"be58742dfef88dddefe96df00ad961c45da050fb7f306e5afb97d103bf8bfe38",
    "srq":"7d680caf55775b37ae47d893ca01085a8fd621d03821a203f1fd867652cb061d",
}
FOLLOW_REFERENCE="f4483c1f6e5a1474639eabe349ae39b9262568a46f917ffe5af1408420ebc36c"
REFERENCE="c31b30d42c4e15794efab92446b3af344a8f1ce823c5b343c8e7af4dd7fa1b26"


def verify(path, expected):
    actual=digest(path)
    if actual!=expected:
        raise ValueError(f"{path}: expected {expected}, found {actual}")
    return actual


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private",type=Path,default=Path(os.environ.get("CFSD_F_PRIVATE",r"D:\挑战杯CFSD\f-private")))
    parser.add_argument("--out",type=Path,help="new output directory")
    parser.add_argument("--cache",type=Path,default=Path(os.getenv("LOCALAPPDATA") or Path.home()/".cache")/"CFSD/vk-sr")
    parser.add_argument("--viewer",type=Path,help="previously built capture-patched Viewer")
    parser.add_argument("--ffmpeg",type=Path)
    parser.add_argument("--prepare-only",action="store_true")
    parser.add_argument("--coverage",type=Path,help="D coverage export directory containing result.json and scene/")
    parser.add_argument("--follow",action="store_true",help="F's 151-frame hybrid rear-quarter camera")
    parser.add_argument("--no-diagnostics",action="store_true")
    args=parser.parse_args()
    private=args.private.resolve()
    work=private/"kitti-v77"
    fix=work/"sky-fix"
    native=fix/"native-trained"
    manifest=json.loads((native/"replay.json").read_bytes())
    checkpoint=verify(fix/"optimization/checkpoint.pt",CHECKPOINT)
    static=verify(native/manifest["static"]["file"],STATIC)
    if manifest["static"]["sha256"]!=static or manifest.get("trainingStateDeclared")!="trained":
        raise ValueError("trained export does not match its replay manifest")
    verify(native/"trajectory.json",manifest["trajectorySHA256"])
    reference=(fix/"follow-all/frames.json") if args.follow else work/"compare51/frames.json"
    ref_hash=verify(reference,FOLLOW_REFERENCE if args.follow else REFERENCE)
    out=(args.out or fix/"E-capture"/(datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6])).resolve()
    exe=None
    encoder=None
    if not args.prepare_only:
        exe=args.viewer.resolve() if args.viewer else build(args.cache.resolve(),capture=True)
        help_text=subprocess.run([exe,"--help"],cwd=exe.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT).stdout
        if b"--captureCold" not in help_text:
            raise ValueError("selected Viewer lacks capture bindings")
        encoder=args.ffmpeg or next((work/"encoding").rglob("ffmpeg*.exe"),None) or shutil.which("ffmpeg")
        if not encoder:
            raise FileNotFoundError("F ffmpeg was not found; pass --ffmpeg")
    out.mkdir(parents=True,exist_ok=False)
    if args.coverage:
        coverage=args.coverage.resolve()
        receipt=json.loads((coverage/"result.json").read_bytes())
        if (receipt["inputs"]["optimization/checkpoint.pt"]!=checkpoint or
                receipt["inputs"]["optimization/site/trained/static.spz"]!=STATIC or receipt["steps_reused"]!=1500):
            raise ValueError("D coverage export does not use the pinned trained checkpoint")
        scene=coverage/"scene"
        verify(scene/"timeline.json",receipt["outputs"]["scene/timeline.json"])
        tl=json.loads((scene/"timeline.json").read_bytes())
        files=[tl["static"],tl.get("tracks"),tl.get("motionTracks"),*(r.get("objects") for r in tl["frames"])]
        for name in set(filter(None,files)):
            verify(scene_file(scene,name),receipt["outputs"]["scene/"+name])
        native=out/"coverage-native"
        native.mkdir()
        bind_scene(scene,native,"trained")
        static=receipt["outputs"]["scene/"+tl["static"]]
    kwargs=dict(view="tesla" if args.follow else "side",count=151 if args.follow else 45,
                start=0 if args.follow else 1.5,reference=reference,
                pipeline=3 if args.follow else 2,prepare_only=args.prepare_only,expected_map=static,
                fixed_configs=SIDE_CONFIGS if not args.coverage and not args.follow else None)
    summary=json.loads((work/"compare51/summary.json").read_bytes())
    first,count=(0,151) if args.follow else (summary["first"],summary["frames"])
    if not args.follow and (first,count)!=(16,29):
        raise ValueError("F's published comparison window differs")
    full=out/"combined"
    (out/"input.json").write_text(json.dumps({"checkpointSHA256":checkpoint,"staticSHA256":static,
        "steps":1500,"referenceSHA256":ref_hash,"first":first,"count":count,
        "pipeline":kwargs["pipeline"],"sourceFPS":30},indent=2),encoding="utf-8")
    benchmark(native,full,exe,modes=("native","srq"),**kwargs)
    if not args.prepare_only:
        render_movie(full,first,count,encoder)
    if not args.no_diagnostics:
        controls=out/"controls"
        benchmark(native,controls,exe,modes=("cold","static","current"),**kwargs)
        if not args.prepare_only:
            diagnose(full,controls,first,count)
    print(out,flush=True)


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
