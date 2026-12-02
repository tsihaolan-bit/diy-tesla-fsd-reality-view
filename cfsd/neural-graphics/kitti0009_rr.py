"""Run a bounded two-state Vulkan sequence at one fixed E handoff camera."""
import argparse
from pathlib import Path
import subprocess

def render(work, exe, project):
    work.mkdir(parents=True,exist_ok=False)
    # The sample resolves project paths from the sequence directory. Use relative
    # ASCII filenames, including for the parent-directory hop, on Windows.
    import os
    relative = Path(os.path.relpath(project,work)).as_posix()
    config = f'''SEQUENCE "load KITTI side"
--inputProject "{relative}"
--sequenceframes 4
--sequenceaverages 1
SEQUENCE "hybrid native"
--pipeline 3
--dlssEnable 0
--updateData
--sequenceframes 8
SEQUENCE "capture native"
--saveImageBuffer 0
--saveImage "off.png"
--sequenceframes 2
SEQUENCE "enable DLSS ray reconstruction"
--dlssEnable 1
--updateData
--sequenceframes 12
SEQUENCE "capture RR guides and output"
--saveImageBuffer -1
--saveImage "on.png"
--sequenceframes 2
'''
    (work/'compare.cfg').write_text(config,encoding='ascii')
    with (work/'renderer.log').open('wb') as log:
        subprocess.run([str(exe),'--headless','1','--benchmark','1','--size','1280','720',
                        '--sequencefile','compare.cfg'],cwd=work,stdout=log,stderr=subprocess.STDOUT,
                       check=True,timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
    print([p.name for p in sorted(work.glob('*.png'))])

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('work','exe','project'):
        ap.add_argument(name,type=Path)
    args=ap.parse_args()
    render(args.work.resolve(),args.exe.resolve(),args.project.resolve())
