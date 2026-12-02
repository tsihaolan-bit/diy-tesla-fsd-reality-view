// Controlled raster and history buffers for the shipped per-pixel Slang routine.
struct Params {
  uint4 replayGuide;
  float2 replayPrevJitter;
  float4x4 projInverse, viewInverse, viewMatrix, projectionMatrix, prevViewProjMatrix;
  float4 replayCenter[2], replayPrevious[2], replayHalfId[2];
};
struct Push { float2 jitter; };
struct Assets { uint totalGlobalSplatCount; };
static Params frameInfo;
static Push pcRay;
static Assets assets;
static uint scenario;
static float4 buffers[3];
static uint2 lookup;
static float2 old;
static const uint2 center = uint2(31,31);
uint replayId(uint2 p)
{
  if(all(p == center)) {
    if(scenario == 8 || scenario == 9) return 0xffffffff;
    if(scenario == 2 || scenario == 3 || (scenario >= 10 && scenario <= 13)) return 1;
    return 0;
  }
  return scenario == 15 && all(p == center+uint2(1,0)) ? 1 : 0xffffffff;
}
uint replayLayer(uint id) { return id; }
float2 replayDepth(uint2 p) {
  if(replayId(p)<2) return float2(0.9,0.1);
  return float2(0, scenario == 9 ? 0.7 : 1.0);
}
float2 replayHistory(uint slot, uint2 p) { lookup=p; return old; }
float3 replayClear(float3 dir) { return float3(0.25); }
void storeReplayGuides(uint2 p, uint slot, float2 history, float depth, float2 motion, bool valid) {
  buffers[0]=float4(motion,valid ? 0.0 : 1.0,depth);
  buffers[1]=float4(history,float2(lookup));
}

#define HYBRID_ENABLED 1
#define NEED_SURFACE_INFO 1
#include "replay_guides.slang"

RWStructuredBuffer<float4> output;
[shader("compute")]
[numthreads(1,1,1)]
void check(uint3 id : SV_DispatchThreadID)
{
  scenario=id.x;
  lookup=uint2(999,999);
  frameInfo.replayGuide=uint4(scenario>=14 ? 2 : 1,0,0,scenario==6 ? 1 : 0);
  pcRay.jitter=float2(0.25,-0.25);
  frameInfo.replayPrevJitter=float2(-0.4,0.3);
  assets.totalGlobalSplatCount=2;
  float4x4 I=float4x4(1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1);
  frameInfo.viewMatrix=I;
  frameInfo.viewInverse=I;
  frameInfo.projectionMatrix=float4x4(1,0,0,0, 0,1,0,0, 0,0,1,1, 0,0,-1,0);
  frameInfo.projInverse=float4x4(1,0,0,0, 0,1,0,0, 0,0,0,-1, 0,0,1,1);
  float4x4 prev=I;
  if(scenario==1 || scenario==8) prev[3][0]=0.625;
  if(scenario==7) prev[3][0]=100;
  frameInfo.prevViewProjMatrix=mul(prev,frameInfo.projectionMatrix);
  old=float2(10,0);
  if(scenario==2 || scenario==3 || scenario==12 || scenario==13) {
    frameInfo.replayGuide.y=scenario==13 ? 2 : 1;
    frameInfo.replayCenter[0]=float4(0,0,9,0);
    frameInfo.replayPrevious[0]=scenario==3 ? float4(0,0,9,1.570796327) : float4(-1.25,0,9,0);
    frameInfo.replayHalfId[0]=float4(2,2,2,scenario==12 ? -7 : 7);
    frameInfo.replayCenter[1]=frameInfo.replayCenter[0];
    frameInfo.replayHalfId[1]=float4(2,2,2,9);
    old=float2(scenario==3 ? 9.078125 : 10,7);
  }
  if(scenario==4) old=float2(3.0,0);
  if(scenario==5) old=float2(10,7);
  if(scenario==8) old=float2(0,-1);
  if(scenario==10) old=float2(10,-4);
  if(scenario==11) old=float2(10,-8);
  float3 color=float3(0.75);
  writeReplayGuides(center,float2(64),color);
  buffers[2]=float4(color,1);
  for(uint i=0;i<3;++i) output[scenario*3+i]=buffers[i];
}
