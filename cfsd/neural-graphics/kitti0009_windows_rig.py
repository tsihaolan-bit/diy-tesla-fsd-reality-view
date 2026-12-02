import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np

r = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(r / 'diy'))
from rv.sources import load_rig

obs = r / 'kitti/observed'
rows = json.loads((obs / 'capture.json').read_bytes())['frames']
cam = json.loads((obs / 'calibration.json').read_bytes())['cameras']['front']
refs = json.loads((r / 'D-input.json').read_bytes())['frames']
poses = json.loads((r / 'D-timeline.json').read_bytes())['frames']
out = r / 'training-win'
(out / 'rgb').mkdir(parents=True, exist_ok=True)
assert [v['source_index'] for v in rows] == [i for i in range(51) if i % 5 != 4]
frames = []
delta = []
for row, ref, pose in zip(rows, refs, poses, strict=True):
    path = row['rgb_path']
    data = (obs / path).read_bytes()
    assert row['frame_id'] == ref['id']
    assert hashlib.sha256(data).hexdigest() == ref['rgb_sha256'] == row['source_rgb_sha256']
    assert int(ref['exposure_ns']) == int(row['timestamp_ns'])
    body = np.array(row['T_world_ego'])
    delta.append(float(np.abs(body - np.array(pose['T_we']).reshape(4,4)).max()))
    assert delta[-1] <= 5.01e-6
    assert np.allclose(body @ cam['T_ego_cam'], row['T_source_world_camera'], atol=1e-9, rtol=0)
    shutil.copyfile(obs / path, out / path)
    frames.append([(int(row['timestamp_ns'])-int(rows[0]['timestamp_ns']))/1e9,path,body.tolist()])
doc = {'name':'kitti-raw-0009-cam02-mapping','description':'CAM02 mapping frames of KITTI Raw 0009 in the first OXTS world','cams':{'front':{'K':rows[0]['K'],'size':[1242,375],'T_ego_cam':cam['T_ego_cam']}},'frames':{'front':frames}}
(out / 'rig.json').write_bytes((json.dumps(doc,indent=2,allow_nan=False)+'\n').encode())
assert len(load_rig(str(out)).master)==41
print('41 RGB/exposure checks passed, max public rounded pose delta',max(delta),'rig SHA256',hashlib.sha256((out/'rig.json').read_bytes()).hexdigest())
