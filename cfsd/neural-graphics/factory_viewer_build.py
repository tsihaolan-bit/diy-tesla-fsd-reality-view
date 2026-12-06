"""Link a separate factory viewer from the existing, private Windows renderer build."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def section(graph, pattern):
    match=re.search(pattern,graph,re.MULTILINE)
    if not match:
        raise ValueError('Unrecognised renderer build graph')
    lines=graph[match.start():].split('\n\n',1)[0].splitlines()
    return lines[0],dict(line.strip().split(' = ',1) for line in lines[1:] if ' = ' in line)


def replace_once(text,old,new):
    if text.count(old)!=1:
        raise ValueError(f'Unexpected upstream revision near {old[:45]}')
    return text.replace(old,new)


def build(private):
    renderer=private/'kitti-v77/film-temporal/renderer'
    cache=renderer.parent/'build'
    work=private/'factory/viewer'
    work.mkdir(parents=True,exist_ok=True)
    tools=private/'kitti-v75/toolchain/private'
    vc=tools/'VC/Tools/MSVC/14.44.35207'
    sdk=tools/'microsoft.windows.sdk.cpp/c/Include/10.0.26100.0'
    libs=tools/'microsoft.windows.sdk.cpp.x64/c'
    env=os.environ.copy()
    env['INCLUDE']=';'.join(map(str,[vc/'include',*[sdk/s for s in ('ucrt','shared','um','winrt')]]))
    env['LIB']=';'.join(map(str,[vc/'lib/x64',libs/'um/x64',libs/'ucrt/x64']))
    graph=(cache/'build.ninja').read_text(encoding='utf8')
    _,compile_vars=section(graph,r'^build [^\n:]*drive_replay\.cpp\.obj:')
    link,link_vars=section(graph,r'^build [^\n]*vk_gaussian_splatting\.exe: CXX_EXECUTABLE_LINKER')
    source=(renderer/'src/drive_replay.cpp').read_text(encoding='utf8')
    here=Path(__file__).resolve().parent
    source=replace_once(source,'#include "hardware_support.h"',
                        '#include "hardware_support.h"\n#include "factory_orbit.hpp"\nstatic FactoryOrbit factoryOrbit;')
    source=replace_once(source,'  const auto now =', '''  if(m_driveLayer<0) {
    nvutils::Logger::getInstance().setFileFlush(true);
    m_drive.paused=true;
    m_drive.time=std::min(3.0,m_drive.keys.back().t);
    LOGI("FACTORY_READY frames=%zu\\n",m_drive.keys.size());
  }
  const auto now =''')
    source=replace_once(source,'  camera.eye = pose.eye;\n  camera.ctr = pose.ctr;', '''  const auto& box=m_drive.boxes[exposure].at(0);
  const auto anchor=glm::vec3(box.centerYaw)-glm::vec3(0,.26f,0);
  factoryOrbit.apply(anchor,box.centerYaw.w,camera.eye,camera.ctr);''')
    start=source.index('  ImGui::SetCursorPos(')
    end=source.index('  ImGui::End();',start)
    source=source[:start]+(here/'factory_toolbar.inl').read_text(encoding='utf8')+'\n'+source[end:]
    cpp=work/'factory_replay.cpp'
    cpp.write_text(source,encoding='utf8')
    obj=work/'factory_replay.obj'
    exe=renderer/'_bin/Release/FactoryMap.exe'
    compiler=vc/'bin/Hostx64/x64'
    def run_rsp(tool,args):
        response=work/(tool+'.rsp')
        response.write_text('\n'.join(args),encoding='utf-16')
        subprocess.run([compiler/(tool+'.exe'),'@'+str(response)],cwd=cache,env=env,check=True)
    run_rsp('cl',['/nologo','/TP',compile_vars['DEFINES'],compile_vars['INCLUDES'],compile_vars['FLAGS'],
                  f'/I"{here}"',f'/Fo"{obj}"',f'/Fd"{work}/factory.pdb"',f'/c "{cpp}"'])
    inputs=link.split('_Release ',1)[1].split(' |',1)[0].split()
    objects=['"'+str(obj)+'"' if x.endswith('drive_replay.cpp.obj') else x for x in inputs]
    run_rsp('link',['/nologo',*objects,link_vars['LINK_LIBRARIES'],'/machine:x64','/incremental:no',
                    '/subsystem:windows','/entry:mainCRTStartup',f'/out:"{exe}"',f'/implib:"{work}/factory.lib"'])
    # Both assets stay private and are identical to those used in the trained film.
    original=private/'factory/train30000/follow-native'
    data=json.loads((original/'film.vkgs').read_bytes())
    for asset in data['splatSets']:
        asset['path']=os.path.relpath((original/asset['path']).resolve(strict=True),work).replace('\\','/')
    data.update(diyCapture=False,cameras=[data['camera']])
    (work/'Factory.vkgs').write_text(json.dumps(data,separators=(',',':')),encoding='utf8')
    print(exe,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    build(p.parse_args().private.resolve())
