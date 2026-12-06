"""Fetch only the recorded passage from the pinned CMU CarWelding archive."""
import argparse
import concurrent.futures
import hashlib
import io
import json
from pathlib import Path
import struct
import time
import zipfile
import zlib

import requests
from factory_fetch import DATA, REV

FOLDER='CarWelding/Data_diff/P1000'
PASS=120
INDICES=list(range(PASS-30,PASS+151,5))
CAMS=['lcam_front','lcam_right','lcam_back','lcam_left','lcam_top','lcam_bottom']

def member_digest(path):
    """Hash original member names and bytes, independently of ZIP timestamps."""
    digest = hashlib.sha256()
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            digest.update(name.encode('utf-8') + b'\0')
            digest.update(hashlib.sha256(archive.read(name)).digest())
    return digest.hexdigest()


def fetch(root):
    root.mkdir(parents=True,exist_ok=True)
    listing=requests.get(f'https://huggingface.co/api/datasets/theairlabcmu/TartanGround/tree/{REV}/{FOLDER}',timeout=40)
    listing.raise_for_status()
    rows={Path(r['path']).stem:r for r in listing.json()}
    def one(key):
        row=rows[key];size=row['size'];url=f"{DATA}/resolve/{REV}/{row['path']}"
        dest=root/(key+'.zip')
        receipt=root/(key+'.receipt.json')
        if dest.exists() and receipt.exists():
            recorded=json.loads(receipt.read_bytes())
            if hashlib.sha256(dest.read_bytes()).hexdigest()==recorded['subset_sha256']:
                recorded['member_sha256'] = member_digest(dest)
                return recorded
        total=0
        def read(a,b):
            nonlocal total
            for attempt in range(4):
                try:
                    with requests.get(url,params={'chunk':f'{a}-{b}'},headers={'Range':f'bytes={a}-{b}'},stream=True,timeout=(15,55)) as r:
                        r.raise_for_status()
                        if r.status_code!=206 or r.headers['Content-Range']!=f'bytes {a}-{b}/{size}':
                            raise ValueError('Expected an exact partial response')
                        data=r.content
                        if len(data)!=b-a+1: raise ValueError('Short transfer')
                        total+=len(data);return data
                except (requests.RequestException,ValueError):
                    if attempt==3: raise
                    time.sleep(1+attempt)
        if key=='metadata':
            data=read(0,size-1); assert hashlib.sha256(data).hexdigest()==row['lfs']['oid']
            dest.write_bytes(data)
        else:
            tail_start=max(0,size-512*1024)
            tail=read(tail_start,size-1)
            end=tail.rfind(b'PK\x05\x06')
            if end<0: raise ValueError(key)
            cd_size,cd_pos=struct.unpack_from('<II',tail,end+12)
            central=tail[cd_pos-tail_start:cd_pos-tail_start+cd_size] if cd_pos>=tail_start else read(cd_pos,cd_pos+cd_size-1)
            # Build the index without materialising the original archive.
            footer=bytearray(tail[end:])
            struct.pack_into('<I',footer,16,0)
            with zipfile.ZipFile(io.BytesIO(central+footer)) as z: infos=z.infolist()
            wanted={f'{i:06}' for i in ([PASS] if 'rcam' in key else INDICES)}
            entries=sorted([q for q in infos if Path(q.filename).name.split('_')[0] in wanted],key=lambda q:q.header_offset)
            if len(entries)!=len(wanted): raise ValueError((key,len(entries),len(wanted)))
            groups=[]
            for entry in entries:
                lo=entry.header_offset
                hi=min(cd_pos-1,lo+entry.compress_size+1024)
                if groups and lo-groups[-1][1]<524288 and hi-groups[-1][0]<8000000:
                    groups[-1][1]=hi
                    groups[-1][2].append(entry)
                else:
                    groups.append([lo,hi,[entry]])
            tmp=dest.with_suffix('.partial')
            def members():
                for first,hi,items in groups:
                    block=read(first,hi)
                    for q in items: yield first,block,q
            with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED) as z:
                for first,block,q in members():
                    i=q.header_offset-first
                    if block[i:i+4]!=b'PK\x03\x04':raise ValueError('Local header mismatch')
                    n,e=struct.unpack_from('<HH',block,i+26);offset=i+30+n+e
                    payload=block[offset:offset+q.compress_size]
                    if q.compress_type==8: payload=zlib.decompress(payload,-15)
                    elif q.compress_type!=0: raise ValueError('Unexpected compression')
                    if len(payload)!=q.file_size or zlib.crc32(payload)!=q.CRC: raise ValueError(q.filename)
                    z.writestr(zipfile.ZipInfo(q.filename, q.date_time),payload)
            tmp.replace(dest)
        record=dict(key=key,upstream_sha256=row['lfs']['oid'],downloaded=total,subset_sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
        record['member_sha256'] = member_digest(dest)
        receipt.write_text(json.dumps(record));print(key,total,flush=True);return record
    keys=['metadata']+[f'{typ}_{c}' for c in CAMS+['rcam_right'] for typ in ('image','depth')]+['lidar']
    with concurrent.futures.ThreadPoolExecutor(6) as pool: results=list(pool.map(one,keys))
    (root/'manifest.json').write_text(json.dumps(dict(folder=FOLDER,revision=REV,files=results),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);fetch(p.parse_args().out)
